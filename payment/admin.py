from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html
from .models import Item, Order, Tax, Discount, OrderItem

# Register your models here.
class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 1
    raw_id_fields = ('item',)

@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ('name', 'price', 'currency', 'stock', 'stripe_price_id')
    list_filter = ('currency',)
    search_fields = ('name', 'description')

@admin.register(Tax)
class TaxAdmin(admin.ModelAdmin):
    list_display = ('name', 'percentage', 'stripe_tax_id')
    search_fields = ('name',)

@admin.register(Discount)
class DiscountAdmin(admin.ModelAdmin):
    list_display = ('name', 'percentage', 'stripe_coupon_id')
    search_fields = ('name',)

@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'created_at', 'item_count', 'total_price', 'get_currency', 'status', 'stripe_session_id')
    list_filter = ('status', 'created_at')
    readonly_fields = ('created_at', 'updated_at', 'total_price')
    inlines = [OrderItemInline]
    actions = ['mark_as_paid', 'mark_as_failed', 'cancel_order']
    
    def item_count(self, obj):
        return obj.orderitem_set.count()
    item_count.short_description = 'Items'
    
    def mark_as_paid(self, request, queryset):
        for order in queryset:
            if order.status == 'pending':
                order.mark_as_paid()
        self.message_user(request, f"{queryset.count()} orders marked as paid.")
    mark_as_paid.short_description = "Mark selected orders as paid"
    
    def mark_as_failed(self, request, queryset):
        for order in queryset:
            if order.status == 'pending':
                order.mark_as_failed()
        self.message_user(request, f"{queryset.count()} orders marked as failed.")
    mark_as_failed.short_description = "Mark selected orders as failed"
    
    def cancel_order(self, request, queryset):
        for order in queryset:
            if order.status == 'pending':
                order.cancel_order()
        self.message_user(request, f"{queryset.count()} orders cancelled.")
    cancel_order.short_description = "Cancel selected orders"
    
    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        obj.calculate_total()

@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ('order', 'item', 'quantity', 'price', 'total_price')
    list_filter = ('order__status',)
    search_fields = ('item__name', 'order__id')