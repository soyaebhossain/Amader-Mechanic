from django.urls import path

from .views import (
    MyActiveRequestView,
    ProviderJobsView,
    ProviderLocationView,
    ServiceRequestDetailView,
    ServiceRequestListCreateView,
    ServiceRequestTransitionView,
)

urlpatterns = [
    path('', ServiceRequestListCreateView.as_view(), name='service-request-list-create'),
    path('me/active/', MyActiveRequestView.as_view(), name='service-request-my-active'),
    path('provider/jobs/', ProviderJobsView.as_view(), name='service-request-provider-jobs'),
    path('provider/location/', ProviderLocationView.as_view(), name='service-request-provider-location'),
    path('<uuid:pk>/', ServiceRequestDetailView.as_view(), name='service-request-detail'),
    path('<uuid:pk>/transition/', ServiceRequestTransitionView.as_view(), name='service-request-transition'),
]
