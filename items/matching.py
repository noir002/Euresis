from django.urls import reverse

from .models import Item, MatchSuggestion
from .services import compute_match_score, notify

MATCH_THRESHOLD = 0.5


def run_matching_for_item(item):
    """Find/save matches for a freshly saved lost or found item."""
    if item.kind == Item.KIND_LOST:
        candidates = Item.objects.filter(kind=Item.KIND_FOUND).exclude(status__in=['HANDED_OVER', 'DISPOSED'])
        for found in candidates:
            _consider_pair(item, found)
    else:
        candidates = Item.objects.filter(kind=Item.KIND_LOST).exclude(status__in=['RESOLVED', 'CLOSED'])
        for lost in candidates:
            _consider_pair(lost, item)


def _consider_pair(lost, found):
    score = compute_match_score(lost, found)
    if score < MATCH_THRESHOLD:
        return
    suggestion, created = MatchSuggestion.objects.update_or_create(
        lost_item=lost, found_item=found, defaults={'score': score}
    )
    if created:
        if lost.status == 'OPEN':
            lost.status = 'MATCHED'
            lost.save(update_fields=['status'])
        notify(
            lost.reporter,
            f'A possible match was found for your lost report {lost.item_code}.',
            link=reverse('item_matches', args=[lost.item_code]),
        )


def rematch_all():
    count = 0
    lost_items = Item.objects.filter(kind=Item.KIND_LOST).exclude(status__in=['RESOLVED', 'CLOSED'])
    found_items = Item.objects.filter(kind=Item.KIND_FOUND).exclude(status__in=['HANDED_OVER', 'DISPOSED'])
    for lost in lost_items:
        for found in found_items:
            before = MatchSuggestion.objects.filter(lost_item=lost, found_item=found).exists()
            _consider_pair(lost, found)
            if not before and MatchSuggestion.objects.filter(lost_item=lost, found_item=found).exists():
                count += 1
    return count
