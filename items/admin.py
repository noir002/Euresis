from django.contrib import admin

from .models import Item, ItemPhoto, PrivateDetail

# Category/Location admin now lives in catalog/admin.py.
# MatchSuggestion admin now lives in matching/admin.py.
# Notification admin now lives in notifications/admin.py.


class ItemPhotoInline(admin.TabularInline):
    model = ItemPhoto
    extra = 0


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ('item_code', 'kind', 'title', 'status', 'category', 'location', 'reporter', 'created_at')
    list_filter = ('kind', 'status', 'category', 'location')
    search_fields = ('item_code', 'title', 'description')
    inlines = [ItemPhotoInline]


@admin.register(PrivateDetail)
class PrivateDetailAdmin(admin.ModelAdmin):
    list_display = ('item', 'question_label')
