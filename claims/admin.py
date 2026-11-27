from django.contrib import admin

from .models import Claim


@admin.register(Claim)
class ClaimAdmin(admin.ModelAdmin):
    list_display = ('id', 'found_item', 'claimant', 'status', 'attempts', 'score', 'created_at')
    list_filter = ('status',)
