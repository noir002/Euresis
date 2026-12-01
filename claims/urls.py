from django.urls import path

from . import views

urlpatterns = [
    path('items/<str:item_code>/claim/', views.claim_item, name='claim_item'),
    path('claims/mine/', views.my_claims, name='my_claims'),
    path('claims/<int:pk>/withdraw/', views.withdraw, name='withdraw_claim'),
]
