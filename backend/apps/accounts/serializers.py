from rest_framework import serializers
from .models import User


class UserSerializer(serializers.ModelSerializer):
    is_provider = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'phone_number', 'full_name', 'email', 'preferred_language',
            'is_active', 'is_staff', 'is_provider', 'created_at',
        ]
        # Identity and privilege fields can never be changed through the profile API
        read_only_fields = ['id', 'phone_number', 'is_active', 'is_staff', 'is_provider', 'created_at']

    def get_is_provider(self, obj) -> bool:
        return hasattr(obj, 'provider_profile')


class PublicUserSerializer(serializers.ModelSerializer):
    """Minimal user info that is safe to show to the other party of a job."""

    class Meta:
        model = User
        fields = ['id', 'full_name', 'phone_number']
        read_only_fields = fields


class OTPRequestSerializer(serializers.Serializer):
    phone_number = serializers.CharField(max_length=20)
    language = serializers.ChoiceField(choices=['bn-BD', 'en'], default='bn-BD', required=False)


class OTPRequestResponseSerializer(serializers.Serializer):
    phone_number = serializers.CharField()
    masked_phone = serializers.CharField()
    expires_in_seconds = serializers.IntegerField()
    resend_after_seconds = serializers.IntegerField()
    debug_otp = serializers.CharField(required=False)


class OTPVerifySerializer(serializers.Serializer):
    phone_number = serializers.CharField(max_length=20)
    otp = serializers.RegexField(r'^\d{6}$', error_messages={'invalid': '৬ সংখ্যার কোড দিন।'})
    full_name = serializers.CharField(max_length=150, required=False, allow_blank=True)


class AuthTokensSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()
    is_new_user = serializers.BooleanField()
    user = UserSerializer()
