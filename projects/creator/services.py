from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import RechargeRequest, User


class RechargeReversalError(Exception):
    def __init__(self, status_code, message):
        self.status_code = status_code
        self.message = message
        super().__init__(message)


@transaction.atomic
def reverse_recharge(recharge_id, reversed_by, reason=''):
    try:
        recharge = RechargeRequest.objects.select_for_update().get(pk=recharge_id)
    except RechargeRequest.DoesNotExist:
        raise RechargeReversalError(404, 'Recharge request not found')

    if recharge.status != 'approved':
        raise RechargeReversalError(409, 'Only approved recharges can be reversed')

    debited = User.objects.filter(
        pk=recharge.user_id,
        coins__gte=recharge.amount,
    ).update(coins=F('coins') - recharge.amount)
    if not debited:
        raise RechargeReversalError(
            409,
            'The user balance is below the recharge amount; coins were not changed',
        )

    recharge.status = 'reversed'
    recharge.reversed_at = timezone.now()
    recharge.reversed_by = reversed_by
    recharge.reversal_reason = reason
    recharge.save(update_fields=[
        'status',
        'reversed_at',
        'reversed_by',
        'reversal_reason',
    ])
    recharge.user.refresh_from_db(fields=['coins'])
    return recharge
