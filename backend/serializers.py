from rest_framework import serializers
from .models import User, Shop, Category, Product, ProductInfo, ProductParameter
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.contrib.auth import authenticate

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

    extra_kwargs = {
        'first_name': {'required': True},
        'last_name': {'required': True},
        'password': {
            'write_only': True,
            'trim_whitespace': False
        }
    }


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
        source='parameter_name',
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