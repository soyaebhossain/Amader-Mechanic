from rest_framework import permissions


def provider_of(user):
    return getattr(user, 'provider_profile', None) if user and user.is_authenticated else None


class IsRequestParticipant(permissions.BasePermission):
    """Only the customer, the assigned provider, a provider holding an open offer, or staff may see a request."""

    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.is_staff or obj.customer_id == user.id:
            return True
        provider = provider_of(user)
        if not provider:
            return False
        if obj.assigned_provider_id == provider.id:
            return True
        return obj.offers.filter(provider=provider, status='offered').exists()
