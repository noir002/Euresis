from django.urls import path

from . import views

app_name = 'custody'

urlpatterns = [
    path('custody/', views.custody_list, name='custody_list'),
    path('custody/<int:item_pk>/log/', views.custody_log, name='custody_log'),
    path('claims/', views.claims_review, name='claims_review'),
    path('claims/<int:claim_pk>/<str:decision>/', views.claim_decide, name='claim_decide'),
    path('matches/', views.match_review, name='match_review'),
    path('handover/', views.handover_list, name='handover_list'),
    path('handover/<int:claim_pk>/', views.handover_detail, name='handover_detail'),
    path('handover/<int:claim_pk>/receipt/', views.handover_receipt, name='handover_receipt'),
    path('disposal/', views.disposal_list, name='disposal_list'),
    path('disposal/<int:item_pk>/record/', views.disposal_record, name='disposal_record'),
]
