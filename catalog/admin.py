from django.contrib import admin

from .models import Category, Location


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'parent', 'retention_days', 'is_active')
    list_filter = ('is_active',)


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ('name', 'kind', 'parent', 'is_active')
    list_filter = ('kind', 'is_active')
