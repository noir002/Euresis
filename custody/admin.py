from django.contrib import admin

from .models import CustodyRecord, DisposalRecord, Handover


@admin.register(CustodyRecord)
class CustodyRecordAdmin(admin.ModelAdmin):
    list_display = ('item', 'from_holder', 'to_holder', 'shelf_location', 'actor', 'created_at')


@admin.register(Handover)
class HandoverAdmin(admin.ModelAdmin):
    list_display = ('claim', 'officer', 'id_checked', 'completed_at')


@admin.register(DisposalRecord)
class DisposalRecordAdmin(admin.ModelAdmin):
    list_display = ('item', 'method', 'approved_by', 'disposed_at')
