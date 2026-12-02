from django.contrib import admin

from .models import CustodyRecord, DisposalRecord, Handover


@admin.register(CustodyRecord)
class CustodyRecordAdmin(admin.ModelAdmin):
    """Append-only ledger — no add/change/delete via admin, matching the app itself."""

    list_display = ('item', 'from_holder', 'to_holder', 'shelf_location', 'actor', 'created_at')
    list_filter = ('actor',)
    readonly_fields = [f.name for f in CustodyRecord._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Handover)
class HandoverAdmin(admin.ModelAdmin):
    list_display = ('claim', 'officer', 'otp_attempts', 'id_checked', 'completed_at')


@admin.register(DisposalRecord)
class DisposalRecordAdmin(admin.ModelAdmin):
    list_display = ('item', 'method', 'recorded_by', 'approved_by', 'disposed_at')
    list_filter = ('method',)
