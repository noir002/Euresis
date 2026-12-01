from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone

from core.services import log_action
from items.models import Item

STALE_LOST_DAYS = 60


class Command(BaseCommand):
    help = (
        'Ages out stale LOST reports (OPEN/MATCHED for over %d days) to CLOSED, '
        'and reports FOUND items now eligible for disposal review.' % STALE_LOST_DAYS
    )

    def handle(self, *args, **options):
        cutoff = timezone.now() - timezone.timedelta(days=STALE_LOST_DAYS)
        stale_lost = Item.objects.filter(kind=Item.KIND_LOST, status__in=['OPEN', 'MATCHED'], created_at__lt=cutoff)
        closed_count = 0
        for item in stale_lost:
            item.status = 'CLOSED'
            item.save(update_fields=['status'])
            log_action(None, 'auto_close_stale_lost', target_type='Item', target_id=item.item_code,
                       details=f'Aged out after {STALE_LOST_DAYS} days')
            closed_count += 1

        open_claim_q = Q(claims__status__in=['SUBMITTED', 'PASSED', 'APPROVED'])
        due_for_disposal = (
            Item.objects.filter(kind=Item.KIND_FOUND, category__isnull=False)
            .exclude(status__in=['HANDED_OVER', 'DISPOSED'])
            .exclude(open_claim_q)
            .distinct()
        )
        due_count = sum(
            1 for item in due_for_disposal
            if (timezone.now() - item.created_at).days >= item.category.retention_days
        )

        self.stdout.write(self.style.SUCCESS(
            f'Closed {closed_count} stale lost report(s). {due_count} found item(s) now eligible for disposal review.'
        ))
