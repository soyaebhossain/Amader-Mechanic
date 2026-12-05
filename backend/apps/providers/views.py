from django.http import Http404
from drf_spectacular.utils import extend_schema
from rest_framework import generics, permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import ProviderProfile
from .serializers import ProviderProfileSerializer


class ProviderProfileMeView(generics.RetrieveUpdateAPIView):
    """
    GET   the logged in user's provider profile (404 if they have not registered as a provider)
    POST  register the logged in user as a provider (starts as 'pending' until staff verify)
    PATCH update own profile (online status, service radius, ...)
    """
    serializer_class = ProviderProfileSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        profile = ProviderProfile.objects.filter(user=self.request.user).select_related('user').first()
        if not profile:
            raise Http404('Provider profile not found')
        return profile

    @extend_schema(request=ProviderProfileSerializer, responses={201: ProviderProfileSerializer})
    def post(self, request):
        profile, created = ProviderProfile.objects.get_or_create(user=request.user)
        serializer = self.get_serializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class ProviderListView(generics.ListAPIView):
    """Staff only: all providers. Filter with ?verification_status=pending&is_online=1"""
    serializer_class = ProviderProfileSerializer
    permission_classes = [permissions.IsAdminUser]

    def get_queryset(self):
        qs = ProviderProfile.objects.select_related('user').order_by('verification_status', '-rating')
        vs = self.request.query_params.get('verification_status')
        if vs:
            qs = qs.filter(verification_status=vs)
        if self.request.query_params.get('is_online') in ('1', 'true'):
            qs = qs.filter(is_online=True)
        return qs


class ProviderVerificationSerializer(serializers.Serializer):
    verification_status = serializers.ChoiceField(choices=[c[0] for c in ProviderProfile.VERIFICATION_CHOICES])


class ProviderVerifyView(APIView):
    """Staff only: approve or suspend a provider (KYC)."""
    permission_classes = [permissions.IsAdminUser]

    @extend_schema(request=ProviderVerificationSerializer, responses={200: ProviderProfileSerializer})
    def post(self, request, pk):
        serializer = ProviderVerificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            profile = ProviderProfile.objects.select_related('user').get(pk=pk)
        except ProviderProfile.DoesNotExist:
            raise Http404
        profile.verification_status = serializer.validated_data['verification_status']
        update_fields = ['verification_status']
        if profile.verification_status != 'verified':
            profile.is_online = False
            update_fields.append('is_online')
        profile.save(update_fields=update_fields)
        return Response(ProviderProfileSerializer(profile).data)
