from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .models import User
from .serializers import (
    AuthTokensSerializer,
    OTPRequestResponseSerializer,
    OTPRequestSerializer,
    OTPVerifySerializer,
    UserSerializer,
)
from .services.login_otp import LoginOTPError, LoginOTPService


class UserProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user


class OTPRequestView(APIView):
    """Step 1 of login/sign-up: send a 6 digit code by SMS."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'otp_request'

    @extend_schema(request=OTPRequestSerializer, responses={200: OTPRequestResponseSerializer},
                   summary='Send a login OTP to a Bangladeshi mobile number')
    def post(self, request):
        serializer = OTPRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            result = LoginOTPService.request_code(
                serializer.validated_data['phone_number'],
                lang=serializer.validated_data.get('language', 'bn-BD'),
            )
        except LoginOTPError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(result)


class OTPVerifyView(APIView):
    """Step 2: verify the code, create the account on first login and return JWT tokens."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'otp_verify'

    @extend_schema(request=OTPVerifySerializer, responses={200: AuthTokensSerializer},
                   summary='Verify login OTP and receive access/refresh tokens')
    def post(self, request):
        serializer = OTPVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            phone = LoginOTPService.verify_code(data['phone_number'], data['otp'])
        except LoginOTPError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            user, created = User.objects.get_or_create(phone_number=phone)
            if created:
                user.set_unusable_password()
            if data.get('full_name') and not user.full_name:
                user.full_name = data['full_name'].strip()
            user.save()

        if not user.is_active:
            return Response({'detail': 'এই অ্যাকাউন্টটি বন্ধ করা হয়েছে।'}, status=status.HTTP_403_FORBIDDEN)

        refresh = RefreshToken.for_user(user)
        return Response({
            'access': str(refresh.access_token),
            'refresh': str(refresh),
            'is_new_user': created,
            'user': UserSerializer(user).data,
        })
