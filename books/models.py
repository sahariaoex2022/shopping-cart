from decimal import Decimal
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg
from django.urls import reverse
from django.utils.text import slugify


def _unique_slug(instance, source_value: str, fallback_prefix: str = 'item') -> str:
    base = slugify(source_value) or f'{fallback_prefix}-{uuid.uuid4().hex[:6]}'
    slug = base
    model_cls = instance.__class__
    counter = 2
    while model_cls.objects.filter(slug=slug).exclude(pk=instance.pk).exists():
        slug = f'{base}-{counter}'
        counter += 1
    return slug


class Category(models.Model):
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        verbose_name_plural = 'Categories'

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _unique_slug(self, self.name, 'category')
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class Author(models.Model):
    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=280, unique=True, blank=True)
    bio = models.TextField(blank=True)
    photo = models.ImageField(upload_to='authors/', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _unique_slug(self, self.name, 'author')
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class Book(models.Model):
    FORMAT_PAPERBACK = 'PAPERBACK'
    FORMAT_HARDCOVER = 'HARDCOVER'
    FORMAT_CHOICES = [
        (FORMAT_PAPERBACK, 'Paperback'),
        (FORMAT_HARDCOVER, 'Hardcover'),
    ]

    title = models.CharField(max_length=255)
    slug = models.SlugField(max_length=280, unique=True, blank=True)
    author = models.ForeignKey(
        Author,
        on_delete=models.CASCADE,
        related_name='books',
    )
    co_authors = models.ManyToManyField(
        Author,
        blank=True,
        related_name='co_authored_books',
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='books',
    )
    publisher = models.CharField(max_length=255, blank=True)
    edition = models.CharField(max_length=100, blank=True, default='1st Edition')
    book_format = models.CharField(
        max_length=20,
        choices=FORMAT_CHOICES,
        default=FORMAT_PAPERBACK,
    )
    isbn = models.CharField(max_length=32, unique=True, blank=True, null=True)
    publication_year = models.PositiveIntegerField(blank=True, null=True)
    synopsis = models.TextField(blank=True)
    cover_image = models.ImageField(upload_to='books/covers/', blank=True, null=True)
    regular_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    discount_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        blank=True,
        null=True,
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    stock = models.PositiveIntegerField(default=0)
    is_featured = models.BooleanField(default=False)
    is_trending = models.BooleanField(default=False)
    is_special_offer = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', 'title']

    def clean(self) -> None:
        super().clean()
        if (
            self.discount_price is not None
            and self.regular_price is not None
            and self.discount_price > self.regular_price
        ):
            raise ValidationError(
                {'discount_price': 'Discount price cannot exceed the regular price.'}
            )

    def save(self, *args, **kwargs):
        if self.isbn == '':
            self.isbn = None
        if not self.slug:
            self.slug = _unique_slug(self, self.title, 'book')
        super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return reverse('books:book_detail', kwargs={'slug': self.slug})

    @property
    def effective_price(self) -> Decimal:
        if self.discount_price is not None and self.discount_price < self.regular_price:
            return self.discount_price
        return self.regular_price

    @property
    def price(self) -> Decimal:
        """Alias for the active selling price."""
        return self.effective_price

    @property
    def has_discount(self) -> bool:
        return self.discount_price is not None and self.discount_price < self.regular_price

    @property
    def discount_percentage(self) -> int:
        if not self.has_discount or self.regular_price <= 0:
            return 0
        saved = self.regular_price - self.discount_price
        return int((saved / self.regular_price) * 100)

    @property
    def is_in_stock(self) -> bool:
        return self.stock > 0

    @property
    def is_low_stock(self) -> bool:
        return 0 < self.stock <= 5

    @property
    def average_rating(self) -> float:
        agg = self.reviews.aggregate(avg=Avg('rating'))['avg']
        return round(float(agg), 1) if agg else 0.0

    @property
    def review_count(self) -> int:
        return self.reviews.count()

    def __str__(self) -> str:
        return f'{self.title} by {self.author.name}'


class BookImage(models.Model):
    book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name='images',
    )
    image = models.ImageField(upload_to='books/gallery/')
    caption = models.CharField(max_length=150, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['sort_order', 'id']

    def __str__(self) -> str:
        return f'{self.book.title} — {self.caption or "Gallery Image"}'


class Review(models.Model):
    book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name='reviews',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='book_reviews',
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['book', 'user'],
                name='unique_review_per_user_book',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.book.title} ({self.rating}/5 by {self.user.username})'


class Wishlist(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='wishlist_items',
    )
    book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name='wishlisted_by',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'book'],
                name='unique_wishlist_user_book',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.user.username} -> {self.book.title}'
