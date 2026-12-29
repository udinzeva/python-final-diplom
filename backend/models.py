from django.db import models
from django.contrib.auth.models import AbstractUser
from django.conf import settings
from .managers import UserManager
from django_rest_passwordreset.tokens import get_token_generator

# Типы пользователей сервиса
USER_TYPE_CHOICES = (
    ('shop', 'Поставщик'),
    ('buyer', 'Покупатель')
)

# Возможные статусы заказа
STATE_CHOICES = (
    ('basket', 'Корзина'),
    ('new', 'Новый'),
    ('confirmed', 'Подтвержден'),
    ('assembled', 'Собран'),
    ('sent', 'Отправлен'),
    ('delivered', 'Доставлен'),
    ('canceled', 'Отменен')
)

class User(AbstractUser):
    """Модель пользователя сервиса закупок"""

    # Для входа используем электронную почту
    username = None
    email = models.EmailField(unique=True)

    company = models.CharField(max_length=100, blank=True)
    position = models.CharField(max_length=100, blank=True)

    type = models.CharField(
        max_length=5,
        choices=USER_TYPE_CHOICES,
        default='buyer'
    )

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    def __str__(self):
        return self.email

    objects = UserManager()


class Shop(models.Model):
    """Магазин поставщика"""

    name = models.CharField(max_length=100)
    url = models.URLField(blank=True)
    state = models.BooleanField(default=True)

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='shop'
    )

    def __str__(self):
        return self.name


class Category(models.Model):
    """Категория товаров"""

    name = models.CharField(
        max_length=100,
        unique=True
    )

    shops = models.ManyToManyField(
        Shop,
        related_name='categories',
        blank=True
    )

    def __str__(self):
        return self.name


class Product(models.Model):
    """Товар в общем каталоге"""

    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name='products'
    )

    def __str__(self):
        return self.name


class ProductInfo(models.Model):
    """Предложение товара от конкретного поставщика"""

    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name='product_infos'
    )

    shop = models.ForeignKey(
        Shop,
        on_delete=models.PROTECT,
        related_name='product_infos'
    )

    external_id = models.PositiveIntegerField()
    model = models.CharField(max_length=255, blank=True)
    quantity = models.PositiveIntegerField()
    price = models.DecimalField(max_digits=12, decimal_places=2)
    price_rrc = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['shop', 'external_id'],
                name='unique_shop_external_id'
            )
        ]

    def __str__(self):
        return str(self.external_id)


class Parameter(models.Model):
    """Название характеристики товара"""

    name = models.CharField(
        max_length=100,
        unique=True
    )

    def __str__(self):
        return self.name


class ProductParameter(models.Model):
    """Значение характеристики предложения поставщика"""

    product_info = models.ForeignKey(
        ProductInfo,
        on_delete=models.CASCADE,
        related_name='product_parameters'
    )

    parameter = models.ForeignKey(
        Parameter,
        on_delete=models.CASCADE,
        related_name='product_parameters'
    )

    value = models.CharField(max_length=255)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['product_info', 'parameter'],
                name='unique_product_parameter'
            )
        ]

    def __str__(self):
        return f'{self.parameter}: {self.value}'


class Contact(models.Model):
    """Контактные данные и адрес доставки пользователя"""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='contacts'
    )

    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150)
    middle_name = models.CharField(max_length=150, blank=True)
    email = models.EmailField()
    city = models.CharField(max_length=100)
    street = models.CharField(max_length=100)
    house = models.CharField(max_length=15, blank=True)
    structure = models.CharField(max_length=15, blank=True)
    building = models.CharField(max_length=15, blank=True)
    apartment = models.CharField(max_length=15, blank=True)
    phone = models.CharField(max_length=20)

    def __str__(self):
        return f'{self.city}, {self.street}, {self.house}'


class Order(models.Model):
    """Заказ покупателя"""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='orders'
    )

    dt = models.DateTimeField(auto_now_add=True)

    state = models.CharField(
        max_length=15,
        choices=STATE_CHOICES,
        default='basket'
    )

    contact = models.ForeignKey(
        Contact,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
    )

    # Контактные данные на момент оформления заказа
    contact_snapshot = models.JSONField(default=dict, blank=True)

    # Дата и время оформления заказа
    placed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user'],
                condition=models.Q(state='basket'),
                name='unique_user_basket'
            )
        ]

    def __str__(self):
        return f'Заказ №{self.pk}'


class OrderItem(models.Model):
    """Товарная позиция заказа"""

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name='ordered_items'
    )

    product_info = models.ForeignKey(
        ProductInfo,
        on_delete=models.PROTECT,
        related_name='ordered_items'
    )

    quantity = models.PositiveIntegerField()

    # Цена единицы товара на момент оформления заказа
    price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['order', 'product_info'],
                name='unique_order_item'
            )
        ]

    def __str__(self):
        return f'{self.product_info}: {self.quantity} шт.'


class ConfirmEmailToken(models.Model):
    """Токен подтверждения электронной почты"""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='confirm_email_tokens'
    )

    created_at = models.DateTimeField(auto_now_add=True)

    key = models.CharField(max_length=64, unique=True)

    @staticmethod
    def generate_key():
        return get_token_generator().generate_token()

    def save(self, *args, **kwargs):
        # Генерируем токен, если он еще не создан
        if not self.key:
            self.key = self.generate_key()

        return super().save(*args, **kwargs)

