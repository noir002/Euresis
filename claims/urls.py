from django.urls import path

from . import views

urlpatterns = [
    path('claim/<int:item_pk>/', views.claim_item, name='claim_item'),
]
