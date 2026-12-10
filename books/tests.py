from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Author, Book, Category, Review, Wishlist

User = get_user_model()


class CatalogTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='reader', password='password123')
        self.cat_tech = Category.objects.create(name='Software')
        self.cat_fiction = Category.objects.create(name='Fiction')
        self.author_a = Author.objects.create(name='Robert Martin')
        self.author_b = Author.objects.create(name='Humayun Ahmed')

        self.book_1 = Book.objects.create(
            title='Clean Code',
            author=self.author_a,
            category=self.cat_tech,
            isbn='9780132350884',
            regular_price=Decimal('600.00'),
            discount_price=Decimal('500.00'),
            stock=10,
            is_featured=True,
        )
        self.book_2 = Book.objects.create(
            title='Himu Rimande',
            author=self.author_b,
            category=self.cat_fiction,
            isbn='9789844123011',
            regular_price=Decimal('250.00'),
            stock=5,
            is_trending=True,
        )

    def test_homepage_renders(self):
        resp = self.client.get(reverse('books:home'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'BookNest')
        self.assertContains(resp, 'Clean Code')

    def test_search_by_isbn_category_price_and_sorting(self):
        # Search by ISBN
        resp = self.client.get(reverse('books:book_list'), {'q': '9780132350884'})
        self.assertEqual([b.pk for b in resp.context['books']], [self.book_1.pk])

        # Category filter
        resp = self.client.get(reverse('books:book_list'), {'category': self.cat_fiction.slug})
        self.assertEqual([b.pk for b in resp.context['books']], [self.book_2.pk])

        # Price range filter
        resp = self.client.get(reverse('books:book_list'), {'min_price': '400', 'max_price': '550'})
        self.assertEqual([b.pk for b in resp.context['books']], [self.book_1.pk])

        # Sort price_asc
        resp = self.client.get(reverse('books:book_list'), {'sort': 'price_asc'})
        books = list(resp.context['books'])
        self.assertEqual(books[0].pk, self.book_2.pk)
        self.assertEqual(books[1].pk, self.book_1.pk)

    def test_book_detail_reviews_and_wishlist(self):
        resp = self.client.get(reverse('books:book_detail', args=[self.book_1.slug]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, '9780132350884')

        self.client.login(username='reader', password='password123')

        # Add review
        self.client.post(
            reverse('books:add_review', args=[self.book_1.slug]),
            {'rating': 5, 'comment': 'Must read for every developer!'},
        )
        self.assertEqual(Review.objects.filter(book=self.book_1, user=self.user).count(), 1)
        self.assertEqual(self.book_1.average_rating, 5.0)

        # Toggle wishlist on & off
        self.client.post(reverse('books:toggle_wishlist', args=[self.book_1.id]))
        self.assertTrue(Wishlist.objects.filter(user=self.user, book=self.book_1).exists())
        self.client.post(reverse('books:toggle_wishlist', args=[self.book_1.id]))
        self.assertFalse(Wishlist.objects.filter(user=self.user, book=self.book_1).exists())

        # ManyToManyField co_authors relationship
        self.book_1.co_authors.add(self.author_b)
        self.assertIn(self.author_b, self.book_1.co_authors.all())
        self.assertIn(self.book_1, self.author_b.co_authored_books.all())
