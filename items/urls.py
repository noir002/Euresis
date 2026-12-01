from django.urls import path

from . import views

urlpatterns = [
    path('board/', views.public_board, name='public_board'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('notifications/<int:pk>/read/', views.mark_notification_read, name='mark_notification_read'),

    path('items/report/lost/', views.report_lost, name='report_lost'),
    path('items/report/found/', views.report_found, name='report_found'),
    path('items/mine/', views.my_reports, name='my_reports'),
    path('items/<str:item_code>/', views.item_detail, name='item_detail'),
    path('items/<str:item_code>/edit/', views.item_edit, name='item_edit'),
    path('items/<str:item_code>/close/', views.item_close, name='item_close'),
    path('items/<str:item_code>/matches/', views.item_matches, name='item_matches'),
    path('items/<str:item_code>/matches/<int:match_pk>/dismiss/', views.dismiss_match, name='dismiss_match'),
]
