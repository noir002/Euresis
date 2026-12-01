from django.urls import path

from . import views

app_name = 'accounts'

urlpatterns = [
    path('register/', views.register, name='register'),
    path('login/', views.EuresisLoginView.as_view(), name='login'),
    path('logout/', views.EuresisLogoutView.as_view(), name='logout'),
    path('profile/', views.profile, name='profile'),
    path('delete/', views.delete_account, name='delete_account'),

    path('password/change/', views.EuresisPasswordChangeView.as_view(), name='password_change'),
    path('password/change/done/', views.EuresisPasswordChangeDoneView.as_view(), name='password_change_done'),
    path('password/reset/', views.EuresisPasswordResetView.as_view(), name='password_reset'),
    path('password/reset/done/', views.EuresisPasswordResetDoneView.as_view(), name='password_reset_done'),
    path('reset/<uidb64>/<token>/', views.EuresisPasswordResetConfirmView.as_view(), name='password_reset_confirm'),
    path('reset/done/', views.EuresisPasswordResetCompleteView.as_view(), name='password_reset_complete'),
]
