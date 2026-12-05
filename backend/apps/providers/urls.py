from django.urls import path
from .views import ProviderListView, ProviderProfileMeView, ProviderVerifyView

urlpatterns = [
    path('me/', ProviderProfileMeView.as_view(), name='provider-me'),
    path('', ProviderListView.as_view(), name='provider-list'),
    path('active/', ProviderListView.as_view(), name='provider-active-list'),
    path('<uuid:pk>/verify/', ProviderVerifyView.as_view(), name='provider-verify'),
]
