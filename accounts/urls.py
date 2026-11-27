from django.urls import path

from . import views

app_name = 'accounts'

urlpatterns = [
    path('register/', views.register, name='register'),
    path('login/', views.EuresisLoginView.as_view(), name='login'),
    path('logout/', views.EuresisLogoutView.as_view(), name='logout'),
]
