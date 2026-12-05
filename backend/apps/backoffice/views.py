"""Read-only endpoints that feed the admin/dispatch web dashboard (staff only)."""
from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, Sum
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import generics, permissions, serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.payments.models import FinancialLedgerEntry, PaymentIntent, PaymentStatus
from apps.providers.models import ProviderProfile
from apps.service_requests.models import ServiceRequest


class OverviewView(APIView):
    permission_classes = [permissions.IsAdminUser]

    @extend_schema(responses={200: serializers.DictField()})
    def get(self, request):
        now = timezone.localtime()
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

        active_qs = ServiceRequest.objects.filter(status__in=ServiceRequest.ACTIVE_STATUSES)
        today_payments = PaymentIntent.objects.filter(status=PaymentStatus.SUCCESS, updated_at__gte=today_start)
        gross_today = today_payments.aggregate(s=Sum('amount'))['s'] or Decimal('0')
        platform_today = (FinancialLedgerEntry.objects
                          .filter(entry_type='PLATFORM_REVENUE', created_at__gte=today_start)
                          .aggregate(s=Sum('amount'))['s'] or Decimal('0'))

        by_status = dict(active_qs.values_list('status').annotate(c=Count('id')))
        return Response({
            'active_requests': active_qs.count(),
            'new_requests_last_hour': ServiceRequest.objects.filter(created_at__gte=now - timedelta(hours=1)).count(),
            'unassigned_requests': active_qs.filter(assigned_provider__isnull=True).count(),
            'active_by_status': by_status,
            'gross_service_value_today': str(gross_today),
            'platform_revenue_today': str(platform_today),
            'completed_today': ServiceRequest.objects.filter(status='completed', updated_at__gte=today_start).count(),
            'pending_kyc': ProviderProfile.objects.filter(verification_status='pending').count(),
            'online_providers': ProviderProfile.objects.filter(verification_status='verified', is_online=True).count(),
            'generated_at': now.isoformat(),
        })


class LedgerEntrySerializer(serializers.ModelSerializer):
    service_request_id = serializers.UUIDField(source='payment.service_request_id', read_only=True)
    payment_provider = serializers.CharField(source='payment.provider', read_only=True)
    transaction_id = serializers.CharField(source='payment.transaction_id', read_only=True)

    class Meta:
        model = FinancialLedgerEntry
        fields = ['id', 'entry_type', 'balance_type', 'amount', 'currency', 'notes', 'created_at',
                  'service_request_id', 'payment_provider', 'transaction_id']


class LedgerView(generics.ListAPIView):
    permission_classes = [permissions.IsAdminUser]
    serializer_class = LedgerEntrySerializer

    def get_queryset(self):
        qs = FinancialLedgerEntry.objects.select_related('payment').order_by('-created_at')
        entry_type = self.request.query_params.get('entry_type')
        if entry_type:
            qs = qs.filter(entry_type=entry_type)
        return qs[:200]
