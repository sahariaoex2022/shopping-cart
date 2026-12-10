from django.contrib import admin

from .models import Coupon, Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ('book_title', 'book_author', 'unit_price', 'quantity', 'subtotal')


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ('code', 'discount_type', 'discount_value', 'min_order_amount', 'is_active', 'expires_at')
    list_filter = ('discount_type', 'is_active')
    search_fields = ('code',)


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        'order_number',
        'user',
        'customer_name',
        'total_amount',
        'payment_method',
        'payment_status',
        'status',
        'created_at',
    )
    list_filter = ('status', 'payment_status', 'payment_method', 'district')
    search_fields = ('order_number', 'customer_name', 'email', 'phone')
    inlines = [OrderItemInline]
