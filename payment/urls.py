from django.urls import path
from . import views

# Register your urls here.
urlpatterns = [
    path('', views.home, name='home'),
    path('item/<int:item_id>/', views.item_detail, name='item_detail'),
    path('buy/<int:item_id>/', views.buy_item, name='buy_item'),
    path('add-to-order/<int:item_id>/', views.add_to_order, name='add_to_order'),
    path('cart/', views.cart_detail, name='cart'),
    path('remove-from-order/<int:item_id>/', views.remove_from_order, name='remove_from_order'),
    path('update-cart-item/<int:item_id>/', views.update_cart_item, name='update_cart_item'),
    path('apply-discount/', views.apply_discount, name='apply_discount'),
    path('apply-tax/', views.apply_tax, name='apply_tax'),
    path('clear-discount-tax/', views.clear_discount_tax, name='clear_discount_tax'),
    path('buy-order/<int:order_id>/', views.buy_order, name='buy_order'),
    path('payment-success/', views.payment_success, name='payment_success'),
    path('payment-cancel/', views.payment_cancel, name='payment_cancel'),
]