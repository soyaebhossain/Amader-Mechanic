from django.contrib.gis.geos import Point
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.serializers import PublicUserSerializer
from apps.providers.serializers import ProviderProfileSerializer
from apps.service_catalog.models import ServiceItem
from apps.vehicles.models import Vehicle
from .models import ServiceRequest, ServiceRequestEvent


class ServiceRequestEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = ServiceRequestEvent
        fields = ['id', 'from_status', 'to_status', 'reason', 'timestamp']


class ServiceRequestSerializer(serializers.ModelSerializer):
    customer = PublicUserSerializer(read_only=True)
    assigned_provider = ProviderProfileSerializer(read_only=True)
    status_events = ServiceRequestEventSerializer(many=True, read_only=True)

    # Location is written as plain latitude/longitude and stored as a PostGIS point
    latitude = serializers.FloatField(write_only=True, min_value=-90, max_value=90, required=False)
    longitude = serializers.FloatField(write_only=True, min_value=-180, max_value=180, required=False)
    pickup_latitude = serializers.FloatField(write_only=True, min_value=-90, max_value=90, required=False)
    pickup_longitude = serializers.FloatField(write_only=True, min_value=-180, max_value=180, required=False)
    location = serializers.SerializerMethodField()

    vehicle_id = serializers.PrimaryKeyRelatedField(
        source='vehicle', queryset=Vehicle.objects.all(), required=False, allow_null=True)
    service_category_id = serializers.PrimaryKeyRelatedField(
        source='service_item', queryset=ServiceItem.objects.filter(is_active=True), required=False, allow_null=True)
    service_name = serializers.CharField(source='service_item.name', read_only=True, default=None)
    vehicle_plate = serializers.CharField(source='vehicle.license_plate', read_only=True, default=None)

    class Meta:
        model = ServiceRequest
        fields = [
            'id', 'customer', 'assigned_provider', 'status', 'urgency',
            'vehicle_id', 'vehicle_plate', 'service_category_id', 'service_name',
            'pickup_address', 'pickup_landmark', 'problem_description',
            'latitude', 'longitude', 'pickup_latitude', 'pickup_longitude', 'location',
            'status_events', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'status', 'created_at', 'updated_at']

    @extend_schema_field({'type': 'object', 'nullable': True, 'properties': {
        'latitude': {'type': 'number'}, 'longitude': {'type': 'number'}}})
    def get_location(self, obj):
        if obj.pickup_location:
            return {'latitude': obj.pickup_location.y, 'longitude': obj.pickup_location.x}
        return None

    def validate_vehicle_id(self, vehicle):
        request = self.context.get('request')
        if vehicle and request and vehicle.owner_id != request.user.id:
            raise serializers.ValidationError('এই গাড়িটি আপনার অ্যাকাউন্টে নেই।')
        return vehicle

    def validate(self, attrs):
        lat = attrs.pop('pickup_latitude', None)
        lng = attrs.pop('pickup_longitude', None)
        lat = attrs.pop('latitude', lat)
        lng = attrs.pop('longitude', lng)
        if self.instance is None:
            if lat is None or lng is None:
                raise serializers.ValidationError({'location': 'গাড়ির অবস্থান (latitude ও longitude) দিতে হবে।'})
        if lat is not None and lng is not None:
            attrs['pickup_location'] = Point(lng, lat, srid=4326)
        return attrs


class TransitionSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=[c[0] for c in ServiceRequest.STATUS_CHOICES])
    reason = serializers.CharField(required=False, allow_blank=True, max_length=500)


class ProviderLocationSerializer(serializers.Serializer):
    latitude = serializers.FloatField(min_value=-90, max_value=90)
    longitude = serializers.FloatField(min_value=-180, max_value=180)
