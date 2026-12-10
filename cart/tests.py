from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from books.models import Book

from .models import Cart, CartItem

User = get_user_model()


class CartModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='alice',
            password='password123',
        )
        self.other_user = User.objects.create_user(
            username='bob',
            password='password123',
        )
        self.book_a = Book.objects.create(
            title='Clean Code',
            author='Robert C. Martin',
            price=Decimal('30.00'),
            stock=5,
        )
        self.book_b = Book.objects.create(
            title='Fluent Python',
            author='Luciano Ramalho',
            price=Decimal('45.50'),
            stock=3,
        )
        self.out_of_stock_book = Book.objects.create(
            title='Rare Edition',
            author='Unknown',
            price=Decimal('20.00'),
            stock=0,
        )

    def test_one_active_cart_per_user_enforced(self):
        Cart.objects.create(user=self.user, is_active=True)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Cart.objects.create(user=self.user, is_active=True)

    def test_user_can_have_inactive_carts_and_one_active_cart(self):
        inactive_1 = Cart.objects.create(user=self.user, is_active=False)
        inactive_2 = Cart.objects.create(user=self.user, is_active=False)
        active = Cart.get_or_create_active(self.user)

        self.assertFalse(inactive_1.is_active)
        self.assertFalse(inactive_2.is_active)
        self.assertTrue(active.is_active)
        self.assertEqual(Cart.get_or_create_active(self.user).pk, active.pk)

    def test_add_book_creates_item_and_increments_on_duplicate(self):
        cart = Cart.get_or_create_active(self.user)

        item, created = cart.add_book(self.book_a, quantity=2)
        self.assertTrue(created)
        self.assertEqual(item.quantity, 2)
        self.assertEqual(item.unit_price, Decimal('30.00'))
        self.assertEqual(item.subtotal, Decimal('60.00'))

        updated_item, created_again = cart.add_book(self.book_a, quantity=2)
        self.assertFalse(created_again)
        self.assertEqual(updated_item.pk, item.pk)
        self.assertEqual(updated_item.quantity, 4)
        self.assertEqual(updated_item.subtotal, Decimal('120.00'))
        self.assertEqual(cart.items.count(), 1)

    def test_unique_book_per_cart_constraint(self):
        cart = Cart.get_or_create_active(self.user)
        CartItem.objects.create(cart=cart, book=self.book_a, quantity=1)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                CartItem.objects.create(cart=cart, book=self.book_a, quantity=1)

    def test_cart_total_price_and_total_items(self):
        cart = Cart.get_or_create_active(self.user)
        self.assertEqual(cart.total_price, Decimal('0.00'))
        self.assertEqual(cart.total_items, 0)

        cart.add_book(self.book_a, quantity=2)  # 60.00
        cart.add_book(self.book_b, quantity=3)  # 136.50

        self.assertEqual(cart.total_items, 5)
        self.assertEqual(cart.total_price, Decimal('196.50'))

    def test_add_book_stock_and_quantity_validation(self):
        cart = Cart.get_or_create_active(self.user)

        with self.assertRaises(ValidationError):
            cart.add_book(self.out_of_stock_book, quantity=1)

        with self.assertRaises(ValidationError):
            cart.add_book(self.book_a, quantity=0)

        with self.assertRaises(ValidationError):
            cart.add_book(self.book_a, quantity=-2)

        with self.assertRaises(ValidationError):
            cart.add_book(self.book_a, quantity=6)

        cart.add_book(self.book_a, quantity=3)
        with self.assertRaises(ValidationError):
            cart.add_book(self.book_a, quantity=3)  # 3 + 3 > 5

        item = cart.items.get(book=self.book_a)
        self.assertEqual(item.quantity, 3)

    def test_update_item_quantity_validation(self):
        cart = Cart.get_or_create_active(self.user)
        item, _ = cart.add_book(self.book_a, quantity=2)

        cart.update_item_quantity(item, 5)
        item.refresh_from_db()
        self.assertEqual(item.quantity, 5)

        with self.assertRaises(ValidationError):
            cart.update_item_quantity(item, 6)

        with self.assertRaises(ValidationError):
            cart.update_item_quantity(item, 0)

        item.refresh_from_db()
        self.assertEqual(item.quantity, 5)

    def test_cart_item_full_clean_validates_stock(self):
        cart = Cart.get_or_create_active(self.user)
        invalid_item = CartItem(cart=cart, book=self.book_b, quantity=10)
        with self.assertRaises(ValidationError):
            invalid_item.full_clean()

        oos_item = CartItem(cart=cart, book=self.out_of_stock_book, quantity=1)
        with self.assertRaises(ValidationError):
            oos_item.full_clean()

    def test_exceeds_stock_flag_when_inventory_drops(self):
        cart = Cart.get_or_create_active(self.user)
        item, _ = cart.add_book(self.book_a, quantity=4)
        self.assertFalse(item.exceeds_stock)
        self.assertFalse(cart.has_stock_issues)

        self.book_a.stock = 2
        self.book_a.save()
        item.refresh_from_db()

        self.assertTrue(item.exceeds_stock)
        self.assertTrue(cart.has_stock_issues)


class CartViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='reader',
            password='password123',
        )
        self.other_user = User.objects.create_user(
            username='other',
            password='password123',
        )
        self.book_a = Book.objects.create(
            title='Django for Professionals',
            author='William S. Vincent',
            price=Decimal('40.00'),
            stock=5,
        )
        self.book_b = Book.objects.create(
            title='Two Scoops of Django',
            author='Daniel Roy Greenfeld',
            price=Decimal('25.50'),
            stock=2,
        )
        self.oos_book = Book.objects.create(
            title='Out of Stock Book',
            author='Nobody',
            price=Decimal('15.00'),
            stock=0,
        )

    def test_anonymous_user_redirected_to_login(self):
        urls = [
            ('get', reverse('cart:cart_detail')),
            ('post', reverse('cart:add_to_cart', args=[self.book_a.id])),
            ('post', reverse('cart:update_cart_item', args=[1])),
            ('post', reverse('cart:remove_cart_item', args=[1])),
            ('post', reverse('cart:clear_cart')),
        ]
        for method, url in urls:
            response = getattr(self.client, method)(url)
            self.assertEqual(response.status_code, 302)
            self.assertIn(reverse('login'), response.url)

    def test_add_to_cart_and_increment_duplicate_via_view(self):
        self.client.login(username='reader', password='password123')
        add_url = reverse('cart:add_to_cart', args=[self.book_a.id])

        resp_1 = self.client.post(add_url, {'quantity': '2'})
        self.assertRedirects(resp_1, reverse('cart:cart_detail'))

        cart = Cart.objects.get(user=self.user, is_active=True)
        item = cart.items.get(book=self.book_a)
        self.assertEqual(item.quantity, 2)

        resp_2 = self.client.post(add_url, {'quantity': '1'})
        self.assertRedirects(resp_2, reverse('cart:cart_detail'))
        item.refresh_from_db()
        self.assertEqual(item.quantity, 3)

    def test_add_to_cart_get_not_allowed(self):
        self.client.login(username='reader', password='password123')
        response = self.client.get(reverse('cart:add_to_cart', args=[self.book_a.id]))
        self.assertEqual(response.status_code, 405)

    def test_add_to_cart_rejects_invalid_and_excess_stock(self):
        self.client.login(username='reader', password='password123')

        # Out of stock
        response = self.client.post(
            reverse('cart:add_to_cart', args=[self.oos_book.id]),
            {'quantity': '1'},
            follow=True,
        )
        self.assertContains(response, 'out of stock')
        self.assertEqual(CartItem.objects.count(), 0)

        # Exceeding stock
        response = self.client.post(
            reverse('cart:add_to_cart', args=[self.book_b.id]),
            {'quantity': '3'},
            follow=True,
        )
        self.assertContains(response, 'Only 2 copy/copies')
        self.assertEqual(CartItem.objects.count(), 0)

        # Invalid quantity values
        for bad_qty in ['0', '-1', 'abc']:
            response = self.client.post(
                reverse('cart:add_to_cart', args=[self.book_a.id]),
                {'quantity': bad_qty},
                follow=True,
            )
            self.assertEqual(CartItem.objects.count(), 0)
            self.assertEqual(response.status_code, 200)

    def test_cart_detail_displays_books_quantity_unit_price_subtotal_and_total(self):
        self.client.login(username='reader', password='password123')
        cart = Cart.get_or_create_active(self.user)
        cart.add_book(self.book_a, quantity=2)  # ৳ 40 x 2 = ৳ 80
        cart.add_book(self.book_b, quantity=1)  # ৳ 25.50 x 1 = ৳ 25.50

        response = self.client.get(reverse('cart:cart_detail'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'cart/cart_detail.html')
        self.assertContains(response, 'Django for Professionals')
        self.assertContains(response, 'Two Scoops of Django')
        self.assertContains(response, '৳ 40')
        self.assertContains(response, '৳ 80')
        self.assertContains(response, '৳ 25.50')
        self.assertContains(response, '৳ 105.50')
        self.assertEqual(response.context['cart_total'], Decimal('105.50'))
        self.assertEqual(response.context['shipping_cost'], Decimal('50.00'))
        self.assertEqual(response.context['order_total'], Decimal('155.50'))
        self.assertEqual(response.context['grand_total'], Decimal('155.50'))
        self.assertFalse(response.context['qualifies_free_shipping'])
        self.assertEqual(response.context['cart_item_count'], 3)

    def test_free_shipping_unlocked_at_threshold(self):
        self.client.login(username='reader', password='password123')
        expensive_book = Book.objects.create(
            title='Collector Box Set',
            author='Author',
            price=Decimal('600.00'),
            stock=5,
        )
        cart = Cart.get_or_create_active(self.user)
        cart.add_book(expensive_book, quantity=2)  # ৳ 1,200

        response = self.client.get(reverse('cart:cart_detail'))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['qualifies_free_shipping'])
        self.assertEqual(response.context['shipping_cost'], Decimal('0.00'))
        self.assertEqual(response.context['order_total'], Decimal('1200.00'))
        self.assertEqual(response.context['grand_total'], Decimal('1200.00'))
        self.assertContains(response, '৳ 1,200')

    def test_update_cart_item_quantity_via_view(self):
        self.client.login(username='reader', password='password123')
        cart = Cart.get_or_create_active(self.user)
        item, _ = cart.add_book(self.book_a, quantity=1)

        update_url = reverse('cart:update_cart_item', args=[item.id])

        # Valid update
        response = self.client.post(update_url, {'quantity': '4'})
        self.assertRedirects(response, reverse('cart:cart_detail'))
        item.refresh_from_db()
        self.assertEqual(item.quantity, 4)

        # Exceeding stock rejected without mutating item
        response = self.client.post(update_url, {'quantity': '99'}, follow=True)
        self.assertContains(response, 'Only 5 copy/copies')
        item.refresh_from_db()
        self.assertEqual(item.quantity, 4)

        # Invalid quantity rejected without mutating item
        response = self.client.post(update_url, {'quantity': '0'}, follow=True)
        self.assertContains(response, 'at least 1')
        item.refresh_from_db()
        self.assertEqual(item.quantity, 4)

    def test_remove_cart_item_via_view(self):
        self.client.login(username='reader', password='password123')
        cart = Cart.get_or_create_active(self.user)
        item_a, _ = cart.add_book(self.book_a, quantity=2)
        cart.add_book(self.book_b, quantity=1)

        response = self.client.post(reverse('cart:remove_cart_item', args=[item_a.id]))
        self.assertRedirects(response, reverse('cart:cart_detail'))
        self.assertFalse(CartItem.objects.filter(pk=item_a.id).exists())
        self.assertEqual(cart.total_price, Decimal('25.50'))
        self.assertEqual(cart.total_items, 1)

    def test_user_cannot_update_or_remove_another_users_cart_item(self):
        other_cart = Cart.get_or_create_active(self.other_user)
        other_item, _ = other_cart.add_book(self.book_a, quantity=2)

        self.client.login(username='reader', password='password123')

        update_resp = self.client.post(
            reverse('cart:update_cart_item', args=[other_item.id]),
            {'quantity': '1'},
        )
        self.assertEqual(update_resp.status_code, 404)

        remove_resp = self.client.post(
            reverse('cart:remove_cart_item', args=[other_item.id]),
        )
        self.assertEqual(remove_resp.status_code, 404)

        other_item.refresh_from_db()
        self.assertEqual(other_item.quantity, 2)

    def test_clear_cart_via_view(self):
        self.client.login(username='reader', password='password123')
        cart = Cart.get_or_create_active(self.user)
        cart.add_book(self.book_a, quantity=2)
        cart.add_book(self.book_b, quantity=1)

        response = self.client.post(reverse('cart:clear_cart'), follow=True)
        self.assertRedirects(response, reverse('cart:cart_detail'))
        self.assertEqual(cart.items.count(), 0)
        self.assertContains(response, 'Your shopping cart is currently empty.')
