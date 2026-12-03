from django.conf import settings
from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone

from core.services import log_action
from items.models import Item
from matching.models import MatchSuggestion
from notifications.services import notify

STALE_LOST_DAYS = 60
WARNING_WINDOW_DAYS = settings.DISPOSAL_WARNING_WINDOW_DAYS


class Command(BaseCommand):
    help = (
        'Date-based maintenance, safe to run any time (e.g. from a daily cron job): '
        'ages out stale LOST reports, warns owners as a found item nears its retention '
        'deadline, and moves expired, unclaimed found items onto the disposal list.'
    )

    def handle(self, *args, **options):
        closed_count = self._close_stale_lost_reports()
        warned_count = self._warn_nearing_expiry()
        disposal_count = self._move_expired_to_disposal_list()

        self.stdout.write(self.style.SUCCESS(
            f'Closed {closed_count} stale lost report(s). '
            f'Sent {warned_count} retention warning(s). '
            f'Moved {disposal_count} item(s) to the disposal list.'
        ))

    def _close_stale_lost_reports(self):
        cutoff = timezone.now() - timezone.timedelta(days=STALE_LOST_DAYS)
        stale_lost = Item.objects.filter(kind=Item.KIND_LOST, status__in=['OPEN', 'MATCHED'], created_at__lt=cutoff)
        count = 0
        for item in stale_lost:
            item.status = 'CLOSED'
            item.save(update_fields=['status'])
            log_action(None, 'auto_close_stale_lost', target_type='Item', target_id=item.item_code,
                       details=f'Aged out after {STALE_LOST_DAYS} days')
            count += 1
        return count

    def _eligible_found_items(self):
        """Found items still in the system, with no open claim and a known category
        (retention_days lives on Category) — the candidate pool for both warning and disposal."""
        return (
            Item.objects.filter(kind=Item.KIND_FOUND, category__isnull=False)
            .exclude(status__in=['HANDED_OVER', 'DISPOSAL_LIST', 'DISPOSED'])
            .exclude(claims__status__in=Item.ACTIVE_CLAIM_STATUSES)
            .select_related('category')
            .distinct()
        )

    def _days_until_expiry(self, item, now):
        age_days = (now - item.custody_since()).days
        return item.category.retention_days - age_days

    def _warn_nearing_expiry(self):
        now = timezone.now()
        count = 0
        for item in self._eligible_found_items().filter(disposal_warning_sent=False):
            if 0 < self._days_until_expiry(item, now) <= WARNING_WINDOW_DAYS:
                notify(
                    item.reporter, f'{item.item_code} will be eligible for disposal soon unless claimed.',
                    subject=f'{item.item_code} will be eligible for disposal soon', template='disposal_warning',
                )
                for suggestion in MatchSuggestion.objects.filter(found_item=item, dismissed=False).select_related('lost_item'):
                    notify(
                        suggestion.lost_item.reporter,
                        f'A found item matching your lost report ({suggestion.lost_item.item_code}) will be eligible for disposal soon.',
                        subject=f'A matching item for {suggestion.lost_item.item_code} will be eligible for disposal soon',
                        template='disposal_warning',
                    )
                item.disposal_warning_sent = True
                item.save(update_fields=['disposal_warning_sent'])
                log_action(None, 'disposal_warning', target_type='Item', target_id=item.item_code,
                           details=f'{self._days_until_expiry(item, now)} day(s) left')
                count += 1
        return count

    def _move_expired_to_disposal_list(self):
        now = timezone.now()
        count = 0
        for item in self._eligible_found_items():
            if self._days_until_expiry(item, now) <= 0:
                item.status = 'DISPOSAL_LIST'
                item.save(update_fields=['status'])
                notify(
                    item.reporter, f'{item.item_code} has reached its retention limit and moved to the disposal list.',
                    subject=f'{item.item_code} has moved to the disposal list', template='disposal_warning',
                )
                log_action(None, 'disposal_list', target_type='Item', target_id=item.item_code,
                           details='Retention period expired with no open claim.')
                count += 1
        return count
