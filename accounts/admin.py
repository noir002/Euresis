from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class EuresisUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ('Euresis profile', {'fields': ('reg_no', 'phone')}),
    )
    list_display = ('username', 'email', 'reg_no', 'phone', 'is_staff', 'is_superuser')
