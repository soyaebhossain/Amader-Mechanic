from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field
from .models import ProviderProfile
from apps.accounts.serializers import PublicUserSerializer

class ProviderProfileSerializer(serializers.ModelSerializer):
    user = PublicUserSerializer(read_only=True)
    latitude = serializers.SerializerMethodField()
    longitude = serializers.SerializerMethodField()

    class Meta:
        model = ProviderProfile
        fields = [
            'id', 'user', 'provider_type', 'verification_status',
            'is_online', 'latitude', 'longitude', 'service_radius_km', 'rating'
        ]
        read_only_fields = ['id', 'rating', 'verification_status']

    def validate_is_online(self, value):
        if value and self.instance and self.instance.verification_status != 'verified':
            raise serializers.ValidationError('ভেরিফিকেশন সম্পন্ন হওয়ার আগে অনলাইন হওয়া যাবে না।')
        return value

    @extend_schema_field(serializers.FloatField(allow_null=True))
    def get_latitude(self, obj):
        if obj.current_location:
            return obj.current_location.y
        return None

    @extend_schema_field(serializers.FloatField(allow_null=True))
    def get_longitude(self, obj):
        if obj.current_location:
            return obj.current_location.x
        return None
