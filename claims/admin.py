from django.contrib import admin

from .models import Claim, VerificationAnswer


class VerificationAnswerInline(admin.TabularInline):
    model = VerificationAnswer
    extra = 0
    readonly_fields = ('private_detail', 'is_correct', 'answered_at')
    can_delete = False


@admin.register(Claim)
class ClaimAdmin(admin.ModelAdmin):
    list_display = ('id', 'found_item', 'claimant', 'status', 'attempts', 'score', 'verify_in_person', 'decided_by', 'created_at')
    list_filter = ('status', 'verify_in_person')
    inlines = [VerificationAnswerInline]
