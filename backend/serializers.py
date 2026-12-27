from rest_framework import serializers
from .models import User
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
