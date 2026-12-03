"""The matching engine: scores a (lost, found) pair and upserts MatchSuggestions.

score = 0.40*category + 0.25*text + 0.20*location + 0.15*time
Weights and the acceptance threshold are constants in settings.py (MATCH_WEIGHTS,
MATCH_THRESHOLD) so they can be tuned without touching this code.
"""

import difflib
import re

from django.conf import settings
from django.urls import reverse

from notifications.services import notify

from .models import MatchSuggestion

STOPWORDS = {
    'a', 'an', 'the', 'and', 'or', 'but', 'of', 'in', 'on', 'at', 'to', 'for', 'with',
    'is', 'it', 'its', 'my', 'me', 'i', 'was', 'were', 'has', 'have', 'had', 'be',
    'been', 'near', 'this', 'that', 'some', 'got', 'left', 'found', 'lost',
}
_WORD_RE = re.compile(r"[a-z0-9']+")


def _words(text):
    return {w for w in _WORD_RE.findall(text.lower()) if w not in STOPWORDS}


def _same_parent(a, b):
    """True if a and b are distinct siblings under the same (non-null) parent."""
    return a.parent_id is not None and a.parent_id == b.parent_id


def _category_score(a, b):
    if a and b:
        if a.id == b.id:
            return 1.0
        if _same_parent(a, b):
            return 0.5
    return 0.0


def _location_score(a, b):
    if a and b:
        if a.id == b.id:
            return 1.0
        if _same_parent(a, b):
            return 0.5
    return 0.0


def _text_score(lost, found):
    a = f'{lost.title} {lost.description}'.strip().lower()
    b = f'{found.title} {found.description}'.strip().lower()

    ratio = difflib.SequenceMatcher(None, a, b).ratio()

    words_a, words_b = _words(a), _words(b)
    if words_a or words_b:
        jaccard = len(words_a & words_b) / len(words_a | words_b) if (words_a | words_b) else 0.0
    else:
        jaccard = 0.0

    return 0.5 * ratio + 0.5 * jaccard


def _time_score(lost, found):
    delta_days = (found.event_time - lost.event_time).total_seconds() / 86400.0
    if delta_days < 0:
        return 0.0
    if delta_days <= 2:
        return 1.0
    if delta_days >= 30:
        return 0.0
    return max(0.0, 1 - (delta_days - 2) / 28.0)


def compute_match_score(lost, found):
    """Returns (score, breakdown) where breakdown has one float per factor."""
    category = _category_score(lost.category, found.category)
    if lost.colour and found.colour and lost.colour.strip().lower() == found.colour.strip().lower():
        category = min(1.0, category + 0.1)
    elif lost.brand and found.brand and lost.brand.strip().lower() == found.brand.strip().lower():
        category = min(1.0, category + 0.1)

    text = _text_score(lost, found)
    location = _location_score(lost.location, found.location)
    time = _time_score(lost, found)

    weights = settings.MATCH_WEIGHTS
    score = (
        weights['category'] * category + weights['text'] * text
        + weights['location'] * location + weights['time'] * time
    )
    breakdown = {'category': round(category, 3), 'text': round(text, 3),
                 'location': round(location, 3), 'time': round(time, 3)}
    return score, breakdown


def run_matching_for(item):
    """Finds/saves matches for a freshly saved lost or found item against open opposite-kind items."""
    from items.models import Item

    if item.kind == Item.KIND_LOST:
        candidates = Item.objects.filter(kind=Item.KIND_FOUND).exclude(status__in=['HANDED_OVER', 'DISPOSED'])
        for found in candidates:
            _consider_pair(item, found)
    else:
        candidates = Item.objects.filter(kind=Item.KIND_LOST).exclude(status__in=['RESOLVED', 'CLOSED'])
        for lost in candidates:
            _consider_pair(lost, item)


def _consider_pair(lost, found):
    score, breakdown = compute_match_score(lost, found)
    if score < settings.MATCH_THRESHOLD:
        return
    suggestion, created = MatchSuggestion.objects.update_or_create(
        lost_item=lost, found_item=found, defaults={'score': score, 'breakdown': breakdown},
    )
    if created:
        if lost.status == 'OPEN':
            lost.status = 'MATCHED'
            lost.save(update_fields=['status'])
        notify(
            lost.reporter,
            f'A possible match was found for your lost report {lost.item_code}.',
            link=reverse('item_matches', args=[lost.item_code]),
            subject=f'Possible match for your lost report {lost.item_code}', template='possible_match',
        )
    return suggestion


def rematch_all():
    """Recomputes suggestions between every open lost item and every open found item."""
    from items.models import Item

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
