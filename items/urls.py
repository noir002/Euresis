from django.urls import path

from . import views

urlpatterns = [
    path('board/', views.public_board, name='public_board'),
    path('report/lost/', views.report_lost, name='report_lost'),
    path('report/found/', views.report_found, name='report_found'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('mine/<int:pk>/matches/', views.item_matches, name='item_matches'),
    path('notifications/<int:pk>/read/', views.mark_notification_read, name='mark_notification_read'),
]
