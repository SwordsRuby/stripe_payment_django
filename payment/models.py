from django.db import models
from django.core.validators import MinValueValidator

# Create your models here.
class Item(models.Model):
    class Currency(models.TextChoices):
        USD = 'usd', 'USD'
        EUR = 'eur', 'EUR'
    
    name = models.CharField(max_length=255)
    description = models.TextField()
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0.01)])
    currency = models.CharField(max_length=3, choices=Currency.choices, default=Currency.USD)
    stripe_price_id = models.CharField(max_length=255, blank=True, null=True)
    stock = models.PositiveIntegerField(default=10)
    
    def reduce_stock(self, quantity):
        if self.stock < quantity:
            raise ValueError(f"Not enough stock. Available: {self.stock}, Requested: {quantity}")
        self.stock -= quantity
        self.save(update_fields=['stock'])
        return True
    
    def restore_stock(self, quantity):
        self.stock += quantity
        self.save(update_fields=['stock'])
        return True
    
    def __str__(self):
        return f"{self.name} ({self.currency})"

class Tax(models.Model):
    name = models.CharField(max_length=255)
    percentage = models.DecimalField(max_digits=5, decimal_places=2, validators=[MinValueValidator(0)])
    stripe_tax_id = models.CharField(max_length=255, blank=True, null=True)
    
    def __str__(self):
        return f"{self.name} ({self.percentage}%)"

class Discount(models.Model):
    name = models.CharField(max_length=255)
    percentage = models.DecimalField(max_digits=5, decimal_places=2, validators=[MinValueValidator(0)])
    stripe_coupon_id = models.CharField(max_length=255, blank=True, null=True)
    
    def __str__(self):
        return f"{self.name} ({self.percentage}%)"

class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        PAID = 'paid', 'Paid'
        CANCELLED = 'cancelled', 'Cancelled'
        FAILED = 'failed', 'Failed'
    
    items = models.ManyToManyField(Item, through='OrderItem', related_name='orders')
    tax = models.ForeignKey(Tax, on_delete=models.SET_NULL, null=True, blank=True, related_name='orders')
    discount = models.ForeignKey(Discount, on_delete=models.SET_NULL, null=True, blank=True, related_name='orders')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    stripe_session_id = models.CharField(max_length=255, blank=True, null=True)
    stripe_payment_intent_id = models.CharField(max_length=255, blank=True, null=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    total_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    
    def calculate_total(self):
        total = sum(item.total_price for item in self.orderitem_set.all())
        if self.discount:
            total -= total * (self.discount.percentage / 100)
        if self.tax:
            total += total * (self.tax.percentage / 100)
        self.total_price = total
        self.save(update_fields=['total_price'])
        return total
    
    def get_currency(self):
        first_item = self.orderitem_set.first()
        if first_item:
            return first_item.item.currency
        return Item.Currency.USD
    
    def reserve_stock(self):
        for order_item in self.orderitem_set.all():
            try:
                order_item.item.reduce_stock(order_item.quantity)
            except ValueError as e:
                self.restore_stock()
                raise e
        return True
    
    def restore_stock(self):
        for order_item in self.orderitem_set.all():
            order_item.item.restore_stock(order_item.quantity)
        return True
    
    def mark_as_paid(self):
        self.status = self.Status.PAID
        self.save(update_fields=['status'])
        return True
    
    def mark_as_failed(self):
        self.status = self.Status.FAILED
        self.save(update_fields=['status'])
        self.restore_stock()
        return True
    
    def cancel_order(self):
        self.status = self.Status.CANCELLED
        self.save(update_fields=['status'])
        self.restore_stock()
        return True
    
    def __str__(self):
        return f"Order #{self.id} - {self.orderitem_set.count()} items"

class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE)
    item = models.ForeignKey(Item, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    price = models.DecimalField(max_digits=10, decimal_places=2)
    
    @property
    def total_price(self):
        return self.price * self.quantity
    
    def __str__(self):
        return f"{self.item.name} x {self.quantity}"