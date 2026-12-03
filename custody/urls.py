from django.urls import path

from . import views

app_name = 'custody'

urlpatterns = [
    path('', views.security_dashboard, name='security_dashboard'),
    path('custody/', views.custody_list, name='custody_list'),
    path('custody/create/', views.intake_create, name='intake_create'),
    path('custody/<int:item_pk>/log/', views.custody_log, name='custody_log'),
    path('inventory/', views.custody_inventory, name='custody_inventory'),
    path('claims/', views.claims_review, name='claims_review'),
    path('claims/<int:claim_pk>/<str:decision>/', views.claim_decide, name='claim_decide'),
    path('matches/', views.match_review, name='match_review'),
    path('handover/', views.handover_list, name='handover_list'),
    path('handover/<int:claim_pk>/', views.handover_detail, name='handover_detail'),
    path('handover/<int:claim_pk>/receipt/', views.handover_receipt, name='handover_receipt'),
    path('handover/photo/<int:pk>/', views.serve_handover_photo, name='handover_photo'),
    path('disposal/', views.disposal_list, name='disposal_list'),
    path('disposal/<int:item_pk>/record/', views.disposal_record, name='disposal_record'),
    path('disposal/<int:item_pk>/approve/', views.disposal_approve, name='disposal_approve'),
]
