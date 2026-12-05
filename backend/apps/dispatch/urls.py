from django.urls import path
from .views import DispatchOfferAcceptView, DispatchOfferListView, StaffCreateOfferView

urlpatterns = [
    path('offers/', DispatchOfferListView.as_view(), name='dispatch-offers-list'),
    path('offers/manual/', StaffCreateOfferView.as_view(), name='dispatch-offer-manual'),
    path('offers/<uuid:pk>/accept/', DispatchOfferAcceptView.as_view(), name='dispatch-offer-accept'),
]
