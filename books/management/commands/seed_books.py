from decimal import Decimal
from io import BytesIO
from pathlib import Path
import textwrap

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from PIL import Image, ImageDraw, ImageFont

from accounts.models import Address, Profile
from books.models import Author, Book, BookImage, Category
from orders.models import Coupon

User = get_user_model()

PALETTES = [
    ((15, 118, 110), (19, 78, 74), (253, 230, 138)),
    ((30, 58, 138), (15, 23, 42), (147, 197, 253)),
    ((124, 45, 18), (67, 20, 7), (253, 186, 116)),
    ((88, 28, 135), (46, 16, 101), (216, 180, 254)),
    ((159, 18, 57), (76, 5, 25), (253, 164, 175)),
    ((6, 95, 70), (6, 78, 59), (167, 243, 208)),
]


def _generate_book_cover_png(title: str, author: str, category: str, palette_idx: int, is_back: bool = False) -> ContentFile:
    top_rgb, bot_rgb, accent_rgb = PALETTES[palette_idx % len(PALETTES)]
    width, height = 450, 600
    img = Image.new('RGB', (width, height), top_rgb)
    draw = ImageDraw.Draw(img)

    # Vertical gradient
    for y in range(height):
        ratio = y / height
        r = int(top_rgb[0] * (1 - ratio) + bot_rgb[0] * ratio)
        g = int(top_rgb[1] * (1 - ratio) + bot_rgb[1] * ratio)
        b = int(top_rgb[2] * (1 - ratio) + bot_rgb[2] * ratio)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    # Decorative spine & frame
    draw.rectangle([(0, 0), (22, height)], fill=(0, 0, 0))
    draw.rectangle([(42, 36), (width - 36, height - 36)], outline=accent_rgb, width=3)
    draw.rectangle([(54, 48), (width - 48, height - 48)], outline=(255, 255, 255), width=1)

    font_lg = ImageFont.load_default(size=32)
    font_md = ImageFont.load_default(size=20)
    font_sm = ImageFont.load_default(size=16)

    if is_back:
        draw.text((74, 80), 'BOOKNEST EDITION — BACK COVER', fill=accent_rgb, font=font_sm)
        summary = (
            f'"{title}" by {author} is an acclaimed volume in {category}. '
            'Printed on archival acid-free paper with curated chapter notes and reader guide.'
        )
        y_pos = 160
        for line in textwrap.wrap(summary, width=30):
            draw.text((74, y_pos), line, fill=(241, 245, 249), font=font_md)
            y_pos += 34
        draw.rectangle([(74, height - 135), (width - 74, height - 75)], fill=(255, 255, 255))
        draw.text((115, height - 115), 'ISBN VERIFIED  |  BOOKNEST', fill=(15, 23, 42), font=font_sm)
    else:
        draw.text((74, 78), category.upper()[:28], fill=accent_rgb, font=font_sm)
        draw.line([(74, 112), (220, 112)], fill=accent_rgb, width=2)

        y_pos = 165
        for line in textwrap.wrap(title, width=18)[:5]:
            draw.text((74, y_pos), line, fill=(255, 255, 255), font=font_lg)
            y_pos += 44

        draw.line([(74, height - 145), (width - 74, height - 145)], fill=accent_rgb, width=1)
        draw.text((74, height - 125), f'by {author}'[:32], fill=(226, 232, 240), font=font_md)
        draw.text((74, height - 88), 'BookNest Press', fill=accent_rgb, font=font_sm)

    buffer = BytesIO()
    img.save(buffer, format='PNG')
    filename = f'{"back" if is_back else "cover"}_{palette_idx}.png'
    return ContentFile(buffer.getvalue(), name=filename)


class Command(BaseCommand):
    help = 'Seed BookNest categories, authors, books with cover images, coupons, and demo accounts.'

    def handle(self, *args, **options):
        # 1. Demo accounts
        admin_user, admin_created = User.objects.get_or_create(
            username='admin',
            defaults={
                'email': 'admin@booknest.local',
                'first_name': 'BookNest',
                'last_name': 'Admin',
                'is_staff': True,
                'is_superuser': True,
            },
        )
        if admin_created:
            admin_user.set_password('admin123')
            admin_user.save()
        else:
            if not admin_user.is_staff or not admin_user.is_superuser:
                admin_user.is_staff = True
                admin_user.is_superuser = True
                admin_user.save()

        reader_user, reader_created = User.objects.get_or_create(
            username='reader',
            defaults={
                'email': 'reader@booknest.local',
                'first_name': 'Ayesha',
                'last_name': 'Rahman',
            },
        )
        if reader_created:
            reader_user.set_password('reader123')
            reader_user.save()
            profile, _ = Profile.objects.get_or_create(user=reader_user)
            profile.phone = '01711000000'
            profile.bio = 'Avid reader of software engineering and classic fiction.'
            profile.save()
            Address.objects.get_or_create(
                user=reader_user,
                label='Home',
                defaults={
                    'full_name': 'Ayesha Rahman',
                    'email': 'reader@booknest.local',
                    'phone': '01711000000',
                    'address_line': 'House 18, Road 7, Dhanmondi',
                    'district': 'Dhaka',
                    'postal_code': '1209',
                    'is_default': True,
                },
            )

        # 2. Categories
        category_specs = [
            ('Software Engineering', 'Clean architecture, Django, Python, and modern engineering.'),
            ('Fiction & Literature', 'Timeless novels, Bangla classics, and contemporary storytelling.'),
            ('Self-Development', 'Productivity, deep work, and habit-building guides.'),
            ('Science & History', 'Human history, astrophysics, and scientific breakthroughs.'),
            ('Business & Finance', 'Entrepreneurship, startups, and personal finance essentials.'),
            ('Academic & Classics', 'University references and collector literary editions.'),
        ]
        categories = {}
        for name, desc in category_specs:
            cat, _ = Category.objects.update_or_create(
                name=name,
                defaults={'description': desc},
            )
            categories[name] = cat

        # 3. Authors
        author_specs = [
            ('Robert C. Martin', 'Software craftsman and author of Clean Code and Clean Architecture.'),
            ('William S. Vincent', 'Django Software Foundation board member and educator.'),
            ('Luciano Ramalho', 'Python core community speaker and author of Fluent Python.'),
            ('Humayun Ahmed', 'Beloved Bangladeshi novelist, dramatist, and filmmaker.'),
            ('Satyajit Ray', 'Academy Award-winning filmmaker and creator of Feluda & Professor Shonku.'),
            ('James Clear', 'Author and speaker focused on habits, decision-making, and continuous improvement.'),
            ('Yuval Noah Harari', 'Historian and bestselling author of Sapiens and Homo Deus.'),
            ('Morgan Housel', 'Behavioral finance writer and author of The Psychology of Money.'),
        ]
        authors = {}
        for name, bio in author_specs:
            author, _ = Author.objects.update_or_create(
                name=name,
                defaults={'bio': bio},
            )
            authors[name] = author

        # 4. Books
        book_specs = [
            {
                'title': 'Clean Code: Agile Software Craftsmanship',
                'author': 'Robert C. Martin',
                'category': 'Software Engineering',
                'publisher': 'Pearson Education',
                'edition': '1st Edition',
                'book_format': Book.FORMAT_HARDCOVER,
                'isbn': '9780132350884',
                'publication_year': 2008,
                'regular_price': Decimal('680.00'),
                'discount_price': Decimal('540.00'),
                'stock': 14,
                'is_featured': True,
                'is_trending': True,
                'is_special_offer': True,
                'synopsis': 'A practical handbook on writing readable, maintainable, and testable code through real-world refactoring case studies.',
            },
            {
                'title': 'Django for Professionals',
                'author': 'William S. Vincent',
                'category': 'Software Engineering',
                'publisher': 'WelcomeToCode Press',
                'edition': '5th Edition',
                'book_format': Book.FORMAT_PAPERBACK,
                'isbn': '9781735467238',
                'publication_year': 2024,
                'regular_price': Decimal('620.00'),
                'discount_price': Decimal('520.00'),
                'stock': 18,
                'is_featured': True,
                'is_trending': True,
                'is_special_offer': True,
                'synopsis': 'Build production-ready Django web applications with Docker, PostgreSQL, authentication, search, permissions, and deployment best practices.',
            },
            {
                'title': 'Fluent Python',
                'author': 'Luciano Ramalho',
                'category': 'Software Engineering',
                'publisher': "O'Reilly Media",
                'edition': '2nd Edition',
                'book_format': Book.FORMAT_PAPERBACK,
                'isbn': '9781492056355',
                'publication_year': 2022,
                'regular_price': Decimal('850.00'),
                'discount_price': Decimal('720.00'),
                'stock': 4,
                'is_featured': True,
                'is_trending': True,
                'is_special_offer': False,
                'synopsis': 'Master Python data models, decorators, generators, concurrency, and idiomatic patterns for high-performance Python applications.',
            },
            {
                'title': 'Himu Rimande (Himu Series Collector Edition)',
                'author': 'Humayun Ahmed',
                'category': 'Fiction & Literature',
                'publisher': 'Ananya Prokashoni',
                'edition': 'Collector Edition',
                'book_format': Book.FORMAT_HARDCOVER,
                'isbn': '9789844123011',
                'publication_year': 2010,
                'regular_price': Decimal('350.00'),
                'discount_price': Decimal('280.00'),
                'stock': 25,
                'is_featured': True,
                'is_trending': True,
                'is_special_offer': True,
                'synopsis': 'An iconic chapter in the beloved Himu series blending sharp wit, mystery, and heartfelt Dhaka cityscapes.',
            },
            {
                'title': 'Feluda Samagra Volume 1',
                'author': 'Satyajit Ray',
                'category': 'Fiction & Literature',
                'publisher': 'Ananda Publishers',
                'edition': 'Deluxe Edition',
                'book_format': Book.FORMAT_HARDCOVER,
                'isbn': '9788177564808',
                'publication_year': 2015,
                'regular_price': Decimal('790.00'),
                'discount_price': Decimal('650.00'),
                'stock': 11,
                'is_featured': True,
                'is_trending': False,
                'is_special_offer': True,
                'synopsis': 'The complete first omnibus of Pradosh C. Mitter (Feluda) detective adventures across Kolkata, Rajasthan, and Kathmandu.',
            },
            {
                'title': 'Atomic Habits',
                'author': 'James Clear',
                'category': 'Self-Development',
                'publisher': 'Avery Publishing',
                'edition': 'International Edition',
                'book_format': Book.FORMAT_PAPERBACK,
                'isbn': '9780735211292',
                'publication_year': 2018,
                'regular_price': Decimal('490.00'),
                'discount_price': Decimal('390.00'),
                'stock': 20,
                'is_featured': True,
                'is_trending': True,
                'is_special_offer': True,
                'synopsis': 'An easy and proven framework to build good habits, break bad ones, and master tiny 1% daily improvements.',
            },
            {
                'title': 'Sapiens: A Brief History of Humankind',
                'author': 'Yuval Noah Harari',
                'category': 'Science & History',
                'publisher': 'Harper Perennial',
                'edition': 'Revised Edition',
                'book_format': Book.FORMAT_PAPERBACK,
                'isbn': '9780062316110',
                'publication_year': 2015,
                'regular_price': Decimal('580.00'),
                'discount_price': None,
                'stock': 9,
                'is_featured': False,
                'is_trending': True,
                'is_special_offer': False,
                'synopsis': 'A sweeping exploration of how Homo sapiens came to dominate Earth through cognitive, agricultural, and scientific revolutions.',
            },
            {
                'title': 'The Psychology of Money',
                'author': 'Morgan Housel',
                'category': 'Business & Finance',
                'publisher': 'Harriman House',
                'edition': '1st Edition',
                'book_format': Book.FORMAT_PAPERBACK,
                'isbn': '9780857197689',
                'publication_year': 2020,
                'regular_price': Decimal('460.00'),
                'discount_price': Decimal('375.00'),
                'stock': 16,
                'is_featured': True,
                'is_trending': True,
                'is_special_offer': True,
                'synopsis': 'Timeless lessons on wealth, greed, and happiness showing that financial success is driven more by behavior than spreadsheets.',
            },
            {
                'title': 'Clean Architecture',
                'author': 'Robert C. Martin',
                'category': 'Academic & Classics',
                'publisher': 'Prentice Hall',
                'edition': '1st Edition',
                'book_format': Book.FORMAT_PAPERBACK,
                'isbn': '9780134494166',
                'publication_year': 2017,
                'regular_price': Decimal('640.00'),
                'discount_price': None,
                'stock': 3,
                'is_featured': False,
                'is_trending': False,
                'is_special_offer': False,
                'synopsis': 'Universal rules of software architecture that dramatically improve developer productivity throughout the life of any system.',
            },
            {
                'title': 'Professor Shonku Archive (Rare Out-of-Print)',
                'author': 'Satyajit Ray',
                'category': 'Academic & Classics',
                'publisher': 'Ananda Publishers',
                'edition': 'Limited Collector Print',
                'book_format': Book.FORMAT_HARDCOVER,
                'isbn': '9788177569995',
                'publication_year': 2012,
                'regular_price': Decimal('420.00'),
                'discount_price': None,
                'stock': 0,
                'is_featured': False,
                'is_trending': False,
                'is_special_offer': False,
                'synopsis': 'A rare collector archive of Professor Trilokeshwar Shonku sci-fi diaries. Currently out of stock.',
            },
        ]

        created_books = 0
        for idx, spec in enumerate(book_specs):
            book, created = Book.objects.update_or_create(
                isbn=spec['isbn'],
                defaults={
                    'title': spec['title'],
                    'author': authors[spec['author']],
                    'category': categories[spec['category']],
                    'publisher': spec['publisher'],
                    'edition': spec['edition'],
                    'book_format': spec['book_format'],
                    'publication_year': spec['publication_year'],
                    'regular_price': spec['regular_price'],
                    'discount_price': spec['discount_price'],
                    'stock': spec['stock'],
                    'is_featured': spec['is_featured'],
                    'is_trending': spec['is_trending'],
                    'is_special_offer': spec['is_special_offer'],
                    'synopsis': spec['synopsis'],
                },
            )
            if created:
                created_books += 1

            if not book.cover_image:
                rel_cover = f'books/covers/{book.slug}_cover.png'
                if (Path(settings.MEDIA_ROOT) / rel_cover).exists():
                    book.cover_image.name = rel_cover
                    book.save(update_fields=['cover_image'])
                else:
                    cover_file = _generate_book_cover_png(
                        book.title,
                        book.author.name,
                        spec['category'],
                        idx,
                        is_back=False,
                    )
                    book.cover_image.save(f'{book.slug}_cover.png', cover_file, save=True)

            if not book.images.exists():
                rel_back = f'books/gallery/{book.slug}_back.png'
                if (Path(settings.MEDIA_ROOT) / rel_back).exists():
                    BookImage.objects.create(
                        book=book,
                        image=rel_back,
                        caption='Back Cover Preview',
                        sort_order=1,
                    )
                else:
                    back_file = _generate_book_cover_png(
                        book.title,
                        book.author.name,
                        spec['category'],
                        idx,
                        is_back=True,
                    )
                    gallery_img = BookImage(book=book, caption='Back Cover Preview', sort_order=1)
                    gallery_img.image.save(f'{book.slug}_back.png', back_file, save=True)

        # 5. Coupons
        Coupon.objects.update_or_create(
            code='BOOKNEST10',
            defaults={
                'discount_type': Coupon.TYPE_PERCENT,
                'discount_value': Decimal('10.00'),
                'min_order_amount': Decimal('300.00'),
                'is_active': True,
            },
        )
        Coupon.objects.update_or_create(
            code='WELCOME50',
            defaults={
                'discount_type': Coupon.TYPE_FIXED,
                'discount_value': Decimal('50.00'),
                'min_order_amount': Decimal('200.00'),
                'is_active': True,
            },
        )

        self.stdout.write(
            self.style.SUCCESS(
                f'BookNest seed complete! Created {created_books} new book(s) with covers, '
                f'6 categories, 8 authors, 2 coupons, and demo accounts (admin/admin123, reader/reader123).'
            )
        )
