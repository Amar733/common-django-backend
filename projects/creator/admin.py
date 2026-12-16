from django.contrib import admin, messages
from .models import User, Video, RechargeRequest, Purchase
from .services import RechargeReversalError, reverse_recharge


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ('first_name', 'last_name', 'mobile', 'coins', 'created_at')
    search_fields = ('mobile', 'first_name', 'last_name')
    readonly_fields = ('id', 'token', 'created_at')


@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'price', 'is_active', 'created_at')
    list_filter = ('category', 'is_active')
    list_editable = ('is_active',)
    search_fields = ('title', 'instructor')


@admin.register(RechargeRequest)
class RechargeAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'amount', 'transaction_id', 'status', 'created_at')
    list_filter = ('status',)
    readonly_fields = (
        'status',
        'created_at',
        'reversed_at',
        'reversed_by',
        'reversal_reason',
    )
    actions = ['approve_recharges', 'reject_recharges', 'reverse_recharges']

    def approve_recharges(self, request, queryset):
        for recharge in queryset.filter(status='pending'):
            recharge.user.coins += recharge.amount
            recharge.user.save()
            recharge.status = 'approved'
            recharge.save()
        self.message_user(request, 'Selected recharges approved and coins added.')
    approve_recharges.short_description = 'Approve selected & add coins'

    def reject_recharges(self, request, queryset):
        queryset.filter(status='pending').update(status='rejected')
        self.message_user(request, 'Selected recharges rejected.')
    reject_recharges.short_description = 'Reject selected recharges'

    def reverse_recharges(self, request, queryset):
        reversed_count = 0
        failures = 0
        for recharge in queryset.filter(status='approved'):
            try:
                reverse_recharge(
                    recharge.pk,
                    request.user,
                    'Reversed by admin from Django admin.',
                )
                reversed_count += 1
            except RechargeReversalError:
                failures += 1
        if reversed_count:
            self.message_user(request, f'{reversed_count} recharge(s) reversed and coins removed.')
        if failures:
            self.message_user(
                request,
                f'{failures} recharge(s) could not be reversed; check the user balance and status.',
                level=messages.WARNING,
            )
    reverse_recharges.short_description = 'Reverse selected & remove coins'


@admin.register(Purchase)
class PurchaseAdmin(admin.ModelAdmin):
    list_display = ('user', 'video', 'coins_spent', 'purchased_at')
    readonly_fields = ('purchased_at',)
