from django.contrib import admin

from .models import MatchSuggestion


@admin.register(MatchSuggestion)
class MatchSuggestionAdmin(admin.ModelAdmin):
    list_display = ('lost_item', 'found_item', 'score', 'dismissed', 'created_at')
    list_filter = ('dismissed',)
