import logging

from django.contrib.gis.geos import Point
from drf_spectacular.utils import extend_schema
from rest_framework import generics, permissions, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import ServiceRequest
from .permissions import IsRequestParticipant, provider_of
from .serializers import ProviderLocationSerializer, ServiceRequestSerializer, TransitionSerializer
from .services.state_machine import InvalidTransition, RequestStateMachine

logger = logging.getLogger(__name__)

# Which status changes each role may make through the API (the state machine still has the final say)
CUSTOMER_TRANSITIONS = {
    'requested': {'cancelled'},
    'matching': {'cancelled'},
    'assigned': {'cancelled'},
    'en_route': {'cancelled'},
}
PROVIDER_TRANSITIONS = {
    'assigned': {'en_route', 'matching'},  # 'matching' = provider releases the job
    'en_route': {'arrived'},
    'arrived': {'inspection', 'in_progress'},
    'inspection': {'in_progress'},
    'in_progress': {'awaiting_payment', 'completed'},
}


def _base_queryset():
    return ServiceRequest.objects.select_related(
        'customer', 'assigned_provider__user', 'vehicle', 'service_item'
    ).prefetch_related('status_events')


class ServiceRequestListCreateView(generics.ListCreateAPIView):
    serializer_class = ServiceRequestSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        qs = _base_queryset()
        if user.is_staff:
            qs = qs.all()
        else:
            qs = qs.filter(customer=user)
        status_filter = self.request.query_params.get('status')
        if status_filter:
            qs = qs.filter(status__in=status_filter.split(','))
        return qs

    def perform_create(self, serializer):
        req = serializer.save(customer=self.request.user)
        try:
            from apps.dispatch.services.dispatch_service import DispatchService
            DispatchService.auto_dispatch(req)
        except Exception:
            logger.exception('Auto-dispatch failed for request %s', req.id)
        req.refresh_from_db()


class ServiceRequestDetailView(generics.RetrieveAPIView):
    serializer_class = ServiceRequestSerializer
    permission_classes = [permissions.IsAuthenticated, IsRequestParticipant]
    queryset = _base_queryset()


class MyActiveRequestView(APIView):
    """The customer's current open request (or 204 when there is none)."""

    @extend_schema(responses={200: ServiceRequestSerializer, 204: None})
    def get(self, request):
        active = _base_queryset().filter(
            customer=request.user, status__in=ServiceRequest.ACTIVE_STATUSES
        ).first()
        if not active:
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(ServiceRequestSerializer(active, context={'request': request}).data)


class ProviderJobsView(generics.ListAPIView):
    """Jobs assigned to the logged in provider. ?active=1 returns only open jobs."""

    serializer_class = ServiceRequestSerializer

    def get_queryset(self):
        provider = provider_of(self.request.user)
        if not provider:
            raise PermissionDenied('শুধু নিবন্ধিত মেকানিক এই তালিকা দেখতে পারেন।')
        qs = _base_queryset().filter(assigned_provider=provider)
        if self.request.query_params.get('active') in ('1', 'true'):
            qs = qs.filter(status__in=ServiceRequest.ACTIVE_STATUSES)
        return qs


class ServiceRequestTransitionView(APIView):
    """Move a request to its next status, e.g. provider marks 'en_route', customer cancels."""

    @extend_schema(request=TransitionSerializer, responses={200: ServiceRequestSerializer})
    def post(self, request, pk):
        serializer = TransitionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_status = serializer.validated_data['status']
        reason = serializer.validated_data.get('reason', '')

        try:
            service_request = _base_queryset().get(pk=pk)
        except ServiceRequest.DoesNotExist:
            return Response({'detail': 'রিকোয়েস্ট পাওয়া যায়নি।'}, status=status.HTTP_404_NOT_FOUND)

        user = request.user
        provider = provider_of(user)
        current = service_request.status
        if user.is_staff:
            allowed = True
        elif service_request.customer_id == user.id:
            allowed = new_status in CUSTOMER_TRANSITIONS.get(current, set())
        elif provider and service_request.assigned_provider_id == provider.id:
            allowed = new_status in PROVIDER_TRANSITIONS.get(current, set())
        else:
            return Response({'detail': 'রিকোয়েস্ট পাওয়া যায়নি।'}, status=status.HTTP_404_NOT_FOUND)

        if not allowed:
            return Response(
                {'detail': f"এই অবস্থায় ('{current}') আপনি '{new_status}' করতে পারবেন না।"},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            RequestStateMachine.transition_to(service_request, new_status, actor=user, reason=reason)
        except InvalidTransition as exc:
            return Response({'detail': exc.messages[0]}, status=status.HTTP_409_CONFLICT)

        if new_status == 'matching' and provider and not user.is_staff:
            # Provider released the job: free it and offer it to others again
            ServiceRequest.objects.filter(pk=pk).update(assigned_provider=None)
            try:
                from apps.dispatch.services.dispatch_service import DispatchService
                DispatchService.auto_dispatch(ServiceRequest.objects.get(pk=pk), exclude_provider=provider)
            except Exception:
                logger.exception('Re-dispatch failed for request %s', pk)

        service_request = _base_queryset().get(pk=pk)
        return Response(ServiceRequestSerializer(service_request, context={'request': request}).data)


class ProviderLocationView(APIView):
    """Provider app pings its GPS position so customers can track it and dispatch can match nearby jobs."""

    @extend_schema(request=ProviderLocationSerializer, responses={204: None})
    def post(self, request):
        provider = provider_of(request.user)
        if not provider:
            raise PermissionDenied('শুধু নিবন্ধিত মেকানিক অবস্থান পাঠাতে পারেন।')
        serializer = ProviderLocationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        provider.current_location = Point(
            serializer.validated_data['longitude'], serializer.validated_data['latitude'], srid=4326)
        provider.save(update_fields=['current_location'])
        return Response(status=status.HTTP_204_NO_CONTENT)
