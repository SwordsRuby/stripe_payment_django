import stripe
from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse
from django.conf import settings
from django.contrib import messages
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt, csrf_protect
from django.db import transaction
from .models import Item, Order, OrderItem, Tax, Discount

# Create your views here.
stripe.api_key = settings.STRIPE_SECRET_KEY

def home(request):
    items = Item.objects.all()
    orders = Order.objects.filter(status='pending')
    return render(request, 'payment/home.html', {
        'items': items,
        'orders': orders,
    })

def create_price_for_item(item):
    if item.stripe_price_id:
        try:
            price = stripe.Price.retrieve(item.stripe_price_id)
            if price.active:
                return price.id
        except stripe.StripeError:
            pass
    
    product = stripe.Product.create(
        name=item.name,
        description=item.description,
    )
    
    price = stripe.Price.create(
        product=product.id,
        unit_amount=int(item.price * 100),
        currency=item.currency,
    )
    
    item.stripe_price_id = price.id
    item.save(update_fields=['stripe_price_id'])
    return price.id

def item_detail(request, item_id):
    item = get_object_or_404(Item, id=item_id)
    return render(request, 'payment/item_detail.html', {
        'item': item,
        'publishable_key': settings.STRIPE_PUBLISHABLE_KEY,
    })

def buy_item(request, item_id):
    item = get_object_or_404(Item, id=item_id)
    quantity = int(request.GET.get('quantity', 1))
    
    if item.stock < quantity:
        return JsonResponse({'error': 'Not enough stock'}, status=400)
    
    try:
        with transaction.atomic():
            order = Order.objects.create()
            
            order_item = OrderItem.objects.create(
                order=order,
                item=item,
                quantity=quantity,
                price=item.price
            )
            order.calculate_total()
            
            price_id = create_price_for_item(item)
            
            session_data = {
                'payment_method_types': ['card'],
                'line_items': [{
                    'price': price_id,
                    'quantity': quantity,
                }],
                'mode': 'payment',
                'success_url': request.build_absolute_uri('/payment-success/') + f'?order_id={order.id}&session_id={{CHECKOUT_SESSION_ID}}&is_fast_purchase=true',
                'cancel_url': request.build_absolute_uri('/payment-cancel/') + f'?order_id={order.id}',
                'metadata': {
                    'order_id': str(order.id),
                }
            }
            
            session = stripe.checkout.Session.create(**session_data)
            
            order.stripe_session_id = session.id
            order.save(update_fields=['stripe_session_id'])
            
            return JsonResponse({'session_id': session.id})
            
    except stripe.StripeError as e:
        return JsonResponse({'error': str(e)}, status=400)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=400)

@csrf_exempt
@require_POST
def add_to_order(request, item_id):
    item = get_object_or_404(Item, id=item_id)
    quantity = int(request.POST.get('quantity', 1))
    
    if item.stock < quantity:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'success': False,
                'error': f'Not enough stock. Available: {item.stock}, Requested: {quantity}'
            }, status=400)
        messages.error(request, f'Not enough stock for {item.name}')
        return redirect('item_detail', item_id=item_id)
    
    order_id = request.session.get('current_order_id')
    if order_id:
        try:
            order = Order.objects.get(id=order_id, status='pending')
        except Order.DoesNotExist:
            order = None
    else:
        order = None
    
    if not order:
        order = Order.objects.create()
        request.session['current_order_id'] = order.id
    else:
        existing_items = order.orderitem_set.all()
        if existing_items.exists():
            first_item = existing_items.first().item
            if first_item.currency != item.currency:
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({
                        'success': False,
                        'error': f'Cannot add {item.currency.upper()} item to order with {first_item.currency.upper()} items. Please create a new order.'
                    }, status=400)
                messages.error(request, f'Cannot add {item.currency.upper()} item to order with {first_item.currency.upper()} items.')
                return redirect('cart')
    
    order_item, created = OrderItem.objects.get_or_create(
        order=order,
        item=item,
        defaults={'price': item.price}
    )
    if not created:
        new_quantity = order_item.quantity + quantity
        if new_quantity > item.stock:
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({
                    'success': False,
                    'error': f'Not enough stock. Available: {item.stock}, Requested: {new_quantity}'
                }, status=400)
            messages.error(request, f'Not enough stock for {item.name}')
            return redirect('cart')
        order_item.quantity = new_quantity
        order_item.save()
    else:
        order_item.quantity = quantity
        order_item.save()
    
    order.calculate_total()
    
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({
            'success': True,
            'order_id': order.id,
            'item_count': order.orderitem_set.count(),
            'total': str(order.total_price),
            'currency': order.get_currency(),
        })
    
    messages.success(request, f'Added {item.name} to order')
    return redirect('cart')

def cart_detail(request):
    order_id = request.session.get('current_order_id')
    if order_id:
        try:
            order = Order.objects.get(id=order_id, status='pending')
            order.calculate_total()
        except Order.DoesNotExist:
            order = None
    else:
        order = None
    
    taxes = Tax.objects.all()
    discounts = Discount.objects.all()
    
    currencies = set()
    if order:
        for order_item in order.orderitem_set.all():
            currencies.add(order_item.item.currency)
    
    return render(request, 'payment/cart.html', {
        'order': order,
        'publishable_key': settings.STRIPE_PUBLISHABLE_KEY,
        'currencies': currencies,
        'taxes': taxes,
        'discounts': discounts,
    })

@csrf_exempt
@require_POST
def remove_from_order(request, item_id):
    order_id = request.session.get('current_order_id')
    if order_id:
        try:
            order = Order.objects.get(id=order_id, status='pending')
            OrderItem.objects.filter(order=order, item_id=item_id).delete()
            order.calculate_total()
            
            if order.orderitem_set.count() == 0:
                order.delete()
                del request.session['current_order_id']
            
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'success': True})
        except Order.DoesNotExist:
            pass
    
    return redirect('cart')

@csrf_exempt
@require_POST
def update_cart_item(request, item_id):
    order_id = request.session.get('current_order_id')
    if order_id:
        try:
            order = Order.objects.get(id=order_id, status='pending')
            quantity = int(request.POST.get('quantity', 1))
            if quantity < 1:
                quantity = 1
            
            order_item = OrderItem.objects.get(order=order, item_id=item_id)
            
            if quantity > order_item.item.stock:
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({
                        'success': False,
                        'error': f'Not enough stock. Available: {order_item.item.stock}'
                    }, status=400)
                messages.error(request, f'Not enough stock for {order_item.item.name}')
                return redirect('cart')
            
            order_item.quantity = quantity
            order_item.save()
            order.calculate_total()
            
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({
                    'success': True,
                    'total': str(order.total_price),
                    'item_total': str(order_item.total_price),
                })
        except (Order.DoesNotExist, OrderItem.DoesNotExist):
            pass
    
    return redirect('cart')

@csrf_exempt
@require_POST
def apply_discount(request):
    order_id = request.session.get('current_order_id')
    if not order_id:
        return JsonResponse({'success': False, 'error': 'No active order'}, status=400)
    
    try:
        order = Order.objects.get(id=order_id, status='pending')
        discount_id = request.POST.get('discount_id')
        
        if discount_id and discount_id != '':
            try:
                discount = Discount.objects.get(id=discount_id)
                order.discount = discount
            except Discount.DoesNotExist:
                order.discount = None
        else:
            order.discount = None
        
        order.save()
        order.calculate_total()
        
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'success': True,
                'total': str(order.total_price),
                'discount_applied': order.discount.name if order.discount else None,
            })
    except Order.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Order not found'}, status=404)
    
    return redirect('cart')

@csrf_exempt
@require_POST
def apply_tax(request):
    order_id = request.session.get('current_order_id')
    if not order_id:
        return JsonResponse({'success': False, 'error': 'No active order'}, status=400)
    
    try:
        order = Order.objects.get(id=order_id, status='pending')
        tax_id = request.POST.get('tax_id')
        
        if tax_id and tax_id != '':
            try:
                tax = Tax.objects.get(id=tax_id)
                order.tax = tax
            except Tax.DoesNotExist:
                order.tax = None
        else:
            order.tax = None
        
        order.save()
        order.calculate_total()
        
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'success': True,
                'total': str(order.total_price),
                'tax_applied': order.tax.name if order.tax else None,
            })
    except Order.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Order not found'}, status=404)
    
    return redirect('cart')

@csrf_exempt
@require_POST
def clear_discount_tax(request):
    order_id = request.session.get('current_order_id')
    if not order_id:
        return JsonResponse({'success': False, 'error': 'No active order'}, status=400)
    
    try:
        order = Order.objects.get(id=order_id, status='pending')
        order.discount = None
        order.tax = None
        order.save()
        order.calculate_total()
        
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'success': True,
                'total': str(order.total_price),
            })
    except Order.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Order not found'}, status=404)
    
    return redirect('cart')

@csrf_protect
def buy_order(request, order_id):
    order = get_object_or_404(Order, id=order_id)
    
    if order.status != 'pending':
        messages.error(request, 'This order has already been processed')
        return redirect('cart')
    
    currencies = set()
    for order_item in order.orderitem_set.all():
        currencies.add(order_item.item.currency)
    
    if len(currencies) > 1:
        messages.error(request, 'Order contains items in different currencies. Please create separate orders for each currency.')
        return redirect('cart')
    
    try:
        line_items = []
        for order_item in order.orderitem_set.all():
            price_id = create_price_for_item(order_item.item)
            line_items.append({
                'price': price_id,
                'quantity': order_item.quantity,
            })
        
        discount_data = {}
        if order.discount:
            coupon = stripe.Coupon.create(
                percent_off=float(order.discount.percentage),
                duration='once',
            )
            discount_data['discounts'] = [{'coupon': coupon.id}]
        
        if order.tax:
            tax_rate = stripe.TaxRate.create(
                display_name=order.tax.name,
                percentage=float(order.tax.percentage),
                inclusive=False,
            )
            for line_item in line_items:
                line_item['tax_rates'] = [tax_rate.id]
        
        session_data = {
            'payment_method_types': ['card'],
            'line_items': line_items,
            'mode': 'payment',
            'success_url': request.build_absolute_uri('/payment-success/') + f'?order_id={order.id}&session_id={{CHECKOUT_SESSION_ID}}&is_fast_purchase=false',
            'cancel_url': request.build_absolute_uri('/payment-cancel/') + f'?order_id={order.id}',
            'metadata': {
                'order_id': str(order.id),
            }
        }
        session_data.update(discount_data)
        
        session = stripe.checkout.Session.create(**session_data)
        
        order.stripe_session_id = session.id
        order.save(update_fields=['stripe_session_id'])
        
        return JsonResponse({'session_id': session.id})
            
    except stripe.StripeError as e:
        messages.error(request, f'Payment error: {str(e)}')
        return redirect('cart')
    except Exception as e:
        messages.error(request, f'Error processing order: {str(e)}')
        return redirect('cart')

def payment_success(request):
    order_id = request.GET.get('order_id')
    session_id = request.GET.get('session_id')
    is_fast_purchase = request.GET.get('is_fast_purchase', 'false') == 'true'
    
    if not order_id:
        messages.error(request, 'Invalid payment response')
        return render(request, 'payment/payment_success.html', {'error': 'Invalid response'})
    
    try:
        order = Order.objects.get(id=order_id)
        
        if order.status == 'paid':
            messages.info(request, f'Order #{order.id} was already paid.')
            return render(request, 'payment/payment_success.html', {'order': order})
        
        if session_id:
            try:
                session = stripe.checkout.Session.retrieve(session_id)
                if session.payment_status != 'paid':
                    order.status = Order.Status.FAILED
                    order.save(update_fields=['status'])
                    messages.error(request, 'Payment not confirmed. Please try again.')
                    return render(request, 'payment/payment_failed.html', {'order': order})
            except stripe.StripeError:
                pass
        
        with transaction.atomic():
            try:
                order.reserve_stock()
                order.mark_as_paid()
                
                if not is_fast_purchase and 'current_order_id' in request.session:
                    if request.session.get('current_order_id') == order.id:
                        del request.session['current_order_id']
                
                messages.success(request, f'Order #{order.id} paid successfully!')
                return render(request, 'payment/payment_success.html', {'order': order})
                
            except ValueError as e:
                order.mark_as_failed()
                messages.error(request, f'Stock error: {str(e)}. Please contact support.')
                return render(request, 'payment/payment_failed.html', {'order': order, 'error': str(e)})
                
    except Order.DoesNotExist:
        messages.error(request, 'Order not found')
        return render(request, 'payment/payment_success.html', {'error': 'Order not found'})

def payment_cancel(request):
    order_id = request.GET.get('order_id')
    
    if order_id:
        try:
            order = Order.objects.get(id=order_id)
            if order.status == 'pending':
                order.status = Order.Status.CANCELLED
                order.save(update_fields=['status'])
                messages.warning(request, f'Payment for order #{order.id} was cancelled.')
        except Order.DoesNotExist:
            pass
    
    return render(request, 'payment/payment_cancel.html')