from rest_framework import serializers
from .models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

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