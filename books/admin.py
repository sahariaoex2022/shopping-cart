from django.contrib import admin

from .models import Author, Book, BookImage, Category, Review, Wishlist


class BookImageInline(admin.TabularInline):
    model = BookImage
    extra = 1


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'created_at')
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ('name',)


@admin.register(Author)
class AuthorAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'created_at')
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ('name',)


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'author',
        'category',
        'regular_price',
        'discount_price',
        'stock',
        'is_featured',
        'is_trending',
    )
    list_filter = ('category', 'is_featured', 'is_trending', 'is_special_offer', 'book_format')
    search_fields = ('title', 'author__name', 'isbn', 'publisher')
    prepopulated_fields = {'slug': ('title',)}
    inlines = [BookImageInline]


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ('book', 'user', 'rating', 'created_at')
    list_filter = ('rating',)


@admin.register(Wishlist)
class WishlistAdmin(admin.ModelAdmin):
    list_display = ('user', 'book', 'created_at')
