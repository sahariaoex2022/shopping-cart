from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction

from books.models import Book


class Cart(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='carts',
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']
        constraints = [
            models.UniqueConstraint(
                fields=['user'],
                condition=models.Q(is_active=True),
                name='unique_active_cart_per_user',
            ),
        ]

    def __str__(self) -> str:
        status = 'active' if self.is_active else 'inactive'
        return f'Cart #{self.pk} ({self.user}, {status})'

    @classmethod
    def get_or_create_active(cls, user):
        cart, _ = cls.objects.get_or_create(user=user, is_active=True)
        return cart

    @property
    def total_items(self) -> int:
        return sum(item.quantity for item in self.items.all())

    @property
    def total_price(self) -> Decimal:
        return sum(
            (item.subtotal for item in self.items.select_related('book')),
            Decimal('0.00'),
        )

    @property
    def total_savings(self) -> Decimal:
        return sum(
            (item.savings for item in self.items.select_related('book')),
            Decimal('0.00'),
        )

    @property
    def has_stock_issues(self) -> bool:
        return any(item.exceeds_stock for item in self.items.select_related('book'))

    @staticmethod
    def _validate_quantity_value(quantity) -> int:
        if isinstance(quantity, bool) or not isinstance(quantity, int):
            raise ValidationError('Quantity must be a whole number.')
        if quantity < 1:
            raise ValidationError('Quantity must be at least 1.')
        return quantity

    @staticmethod
    def _validate_stock(book: Book, requested_quantity: int) -> None:
        if book.stock <= 0:
            raise ValidationError(f'"{book.title}" is currently out of stock.')
        if requested_quantity > book.stock:
            raise ValidationError(
                f'Only {book.stock} copy/copies of "{book.title}" available in stock.'
            )

    @transaction.atomic
    def add_book(self, book: Book, quantity: int = 1):
        """Add a book to the cart or increment its quantity if already present."""
        qty = self._validate_quantity_value(quantity)
        existing_item = self.items.select_for_update().filter(book=book).first()
        new_quantity = (existing_item.quantity + qty) if existing_item else qty
        self._validate_stock(book, new_quantity)

        if existing_item:
            existing_item.quantity = new_quantity
            existing_item.save(update_fields=['quantity', 'updated_at'])
            self.save(update_fields=['updated_at'])
            return existing_item, False

        item = CartItem.objects.create(cart=self, book=book, quantity=new_quantity)
        self.save(update_fields=['updated_at'])
        return item, True

    @transaction.atomic
    def update_item_quantity(self, item: 'CartItem', quantity: int) -> 'CartItem':
        """Update the quantity of an existing cart item with stock validation."""
        if item.cart_id != self.pk:
            raise ValidationError('Cart item does not belong to this cart.')
        qty = self._validate_quantity_value(quantity)
        self._validate_stock(item.book, qty)

        item.quantity = qty
        item.save(update_fields=['quantity', 'updated_at'])
        self.save(update_fields=['updated_at'])
        return item


class CartItem(models.Model):
    cart = models.ForeignKey(
        Cart,
        on_delete=models.CASCADE,
        related_name='items',
    )
    book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name='cart_items',
    )
    quantity = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
    )
    added_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['added_at', 'id']
        constraints = [
            models.UniqueConstraint(
                fields=['cart', 'book'],
                name='unique_book_per_cart',
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gte=1),
                name='cart_item_quantity_gte_1',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.book.title} x {self.quantity}'

    @property
    def unit_price(self) -> Decimal:
        return self.book.effective_price

    @property
    def subtotal(self) -> Decimal:
        return self.unit_price * self.quantity

    @property
    def savings(self) -> Decimal:
        if self.book.has_discount:
            return (self.book.regular_price - self.book.effective_price) * self.quantity
        return Decimal('0.00')

    @property
    def exceeds_stock(self) -> bool:
        return self.quantity > self.book.stock

    def clean(self) -> None:
        super().clean()
        if self.quantity is None or self.quantity < 1:
            raise ValidationError({'quantity': 'Quantity must be at least 1.'})
        if self.book_id:
            if self.book.stock <= 0:
                raise ValidationError(
                    {'book': f'"{self.book.title}" is currently out of stock.'}
                )
            if self.quantity > self.book.stock:
                raise ValidationError(
                    {
                        'quantity': (
                            f'Only {self.book.stock} copy/copies of '
                            f'"{self.book.title}" available in stock.'
                        )
                    }
                )
