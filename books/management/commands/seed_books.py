from decimal import Decimal

from django.core.management.base import BaseCommand

from books.models import Book


class Command(BaseCommand):
    help = 'Seed sample books for local testing.'

    def handle(self, *args, **options):
        sample_books = [
            ('Clean Code', 'Robert C. Martin', Decimal('34.99'), 10),
            ('Django for Professionals', 'William S. Vincent', Decimal('39.50'), 5),
            ('Two Scoops of Django', 'Daniel Roy Greenfeld', Decimal('45.00'), 8),
            ('Fluent Python', 'Luciano Ramalho', Decimal('52.00'), 3),
            ('Out of Print Classic', 'Anonymous', Decimal('19.99'), 0),
        ]
        created_count = 0
        for title, author, price, stock in sample_books:
            _, created = Book.objects.get_or_create(
                title=title,
                author=author,
                defaults={'price': price, 'stock': stock},
            )
            if created:
                created_count += 1
        self.stdout.write(self.style.SUCCESS(f'Seeded {created_count} sample books.'))
