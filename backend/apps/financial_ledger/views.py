from rest_framework import permissions, status
from rest_framework.views import APIView
from rest_framework.response import Response
from django.db import transaction
from drf_spectacular.utils import extend_schema
from .models import ProviderPayoutAccount
from .serializers import (
    ProviderPayoutAccountSerializer,
    RequestPayoutAccountChangeResponseSerializer,
    ConfirmPayoutAccountChangeRequestSerializer,
    ConfirmPayoutAccountChangeResponseSerializer,
)
from .services.payout_otp import PayoutOTPService


class ProviderPayoutAccountView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = ProviderPayoutAccountSerializer

    @extend_schema(
        responses={200: ProviderPayoutAccountSerializer},
        summary="Retrieve authenticated provider payout account"
    )
    def get(self, request):
        provider = getattr(request.user, 'provider_profile', None)
        if not provider:
            return Response({"detail": "User is not a verified provider."}, status=status.HTTP_403_FORBIDDEN)
        account, _ = ProviderPayoutAccount.objects.get_or_create(provider=provider)
        serializer = ProviderPayoutAccountSerializer(account)
        return Response(serializer.data)

    @extend_schema(
        request=ProviderPayoutAccountSerializer,
        responses={200: ProviderPayoutAccountSerializer},
        summary="Update authenticated provider payout account"
    )
    def put(self, request):
        provider = getattr(request.user, 'provider_profile', None)
        if not provider:
            return Response({"detail": "User is not a verified provider."}, status=status.HTTP_403_FORBIDDEN)
        account, _ = ProviderPayoutAccount.objects.get_or_create(provider=provider)
        serializer = ProviderPayoutAccountSerializer(account, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class RequestPayoutAccountChangeView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = ProviderPayoutAccountSerializer

    @extend_schema(
        request=ProviderPayoutAccountSerializer,
        responses={
            200: RequestPayoutAccountChangeResponseSerializer,
            429: dict
        },
        summary="Request 6-digit OTP to change payout account destination"
    )
    def post(self, request):
        provider = getattr(request.user, 'provider_profile', None)
        if not provider:
            return Response({"detail": "Only verified providers can modify payout settings."}, status=status.HTTP_403_FORBIDDEN)

        # 1. Validate payload format prior to generating OTP
        account, _ = ProviderPayoutAccount.objects.get_or_create(provider=provider)
        serializer = ProviderPayoutAccountSerializer(account, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)

        try:
            # 2. Stage in Redis and trigger SMS
            result = PayoutOTPService.initiate_payout_change(
                provider=provider,
                pending_payload=serializer.validated_data
            )
            return Response({
                "message": f"{result['masked_phone']} নম্বরে ৬-সংখ্যার ওটিপি পাঠানো হয়েছে।",
                "expires_in_seconds": result["expires_in_seconds"],
                "masked_phone": result["masked_phone"]
            }, status=status.HTTP_200_OK)
        except ValueError as err:
            return Response({"detail": str(err)}, status=status.HTTP_429_TOO_MANY_REQUESTS)


class ConfirmPayoutAccountChangeView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = ConfirmPayoutAccountChangeRequestSerializer

    @extend_schema(
        request=ConfirmPayoutAccountChangeRequestSerializer,
        responses={
            200: ConfirmPayoutAccountChangeResponseSerializer,
            400: dict
        },
        summary="Confirm and commit payout account modification with OTP"
    )
    def post(self, request):
        provider = getattr(request.user, 'provider_profile', None)
        if not provider:
            return Response({"detail": "Unauthorized."}, status=status.HTTP_403_FORBIDDEN)

        otp_code = request.data.get("otp")
        if not otp_code:
            return Response({"detail": "ওটিপি কোড প্রদান করা আবশ্যক।"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            # 1. Verify OTP against staged Redis state
            staged_payload = PayoutOTPService.verify_and_commit_change(
                provider=provider,
                submitted_otp=str(otp_code)
            )

            # 2. Persist to PostgreSQL atomically
            with transaction.atomic():
                account, _ = ProviderPayoutAccount.objects.select_for_update().get_or_create(provider=provider)
                serializer = ProviderPayoutAccountSerializer(account, data=staged_payload, partial=True)
                serializer.is_valid(raise_exception=True)
                serializer.save()

            return Response({
                "message": "উত্তোলন অ্যাকাউন্টের তথ্য সফলভাবে হালনাগাদ করা হয়েছে।",
                "data": serializer.data
            }, status=status.HTTP_200_OK)

        except ValueError as err:
            return Response({"detail": str(err)}, status=status.HTTP_400_BAD_REQUEST)


# ---------------------------------------------------------------------------
# Provider wallet / earnings (read only, used by the provider mobile app)
# ---------------------------------------------------------------------------
from decimal import Decimal as _Decimal

from django.db.models import Sum as _Sum
from rest_framework import serializers as _serializers

from apps.payments.models import FinancialLedgerEntry as _LedgerEntry
from apps.payments.models import PaymentIntent as _PaymentIntent, PaymentStatus as _PaymentStatus
from .models import PayoutItem as _PayoutItem, PayoutItemStatus as _PayoutItemStatus
from .services.settlement import PayoutSettlementService as _Settlement


def _provider_or_403(request):
    provider = getattr(request.user, 'provider_profile', None)
    if not provider:
        from rest_framework.exceptions import PermissionDenied
        raise PermissionDenied("User is not a registered provider.")
    return provider


def _net(qs):
    credits = qs.filter(balance_type='CREDIT').aggregate(s=_Sum('amount'))['s'] or _Decimal('0')
    debits = qs.filter(balance_type='DEBIT').aggregate(s=_Sum('amount'))['s'] or _Decimal('0')
    return credits - debits


class ProviderWalletView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={200: _serializers.DictField()}, summary="Provider wallet balance summary")
    def get(self, request):
        provider = _provider_or_403(request)
        payable = _LedgerEntry.objects.filter(
            payment__service_request__assigned_provider=provider, entry_type='PROVIDER_PAYABLE')
        unsettled = payable.filter(payout_settlements__isnull=True)
        in_flight = payable.filter(
            payout_settlements__status__in=[_PayoutItemStatus.QUEUED, _PayoutItemStatus.SUBMITTED]).distinct()
        lifetime = payable.filter(balance_type='CREDIT').aggregate(s=_Sum('amount'))['s'] or _Decimal('0')
        account, _ = ProviderPayoutAccount.objects.get_or_create(provider=provider)
        target = account.bkash_wallet_number if account.preferred_method == 'BKASH' else account.account_number
        return Response({
            'withdrawable_balance': float(_net(unsettled)),
            'pending_clearance': float(_net(in_flight)),
            'lifetime_earnings': float(lifetime),
            'currency': 'BDT',
            'minimum_withdrawal_limit': float(_Settlement.MINIMUM_PAYOUT_THRESHOLD),
            'payout_account': {
                'preferred_method': account.preferred_method,
                'target_identifier': target or '',
                'is_verified': account.is_verified,
                'hold_payouts': account.hold_payouts,
            },
        })


class ProviderJobEarningsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={200: _serializers.ListField(child=_serializers.DictField())},
                   summary="Per-job earnings for the provider")
    def get(self, request):
        provider = _provider_or_403(request)
        payments = (_PaymentIntent.objects
                    .filter(service_request__assigned_provider=provider, status=_PaymentStatus.SUCCESS)
                    .select_related('service_request__vehicle')
                    .prefetch_related('ledger_entries')
                    .order_by('-updated_at')[:100])
        rows = []
        for p in payments:
            entries = list(p.ledger_entries.all())
            fee = sum((e.amount for e in entries if e.entry_type == 'PLATFORM_REVENUE'), _Decimal('0'))
            net = sum((e.amount for e in entries if e.entry_type == 'PROVIDER_PAYABLE' and e.balance_type == 'CREDIT'),
                      _Decimal('0'))
            sr = p.service_request
            rows.append({
                'id': str(p.id),
                'service_request_id': str(sr.id),
                'vehicle_type': sr.vehicle.vehicle_type if sr.vehicle else '',
                'pickup_address': sr.pickup_address,
                'completed_at': p.updated_at.isoformat(),
                'gross_service_amount': float(p.amount),
                'platform_fee_deducted': float(fee),
                'provider_net_earning': float(net),
                'payment_method': p.provider,
            })
        return Response(rows)


class ProviderPayoutHistoryView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={200: _serializers.ListField(child=_serializers.DictField())},
                   summary="Payouts sent to the provider")
    def get(self, request):
        provider = _provider_or_403(request)
        items = _PayoutItem.objects.filter(provider=provider).select_related('batch').order_by('-created_at')[:100]
        return Response([{
            'id': str(i.id),
            'batch_reference': i.batch.batch_reference,
            'amount': float(i.amount),
            'payout_method': i.payout_method,
            'destination_target': i.destination_target,
            'status': i.status,
            'gateway_trx_id': i.gateway_trx_id,
            'processed_at': i.processed_at.isoformat() if i.processed_at else None,
            'created_at': i.created_at.isoformat(),
            'failure_reason': getattr(i, 'failure_reason', None),
        } for i in items])
