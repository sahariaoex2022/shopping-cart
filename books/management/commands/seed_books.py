from decimal import Decimal

from django.core.management.base import BaseCommand

from books.models import Book


class Command(BaseCommand):
    help = 'Seed sample Boighor books for local testing.'

    def handle(self, *args, **options):
        sample_books = [
            ('হিমুর হাতে কয়েকটি নীল পদ্ম', 'হুমায়ূন আহমেদ', Decimal('250.00'), 12),
            (
                'Clean Code: A Handbook of Agile Software Craftsmanship',
                'Robert C. Martin',
                Decimal('480.00'),
                3,
            ),
            ('কিশোর সমগ্র (১ম খণ্ড)', 'সত্যজিৎ রায়', Decimal('350.00'), 9),
            ('Django for Professionals', 'William S. Vincent', Decimal('520.00'), 6),
            ('Fluent Python', 'Luciano Ramalho', Decimal('650.00'), 2),
            ('দুষ্প্রাপ্য সংকলন (Out of Stock)', 'অজানা লেখক', Decimal('190.00'), 0),
        ]
        created_count = 0
        for title, author, price, stock in sample_books:
            _, created = Book.objects.update_or_create(
                title=title,
                author=author,
                defaults={'price': price, 'stock': stock},
            )
            if created:
                created_count += 1
        self.stdout.write(
            self.style.SUCCESS(f'Seeded {created_count} new Boighor books.')
        )
