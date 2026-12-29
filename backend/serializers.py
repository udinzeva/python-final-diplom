from rest_framework import serializers
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.contrib.auth import authenticate
from .models import (User,
                     Shop,
                     Category,
                     Product,
                     ProductInfo,
                     ProductParameter,
                     Order,
                     OrderItem,
                     Contact)


class RegisterSerializer(serializers.ModelSerializer):
    """Сериализатор регистрации пользователя"""

    class Meta:
        model = User
        fields = (
            'first_name',
            'last_name',
            'email',
            'password',
            'company',
            'position'
        )

        extra_kwargs = {
            'first_name': {'required': True},
            'last_name': {'required': True},
            'password': {
                'write_only': True,
                'trim_whitespace': False
            }
        }

    def validate(self, attrs):
        """Проверка надежности пароля"""

        user = User(
            email=attrs['email'],
            first_name=attrs['first_name'],
            last_name=attrs['last_name']
        )

        try:
            validate_password(attrs['password'], user=user)
        except ValidationError as error:
            raise serializers.ValidationError(
                {'password': error.messages}
            )

        return attrs

    def create(self, validated_data):
        """Создание неактивного пользователя"""

        return User.objects.create_user(
            is_active=False,
            **validated_data
        )


class ConfirmEmailSerializer(serializers.Serializer):
    """Сериалиизатор подтверждения email"""

    email = serializers.EmailField()
    token = serializers.CharField(max_length=64)


class LoginSerializer(serializers.Serializer):
    """Сериализатор для входа пользователя"""

    email = serializers.EmailField()
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False
    )

    def validate(self, attrs):
        user = authenticate(
            email=attrs.get('email'),
            password=attrs.get('password')
        )

        if user is None:
            raise serializers.ValidationError(
                'Неверный email или пароль'
            )

        attrs['user'] = user
        return attrs


class ShopSerializer(serializers.ModelSerializer):
    """Сериализатор магазина"""

    class Meta:
        model = Shop
        fields = ('id', 'name')


class CategorySerializer(serializers.ModelSerializer):
    """Сериализатор категории товаров"""

    class Meta:
        model = Category
        fields = ('id', 'name')


class ProductSerializer(serializers.ModelSerializer):
    """Сериализатор товара"""

    category = CategorySerializer(read_only=True)

    class Meta:
        model = Product
        fields = ('id', 'name', 'description', 'category')


class ProductParameterSerializer(serializers.ModelSerializer):
    """Сериализатор характеристик товара"""

    parameter = serializers.CharField(
        source='parameter.name',
        read_only=True
    )

    class Meta:
        model = ProductParameter
        fields = ('parameter', 'value')


class ProductInfoSerializer(serializers.ModelSerializer):
    """Сериализатор предложения поставщика"""

    product = ProductSerializer(read_only=True)
    shop = ShopSerializer(read_only=True)

    product_parameters = ProductParameterSerializer(
        many=True,
        read_only=True
    )

    class Meta:
        model = ProductInfo
        fields = (
            'id',
            'product',
            'shop',
            'model',
            'quantity',
            'price',
            'price_rrc',
            'product_parameters'
        )


class ProductFilterSerializer(serializers.Serializer):
    """Проверка параметров фильтрации товаров"""

    shop_id = serializers.IntegerField(
        required=False,
        min_value=1
    )

    category_id = serializers.IntegerField(
        required=False,
        min_value=1
    )

    search = serializers.CharField(
        required=False,
        allow_blank=True
    )


class OrderItemSerializer(serializers.ModelSerializer):
    """Сериализатор товарной позиции заказа"""

    product_info = ProductInfoSerializer(read_only=True)
    total_sum = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = (
            'id',
            'product_info',
            'quantity',
            'total_sum'
        )

    def get_total_sum(self, obj):
        # Рассчитываем стоимость позиции заказа
        return obj.product_info.price * obj.quantity


class BasketSerializer(serializers.ModelSerializer):
    """Сериализатор корзины покупателя"""

    ordered_items = OrderItemSerializer(many=True, read_only=True)
    total_sum = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = (
            'id',
            'state',
            'ordered_items',
            'total_sum'
        )

    def get_total_sum(self, obj):
        # Рассчитываем общую стоимость корзины
        return sum(
            item.product_info.price * item.quantity
            for item in obj.ordered_items.all()
        )


class BasketAddItemSerializers(serializers.Serializer):
    """Проверка данных при добавлении товара в корзину"""

    product_info = serializers.PrimaryKeyRelatedField(
        queryset=ProductInfo.objects.filter(
            shop__state=True,
            quantity__gt=0
        )
    )
    quantity = serializers.IntegerField(min_value=1)


class BasketUpdateItemSerializers(serializers.Serializer):
    """Проверка данных при изменении количества товара"""

    id = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1)


class ContactSerializer(serializers.ModelSerializer):
    """Сериализатор контактных данных и адресов доставки"""

    class Meta:
        model = Contact
        fields = (
            'id',
            'last_name',
            'middle_name',
            'first_name',
            'email',
            'phone',
            'city',
            'street',
            'house',
            'structure',
            'building',
            'apartment'
        )

        read_only_fields = ('id',)

class OrderCreateSerializer(serializers.Serializer):
    """Проверка входных данных при оформлении заказа"""

    id = serializers.IntegerField(min_value=1)
    contact = serializers.IntegerField(min_value=1)


class OrderHistoryItemSerializer(serializers.ModelSerializer):
    """Товарная позиция оформленного заказа"""

    product_name = serializers.CharField(
        source='product_info.product.name',
        read_only=True
    )

    shop_name = serializers.CharField(
        source='product_info.shop.name',
        read_only=True
    )

    total_sum = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = (
            'id',
            'product_name',
            'shop_name',
            'quantity',
            'price',
            'total_sum',
        )

    def get_total_sum(self, obj):
        return f'{obj.price * obj.quantity:.2f}'


class OrderHistorySerializer(serializers.ModelSerializer):
    """Сериализатор оформленного заказа"""

    ordered_items = OrderHistoryItemSerializer(
        many=True,
        read_only=True
    )

    total_sum = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = (
            'id',
            'placed_at',
            'state',
            'ordered_items',
            'total_sum',
            'contact_snapshot',
        )

    def get_total_sum(self, obj):
        total = sum(
            item.price * item.quantity
            for item in obj.ordered_items.all()
        )

        return f'{total:.2f}'


class OrderStatusSerializer(serializers.Serializer):
    """Изменение статуса заказа"""

    id = serializers.IntegerField(min_value=1)

    state = serializers.ChoiceField(
        choices=[
            'confirmed',
            'assembled',
            'sent',
            'delivered'
        ]
    )
