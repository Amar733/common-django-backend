import uuid
from django.conf import settings
from django.db import models


class User(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    mobile = models.CharField(max_length=10, unique=True)
    coins = models.PositiveIntegerField(default=0)
    token = models.CharField(max_length=64, unique=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = 'creator'

    def save(self, *args, **kwargs):
        if not self.token:
            self.token = uuid.uuid4().hex + uuid.uuid4().hex
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.first_name} {self.last_name} ({self.mobile})'


class Video(models.Model):
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    instructor = models.CharField(max_length=255, blank=True)
    duration = models.CharField(max_length=50, blank=True)
    category = models.CharField(max_length=100, blank=True)
    price = models.PositiveIntegerField(default=0)
    youtube_id = models.CharField(max_length=50, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = 'creator'

    def __str__(self):
        return self.title


class RechargeRequest(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
        ('reversed', 'Reversed'),
    ]
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='recharges')
    transaction_id = models.CharField(max_length=255, unique=True)
    amount = models.PositiveIntegerField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)
    reversed_at = models.DateTimeField(null=True, blank=True)
    reversed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reversed_creator_recharges',
    )
    reversal_reason = models.TextField(blank=True)

    class Meta:
        app_label = 'creator'

    def __str__(self):
        return f'{self.user} — ₹{self.amount} ({self.status})'


class Purchase(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='purchases')
    video = models.ForeignKey(Video, on_delete=models.CASCADE, related_name='purchases')
    coins_spent = models.PositiveIntegerField()
    purchased_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = 'creator'
        unique_together = ('user', 'video')

    def __str__(self):
        return f'{self.user} → {self.video}'
