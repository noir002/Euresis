from django.contrib import admin

from .models import Category, Item, ItemPhoto, Location, MatchSuggestion, Notification, PrivateDetail


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'parent', 'retention_days')


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ('name', 'parent')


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


@admin.register(MatchSuggestion)
class MatchSuggestionAdmin(admin.ModelAdmin):
    list_display = ('lost_item', 'found_item', 'score', 'dismissed')


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('user', 'message', 'read', 'created_at')
