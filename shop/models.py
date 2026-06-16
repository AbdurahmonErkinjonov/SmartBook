from django.db import models
from django.utils import timezone
import random
import uuid

class Banner(models.Model):
    title = models.CharField(max_length=200, blank=True)
    image = models.ImageField(upload_to='banners/')
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.title or f"Banner {self.id}"

class Category(models.Model):
    name_uz = models.CharField(max_length=100)
    name_ru = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, unique=True, blank=True)

    def save(self, *args, **kwargs):
        if not self.slug:
            # Simple slugification
            self.slug = self.name_uz.lower().replace(' ', '-').replace("'", '')
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name_uz

class Product(models.Model):
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='products')
    name_uz = models.CharField(max_length=255)
    name_ru = models.CharField(max_length=255)
    price = models.DecimalField(max_digits=12, decimal_places=2)
    image = models.ImageField(upload_to='products/')
    description_uz = models.TextField()
    description_ru = models.TextField()
    is_sale = models.BooleanField(default=False, verbose_name="Aksiya")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name_uz

class TelegramUser(models.Model):
    username = models.CharField(max_length=100, unique=True) # Normalized lowercased, stripped of @
    chat_id = models.CharField(max_length=50, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"@{self.username} ({self.chat_id})"

class UserVerification(models.Model):
    username = models.CharField(max_length=100, unique=True)
    code = models.CharField(max_length=6, blank=True, null=True)
    attempts = models.IntegerField(default=0)
    blocked_until = models.DateTimeField(null=True, blank=True)

    def is_blocked(self):
        if self.blocked_until and self.blocked_until > timezone.now():
            return True
        return False

    def generate_code(self):
        self.code = f"{random.randint(100000, 999999)}"
        self.attempts = 0
        self.save()
        return self.code

    def __str__(self):
        return f"OTP for {self.username} - Attempts: {self.attempts}"

class Order(models.Model):
    STATUS_PENDING = 'pending'
    STATUS_CONFIRMED = 'confirmed'
    STATUS_REJECTED = 'rejected'

    STATUS_CHOICES = [
        (STATUS_PENDING, 'Kutilmoqda'),
        (STATUS_CONFIRMED, 'Tasdiqlandi'),
        (STATUS_REJECTED, 'Rad etildi'),
    ]

    order_number = models.CharField(max_length=20, unique=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    full_name = models.CharField(max_length=255)
    telegram_username = models.CharField(max_length=100) # Without @, normalized
    phone1 = models.CharField(max_length=20)
    phone2 = models.CharField(max_length=20, blank=True, null=True)
    location_lat = models.FloatField(null=True, blank=True)
    location_lon = models.FloatField(null=True, blank=True)
    address_text = models.TextField()
    payment_method = models.CharField(max_length=20, choices=[('cash', 'Naqd'), ('card', 'Karta')])
    total_price = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.order_number:
            self.order_number = uuid.uuid4().hex[:12].upper()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Order #{self.order_number} - {self.full_name}"

class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True)
    quantity = models.PositiveIntegerField(default=1)
    price = models.DecimalField(max_digits=12, decimal_places=2)

    def __str__(self):
        return f"{self.quantity} x {self.product.name_uz if self.product else 'Deleted Product'}"


class TelegramUserState(models.Model):
    chat_id = models.CharField(max_length=50, unique=True)
    state = models.CharField(max_length=100, default='start')
    
    # Checkout temporary storage
    checkout_product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True, related_name='checkouts')
    checkout_quantity = models.PositiveIntegerField(null=True, blank=True)
    checkout_name = models.CharField(max_length=255, blank=True, null=True)
    checkout_phone = models.CharField(max_length=50, blank=True, null=True)
    checkout_payment = models.CharField(max_length=20, blank=True, null=True) # 'cash' or 'card'

    # Admin panel states & login attempts
    failed_login_attempts = models.IntegerField(default=0)
    blocked_until = models.DateTimeField(null=True, blank=True)
    admin_logged_in = models.BooleanField(default=False)

    # Product/Category addition temporary storage
    add_cat_name_uz = models.CharField(max_length=100, null=True, blank=True)
    add_cat_name_ru = models.CharField(max_length=100, null=True, blank=True)
    
    add_prod_category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, blank=True, related_name='temp_added_products')
    add_prod_name_uz = models.CharField(max_length=255, null=True, blank=True)
    add_prod_name_ru = models.CharField(max_length=255, null=True, blank=True)
    add_prod_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    add_prod_desc_uz = models.TextField(null=True, blank=True)
    add_prod_desc_ru = models.TextField(null=True, blank=True)

    def is_blocked(self):
        if self.blocked_until and self.blocked_until > timezone.now():
            return True
        return False

    def __str__(self):
        return f"State for {self.chat_id} - {self.state}"


class TelegramCartItem(models.Model):
    chat_id = models.CharField(max_length=50)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='cart_items')
    quantity = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('chat_id', 'product')

    def __str__(self):
        return f"Cart {self.chat_id}: {self.quantity} x {self.product.name_uz}"


class AdminAccessRequest(models.Model):
    STATUS_PENDING = 'pending'
    STATUS_APPROVED = 'approved'
    STATUS_REJECTED = 'rejected'

    STATUS_CHOICES = [
        (STATUS_PENDING, 'Kutilmoqda'),
        (STATUS_APPROVED, 'Ruxsat berildi'),
        (STATUS_REJECTED, 'Rad etildi'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session_key = models.CharField(max_length=255, blank=True, null=True)
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Request {self.id} - {self.status}"

