from django.contrib import admin

from .models import Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = (
        'transaction_id',
        'order',
        'gateway',
        'amount',
        'currency',
        'status',
        'val_id',
        'created_at',
    )
    list_filter = ('gateway', 'status', 'currency')
    search_fields = ('transaction_id', 'val_id', 'bank_tran_id', 'order__order_number')
    readonly_fields = ('transaction_id', 'raw_response', 'created_at', 'updated_at')
