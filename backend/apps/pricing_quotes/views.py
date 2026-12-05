from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.service_requests.services.state_machine import InvalidTransition, RequestStateMachine
from .models import ServiceQuote
from .serializers import QuoteDecisionSerializer, ServiceQuoteSerializer


class ServiceQuoteViewSet(mixins.CreateModelMixin,
                          mixins.RetrieveModelMixin,
                          mixins.UpdateModelMixin,
                          mixins.ListModelMixin,
                          viewsets.GenericViewSet):
    """
    Quotes for on-site work.
    - The assigned provider creates a quote (draft), edits it and submits it.
    - Only the customer who owns the request can approve or reject a submitted quote.
    """
    serializer_class = ServiceQuoteSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        qs = ServiceQuote.objects.select_related('provider__user', 'service_request').order_by('-created_at')
        if user.is_staff:
            return qs
        provider = getattr(user, 'provider_profile', None)
        if provider:
            return qs.filter(provider=provider) | qs.filter(service_request__customer=user)
        return qs.filter(service_request__customer=user)

    def _provider(self):
        provider = getattr(self.request.user, 'provider_profile', None)
        if not provider:
            raise PermissionDenied('শুধু মেকানিক কোট তৈরি করতে পারেন।')
        return provider

    def perform_create(self, serializer):
        serializer.save(provider=self._provider(), status='draft')

    def perform_update(self, serializer):
        quote = serializer.instance
        if quote.provider_id != self._provider().id:
            raise PermissionDenied('এই কোটটি আপনার নয়।')
        if quote.status != 'draft':
            raise ValidationError({'detail': 'পাঠানো কোট আর পরিবর্তন করা যাবে না।'})
        serializer.save()

    @extend_schema(request=None, responses={200: ServiceQuoteSerializer})
    @action(detail=True, methods=['post'], url_path='submit')
    def submit(self, request, pk=None):
        quote = self.get_object()
        if quote.provider_id != self._provider().id:
            raise PermissionDenied('এই কোটটি আপনার নয়।')
        with transaction.atomic():
            quote = ServiceQuote.objects.select_for_update().get(pk=quote.pk)
            if quote.status != 'draft':
                return Response({'detail': 'এই কোটটি আগেই পাঠানো হয়েছে।'}, status=status.HTTP_400_BAD_REQUEST)
            try:
                if quote.service_request.status == 'arrived':
                    RequestStateMachine.transition_to(quote.service_request, 'inspection', actor=request.user)
                RequestStateMachine.transition_to(
                    quote.service_request, 'awaiting_quote_approval', actor=request.user,
                    reason=f'Quote {quote.id} submitted: BDT {quote.total_amount}')
            except InvalidTransition as exc:
                return Response({'detail': exc.messages[0]}, status=status.HTTP_409_CONFLICT)
            quote.status = 'submitted'
            quote.save(update_fields=['status', 'updated_at'])
        return Response(self.get_serializer(quote).data)

    def _decide(self, request, pk, new_quote_status, new_request_status):
        decision = QuoteDecisionSerializer(data=request.data)
        decision.is_valid(raise_exception=True)
        quote = self.get_object()
        if quote.service_request.customer_id != request.user.id:
            raise PermissionDenied('শুধু গ্রাহক কোট অনুমোদন বা বাতিল করতে পারেন।')
        with transaction.atomic():
            quote = ServiceQuote.objects.select_for_update().get(pk=quote.pk)
            if quote.status != 'submitted':
                return Response({'detail': f"এই কোটের অবস্থা '{quote.status}', এখন সিদ্ধান্ত দেওয়া যাবে না।"},
                                status=status.HTTP_400_BAD_REQUEST)
            reason = decision.validated_data.get('reason') or f'Customer {new_quote_status} quote {quote.id}'
            try:
                RequestStateMachine.transition_to(
                    quote.service_request, new_request_status, actor=request.user, reason=reason)
            except InvalidTransition as exc:
                return Response({'detail': exc.messages[0]}, status=status.HTTP_409_CONFLICT)
            quote.status = new_quote_status
            quote.save(update_fields=['status', 'updated_at'])
        return Response({
            'detail': 'কোট অনুমোদিত হয়েছে।' if new_quote_status == 'approved' else 'কোট বাতিল করা হয়েছে।',
            'quote_id': str(quote.id),
            'status': quote.status,
            'total_amount': str(quote.total_amount),
        })

    @extend_schema(request=QuoteDecisionSerializer, responses={200: None})
    @action(detail=True, methods=['post'], url_path='approve')
    def approve(self, request, pk=None):
        return self._decide(request, pk, 'approved', 'in_progress')

    @extend_schema(request=QuoteDecisionSerializer, responses={200: None})
    @action(detail=True, methods=['post'], url_path='reject')
    def reject(self, request, pk=None):
        # A rejected quote closes the job; the customer can request help again
        return self._decide(request, pk, 'rejected', 'cancelled')
