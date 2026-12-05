from rest_framework import serializers

from apps.service_requests.models import ServiceRequest
from .models import ServiceQuote


class ServiceQuoteSerializer(serializers.ModelSerializer):
    provider_name = serializers.CharField(source='provider.user.full_name', read_only=True)
    provider_phone = serializers.CharField(source='provider.user.phone_number', read_only=True)
    service_request = serializers.PrimaryKeyRelatedField(queryset=ServiceRequest.objects.all())
    estimated_labor_cost = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0)
    estimated_parts_cost = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0)

    class Meta:
        model = ServiceQuote
        fields = [
            'id',
            'service_request',
            'provider',
            'provider_name',
            'provider_phone',
            'estimated_labor_cost',
            'estimated_parts_cost',
            'total_amount',
            'breakdown_notes',
            'status',
            'created_at',
            'updated_at',
        ]
        # provider and status are set by the server, never by the client
        read_only_fields = ['id', 'provider', 'total_amount', 'status', 'created_at', 'updated_at']

    def validate_service_request(self, service_request):
        request = self.context.get('request')
        provider = getattr(request.user, 'provider_profile', None) if request else None
        if not provider or service_request.assigned_provider_id != provider.id:
            raise serializers.ValidationError('শুধু এই কাজের নিযুক্ত মেকানিক কোট দিতে পারেন।')
        if self.instance and self.instance.service_request_id != service_request.id:
            raise serializers.ValidationError('কোটের রিকোয়েস্ট পরিবর্তন করা যাবে না।')
        return service_request


class QuoteDecisionSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, max_length=500)
