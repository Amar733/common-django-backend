import json

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from .models import RechargeRequest, User


class RechargeApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(
            first_name='Test',
            last_name='Customer',
            mobile='1234567890',
        )
        self.admin = get_user_model().objects.create_user(
            username='recharge-admin',
            password='test-password',
            is_staff=True,
        )
        self.client = Client()

    def submit_recharge(self, transaction_id='payment-123', amount=100):
        return self.client.post(
            '/api/creator/coins/recharge',
            data=json.dumps({'transaction_id': transaction_id, 'amount': amount}),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.user.token}',
        )

    def reverse_recharge(self, recharge_id, reason='Invalid transaction ID'):
        admin_client = Client()
        admin_client.force_login(self.admin)
        return admin_client.post(
            f'/api/creator/coins/recharge/{recharge_id}/reverse',
            data=json.dumps({'reason': reason}),
            content_type='application/json',
        )

    def test_recharge_credits_coins_immediately_and_rejects_reused_transaction_id(self):
        response = self.submit_recharge()

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['data']['status'], 'approved')
        self.assertEqual(response.json()['data']['coins'], 100)
        self.user.refresh_from_db()
        self.assertEqual(self.user.coins, 100)

        duplicate = self.submit_recharge()

        self.assertEqual(duplicate.status_code, 409)
        self.user.refresh_from_db()
        self.assertEqual(self.user.coins, 100)
        self.assertEqual(RechargeRequest.objects.count(), 1)

    def test_staff_can_reverse_recharge_and_reversal_is_audited(self):
        recharge_response = self.submit_recharge()
        recharge_id = recharge_response.json()['data']['id']

        response = self.reverse_recharge(recharge_id)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['data']['status'], 'reversed')
        self.assertEqual(response.json()['data']['coins'], 0)
        recharge = RechargeRequest.objects.get(pk=recharge_id)
        self.assertEqual(recharge.status, 'reversed')
        self.assertEqual(recharge.reversed_by, self.admin)
        self.assertEqual(recharge.reversal_reason, 'Invalid transaction ID')
        self.assertIsNotNone(recharge.reversed_at)

        repeated_response = self.reverse_recharge(recharge_id)
        self.assertEqual(repeated_response.status_code, 409)
        self.user.refresh_from_db()
        self.assertEqual(self.user.coins, 0)

    def test_reversal_requires_staff_and_sufficient_balance(self):
        recharge_response = self.submit_recharge()
        recharge_id = recharge_response.json()['data']['id']
        non_staff_response = self.client.post(
            f'/api/creator/coins/recharge/{recharge_id}/reverse',
            data=json.dumps({'reason': 'Invalid transaction ID'}),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.user.token}',
        )
        self.assertEqual(non_staff_response.status_code, 401)

        User.objects.filter(pk=self.user.pk).update(coins=50)
        insufficient_response = self.reverse_recharge(recharge_id)

        self.assertEqual(insufficient_response.status_code, 409)
        self.user.refresh_from_db()
        self.assertEqual(self.user.coins, 50)
        self.assertEqual(
            RechargeRequest.objects.get(pk=recharge_id).status,
            'approved',
        )
