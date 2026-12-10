from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from books.models import Author, Book, Category
from orders.models import Coupon

from .models import Cart, CartItem

User = get_user_model()


class CartModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='alice', password='password123')
        self.author = Author.objects.create(name='Robert C. Martin')
        self.category = Category.objects.create(name='Software')
        self.book_a = Book.objects.create(
            title='Clean Code',
            author=self.author,
            category=self.category,
            regular_price=Decimal('40.00'),
            discount_price=Decimal('30.00'),
            stock=5,
        )
        self.book_b = Book.objects.create(
            title='Fluent Python',
            author=self.author,
            category=self.category,
            regular_price=Decimal('45.50'),
            stock=3,
        )
        self.out_of_stock_book = Book.objects.create(
            title='Rare Edition',
            author=self.author,
            regular_price=Decimal('20.00'),
            stock=0,
        )

    def test_one_active_cart_per_user_enforced(self):
        Cart.objects.create(user=self.user, is_active=True)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Cart.objects.create(user=self.user, is_active=True)

    def test_add_book_uses_discount_price_and_increments_duplicate(self):
        cart = Cart.get_or_create_active(self.user)
        item, created = cart.add_book(self.book_a, quantity=2)
        self.assertTrue(created)
        self.assertEqual(item.unit_price, Decimal('30.00'))
        self.assertEqual(item.subtotal, Decimal('60.00'))
        self.assertEqual(item.savings, Decimal('20.00'))

        updated, created_again = cart.add_book(self.book_a, quantity=2)
        self.assertFalse(created_again)
        self.assertEqual(updated.quantity, 4)
        self.assertEqual(updated.subtotal, Decimal('120.00'))

    def test_stock_validation_prevents_overselling(self):
        cart = Cart.get_or_create_active(self.user)
        with self.assertRaises(ValidationError):
            cart.add_book(self.out_of_stock_book, quantity=1)
        with self.assertRaises(ValidationError):
            cart.add_book(self.book_a, quantity=6)
        cart.add_book(self.book_a, quantity=3)
        with self.assertRaises(ValidationError):
            cart.add_book(self.book_a, quantity=3)


class CartViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='reader', password='password123')
        self.other_user = User.objects.create_user(username='other', password='password123')
        self.author = Author.objects.create(name='William S. Vincent')
        self.book_a = Book.objects.create(
            title='Django for Professionals',
            author=self.author,
            regular_price=Decimal('400.00'),
            stock=5,
        )
        self.book_b = Book.objects.create(
            title='Two Scoops of Django',
            author=self.author,
            regular_price=Decimal('250.00'),
            stock=2,
        )
        self.coupon = Coupon.objects.create(
            code='SAVE10',
            discount_type=Coupon.TYPE_PERCENT,
            discount_value=Decimal('10.00'),
            min_order_amount=Decimal('200.00'),
            is_active=True,
        )

    def test_anonymous_redirected_to_login(self):
        urls = [
            ('get', reverse('cart:cart_detail')),
            ('post', reverse('cart:add_to_cart', args=[self.book_a.id])),
            ('post', reverse('cart:buy_now', args=[self.book_a.id])),
            ('post', reverse('cart:update_cart_item', args=[1])),
            ('post', reverse('cart:remove_cart_item', args=[1])),
        ]
        for method, url in urls:
            resp = getattr(self.client, method)(url)
            self.assertEqual(resp.status_code, 302)
            self.assertIn(reverse('accounts:login'), resp.url)

    def test_cart_crud_and_coupon_flow(self):
        self.client.login(username='reader', password='password123')

        # Add book
        resp = self.client.post(reverse('cart:add_to_cart', args=[self.book_a.id]), {'quantity': '2'})
        self.assertRedirects(resp, reverse('cart:cart_detail'))
        cart = Cart.get_or_create_active(self.user)
        item = cart.items.get(book=self.book_a)
        self.assertEqual(item.quantity, 2)

        # Apply coupon
        resp = self.client.post(reverse('cart:apply_coupon'), {'code': 'SAVE10'})
        self.assertRedirects(resp, reverse('cart:cart_detail'))

        detail = self.client.get(reverse('cart:cart_detail'))
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.context['cart_total'], Decimal('800.00'))
        self.assertEqual(detail.context['coupon_discount'], Decimal('80.00'))
        self.assertEqual(detail.context['grand_total'], Decimal('780.00'))  # 720 + 60 delivery

        # Update quantity
        self.client.post(reverse('cart:update_cart_item', args=[item.id]), {'quantity': '4'})
        item.refresh_from_db()
        self.assertEqual(item.quantity, 4)

        # Reject exceeding stock
        self.client.post(reverse('cart:update_cart_item', args=[item.id]), {'quantity': '99'})
        item.refresh_from_db()
        self.assertEqual(item.quantity, 4)

        # Remove item
        self.client.post(reverse('cart:remove_cart_item', args=[item.id]))
        self.assertEqual(cart.items.count(), 0)

    def test_buy_now_redirects_to_checkout(self):
        self.client.login(username='reader', password='password123')
        resp = self.client.post(reverse('cart:buy_now', args=[self.book_a.id]), {'quantity': '1'})
        self.assertRedirects(resp, reverse('orders:checkout'))

    def test_cross_user_cart_isolation(self):
        other_cart = Cart.get_or_create_active(self.other_user)
        other_item, _ = other_cart.add_book(self.book_a, quantity=1)

        self.client.login(username='reader', password='password123')
        self.assertEqual(
            self.client.post(reverse('cart:update_cart_item', args=[other_item.id]), {'quantity': '2'}).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(reverse('cart:remove_cart_item', args=[other_item.id])).status_code,
            404,
        )
