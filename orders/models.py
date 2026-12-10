from decimal import Decimal
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.utils import timezone

from books.models import Book


class Coupon(models.Model):
    TYPE_PERCENT = 'PERCENT'
    TYPE_FIXED = 'FIXED'
    DISCOUNT_TYPE_CHOICES = [
        (TYPE_PERCENT, 'Percentage (%)'),
        (TYPE_FIXED, 'Fixed Amount (BDT)'),
    ]

    code = models.CharField(max_length=40, unique=True)
    discount_type = models.CharField(
        max_length=12,
        choices=DISCOUNT_TYPE_CHOICES,
        default=TYPE_FIXED,
    )
    discount_value = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    min_order_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    is_active = models.BooleanField(default=True)
    expires_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    def is_valid_for_amount(self, subtotal: Decimal) -> bool:
        if not self.is_active:
            return False
        if self.expires_at and self.expires_at < timezone.now():
            return False
        if subtotal < self.min_order_amount:
            return False
        return True

    def calculate_discount(self, subtotal: Decimal) -> Decimal:
        if not self.is_valid_for_amount(subtotal):
            return Decimal('0.00')
        if self.discount_type == self.TYPE_PERCENT:
            discount = (subtotal * self.discount_value / Decimal('100')).quantize(Decimal('0.01'))
        else:
            discount = self.discount_value
        return min(discount, subtotal)

    def __str__(self) -> str:
        return self.code


class Order(models.Model):
    STATUS_PENDING = 'PENDING'
    STATUS_CONFIRMED = 'CONFIRMED'
    STATUS_PROCESSING = 'PROCESSING'
    STATUS_SHIPPED = 'SHIPPED'
    STATUS_DELIVERED = 'DELIVERED'
    STATUS_CANCELLED = 'CANCELLED'

    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_CONFIRMED, 'Confirmed'),
        (STATUS_PROCESSING, 'Processing'),
        (STATUS_SHIPPED, 'Shipped'),
        (STATUS_DELIVERED, 'Delivered'),
        (STATUS_CANCELLED, 'Cancelled'),
    ]

    PAYMENT_METHOD_COD = 'COD'
    PAYMENT_METHOD_SSLCOMMERZ = 'SSLCOMMERZ'
    PAYMENT_METHOD_CHOICES = [
        (PAYMENT_METHOD_SSLCOMMERZ, 'SSLCommerz (Card / bKash / Nagad / Net Banking)'),
        (PAYMENT_METHOD_COD, 'Cash on Delivery'),
    ]

    PAYMENT_PENDING = 'PENDING'
    PAYMENT_PAID = 'PAID'
    PAYMENT_FAILED = 'FAILED'
    PAYMENT_CANCELLED = 'CANCELLED'
    PAYMENT_REFUNDED = 'REFUNDED'

    PAYMENT_STATUS_CHOICES = [
        (PAYMENT_PENDING, 'Pending'),
        (PAYMENT_PAID, 'Paid'),
        (PAYMENT_FAILED, 'Failed'),
        (PAYMENT_CANCELLED, 'Cancelled'),
        (PAYMENT_REFUNDED, 'Refunded'),
    ]

    order_number = models.CharField(max_length=32, unique=True, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='orders',
    )
    customer_name = models.CharField(max_length=150)
    email = models.EmailField()
    phone = models.CharField(max_length=25)
    shipping_address = models.TextField()
    district = models.CharField(max_length=80)
    order_notes = models.TextField(blank=True)

    coupon = models.ForeignKey(
        Coupon,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='orders',
    )
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    discount_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
    )
    delivery_charge = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
    )
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)

    payment_method = models.CharField(
        max_length=20,
        choices=PAYMENT_METHOD_CHOICES,
        default=PAYMENT_METHOD_COD,
    )
    payment_status = models.CharField(
        max_length=20,
        choices=PAYMENT_STATUS_CHOICES,
        default=PAYMENT_PENDING,
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
    )
    stock_deducted = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.order_number:
            stamp = timezone.now().strftime('%Y%m%d')
            self.order_number = f'BN-{stamp}-{uuid.uuid4().hex[:6].upper()}'
        super().save(*args, **kwargs)

    @staticmethod
    def calculate_delivery_charge(district: str, net_subtotal: Decimal) -> Decimal:
        threshold = Decimal(str(getattr(settings, 'FREE_SHIPPING_THRESHOLD', 1500)))
        if net_subtotal >= threshold:
            return Decimal('0.00')
        if (district or '').strip().lower() == 'dhaka':
            return Decimal(str(getattr(settings, 'DELIVERY_CHARGE_INSIDE_DHAKA', 60)))
        return Decimal(str(getattr(settings, 'DELIVERY_CHARGE_OUTSIDE_DHAKA', 120)))

    @property
    def can_cancel(self) -> bool:
        return self.status == self.STATUS_PENDING

    @property
    def latest_payment(self):
        return self.payments.order_by('-created_at').first()

    @transaction.atomic
    def deduct_stock(self) -> None:
        if self.stock_deducted:
            return
        for item in self.items.select_related('book'):
            if item.book_id:
                book = Book.objects.select_for_update().get(pk=item.book_id)
                if book.stock < item.quantity:
                    raise ValidationError(
                        f'Insufficient stock for "{book.title}". Only {book.stock} left.'
                    )
                book.stock -= item.quantity
                book.save(update_fields=['stock', 'updated_at'])
        self.stock_deducted = True
        self.save(update_fields=['stock_deducted', 'updated_at'])

    @transaction.atomic
    def restore_stock(self) -> None:
        if not self.stock_deducted:
            return
        for item in self.items.select_related('book'):
            if item.book_id:
                book = Book.objects.select_for_update().get(pk=item.book_id)
                book.stock += item.quantity
                book.save(update_fields=['stock', 'updated_at'])
        self.stock_deducted = False
        self.save(update_fields=['stock_deducted', 'updated_at'])

    def __str__(self) -> str:
        return f'Order {self.order_number} ({self.get_status_display()})'


class OrderItem(models.Model):
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name='items',
    )
    book = models.ForeignKey(
        Book,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='order_items',
    )
    book_title = models.CharField(max_length=255)
    book_author = models.CharField(max_length=255, blank=True)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        ordering = ['id']

    def __str__(self) -> str:
        return f'{self.book_title} x {self.quantity} ({self.order.order_number})'
