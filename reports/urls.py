from django.urls import path

from . import views

app_name = 'reports'

urlpatterns = [
    path('', views.admin_reports, name='admin_reports'),
    path('csv/', views.admin_reports_csv, name='admin_reports_csv'),
    path('run-ageing/', views.run_ageing, name='run_ageing'),
]
