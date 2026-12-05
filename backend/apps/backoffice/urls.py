from django.urls import path
from .views import LedgerView, OverviewView

urlpatterns = [
    path('overview/', OverviewView.as_view(), name='backoffice-overview'),
    path('ledger/', LedgerView.as_view(), name='backoffice-ledger'),
]
