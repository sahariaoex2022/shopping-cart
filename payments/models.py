import uuid

from django.db import models

from orders.models import Order


class Payment(models.Model):
    GATEWAY_SSLCOMMERZ = 'SSLCOMMERZ'
    GATEWAY_COD = 'COD'
    GATEWAY_CHOICES = [
        (GATEWAY_SSLCOMMERZ, 'SSLCommerz'),
        (GATEWAY_COD, 'Cash on Delivery'),
    ]

    STATUS_INITIATED = 'INITIATED'
    STATUS_VALIDATED = 'VALIDATED'
    STATUS_FAILED = 'FAILED'
    STATUS_CANCELLED = 'CANCELLED'
    STATUS_CHOICES = [
        (STATUS_INITIATED, 'Initiated'),
        (STATUS_VALIDATED, 'Validated (Paid)'),
        (STATUS_FAILED, 'Failed'),
        (STATUS_CANCELLED, 'Cancelled'),
    ]

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name='payments',
    )
    transaction_id = models.CharField(max_length=100, unique=True, editable=False)
    val_id = models.CharField(max_length=150, blank=True)
    bank_tran_id = models.CharField(max_length=150, blank=True)
    card_type = models.CharField(max_length=100, blank=True)
    gateway = models.CharField(
        max_length=20,
        choices=GATEWAY_CHOICES,
        default=GATEWAY_SSLCOMMERZ,
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=10, default='BDT')
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_INITIATED,
    )
    raw_response = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.transaction_id:
            prefix = 'SSL' if self.gateway == self.GATEWAY_SSLCOMMERZ else 'COD'
            self.transaction_id = f'{prefix}-{uuid.uuid4().hex[:14].upper()}'
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f'{self.transaction_id} ({self.get_status_display()})'
