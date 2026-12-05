from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import permissions, serializers, status
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from .models import DispatchOffer
from .serializers import DispatchOfferSerializer
from .services.dispatch_service import DispatchService, DispatchConcurrencyError

class DispatchOfferListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        responses={200: DispatchOfferSerializer(many=True)},
        summary="List active dispatch offers for the logged in mechanic/provider"
    )
    def get(self, request):
        if hasattr(request.user, 'provider_profile'):
            offers = DispatchOffer.objects.filter(
                provider=request.user.provider_profile, status='offered', expires_at__gt=timezone.now()
            ).select_related('service_request')
            serializer = DispatchOfferSerializer(offers, many=True)
            return Response(serializer.data)
        return Response({"detail": "User is not a registered provider"}, status=status.HTTP_403_FORBIDDEN)

class DispatchOfferAcceptView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        request=None,
        responses={200: DispatchOfferSerializer},
        summary="Accept a dispatch offer (concurrency-safe single winner lock)"
    )
    def post(self, request, pk):
        if not hasattr(request.user, 'provider_profile'):
            return Response({"error": "Only providers can accept offers"}, status=status.HTTP_403_FORBIDDEN)
        
        try:
            offer = DispatchService.accept_offer(offer_id=pk, provider=request.user.provider_profile)
            serializer = DispatchOfferSerializer(offer)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except DispatchConcurrencyError as e:
            return Response({"error": str(e)}, status=status.HTTP_409_CONFLICT)


class StaffOfferSerializer(serializers.Serializer):
    service_request = serializers.UUIDField()
    provider = serializers.UUIDField()
    timeout_seconds = serializers.IntegerField(required=False, min_value=30, max_value=900, default=120)


class StaffCreateOfferView(APIView):
    """Dispatcher manually offers a job to a specific provider (admin dispatch console)."""
    permission_classes = [permissions.IsAdminUser]

    @extend_schema(request=StaffOfferSerializer, responses={201: DispatchOfferSerializer},
                   summary="Manually offer a request to a provider (staff only)")
    def post(self, request):
        from apps.providers.models import ProviderProfile
        from apps.service_requests.models import ServiceRequest
        from apps.notifications.tasks import send_transactional_sms_task

        data = StaffOfferSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            service_request = ServiceRequest.objects.get(pk=data.validated_data['service_request'])
            provider = ProviderProfile.objects.select_related('user').get(
                pk=data.validated_data['provider'], verification_status='verified')
        except (ServiceRequest.DoesNotExist, ProviderProfile.DoesNotExist):
            return Response({"error": "Request or verified provider not found"}, status=status.HTTP_404_NOT_FOUND)
        if service_request.status not in ('requested', 'matching') or service_request.assigned_provider_id:
            return Response({"error": f"Request is already '{service_request.status}'"}, status=status.HTTP_409_CONFLICT)

        offer = DispatchService.create_offer(service_request, provider, data.validated_data['timeout_seconds'])
        try:
            send_transactional_sms_task.delay(
                phone=provider.user.phone_number,
                message=f"ডিসপ্যাচার আপনাকে একটি জরুরি কাজ দিয়েছেন: {service_request.pickup_address}। অ্যাপে গ্রহণ করুন।",
                template_key="PROVIDER_JOB_OFFER",
                user_id=str(provider.user_id),
            )
        except Exception:
            pass
        return Response(DispatchOfferSerializer(offer).data, status=status.HTTP_201_CREATED)
