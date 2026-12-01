from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class EuresisUserAdmin(UserAdmin):
    ordering = ('email',)
    list_display = ('email', 'full_name', 'reg_no', 'phone', 'is_staff', 'is_superuser', 'is_active')
    search_fields = ('email', 'full_name', 'reg_no')
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('Profile', {'fields': ('full_name', 'reg_no', 'phone', 'privacy_accepted_at')}),
        ('Permissions', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Important dates', {'fields': ('last_login', 'date_joined')}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'full_name', 'password1', 'password2'),
        }),
    )
