"""Public-safe projections of Item data.

The public board and the public item-detail page must only ever go through this module.
It deliberately never touches PrivateDetail, the reporter's identity, or any field that
isn't listed on PublicItemView below — so there is no field left to accidentally leak,
rather than relying on template discipline alone.
"""

from dataclasses import dataclass, field

from django.db.models import Q
from django.urls import reverse

from .models import Item

BOARD_PAGE_SIZE = 20
DESCRIPTION_EXCERPT_LENGTH = 140
EXCLUDED_FOUND_STATUSES = ['HANDED_OVER', 'DISPOSED']


@dataclass
class PublicItemView:
    pk: int
    item_code: str
    title: str
    category_name: str
    colour: str
    brand: str
    location_name: str  # parent-level only, e.g. "Block 34" not "Block 34 / Room 301"
    date: object  # date the item was logged
    status: str
    status_display: str
    description: str
    photo_urls: list = field(default_factory=list)

    @property
    def photo_url(self):
        return self.photo_urls[0] if self.photo_urls else None


def _parent_level_location_name(location):
    if location is None:
        return ''
    return location.parent.name if location.parent_id else location.name


def _to_public_view(item, *, excerpt=True):
    photos = list(item.photos.all())
    description = item.description or ''
    if excerpt:
        description = description[:DESCRIPTION_EXCERPT_LENGTH]
    return PublicItemView(
        pk=item.pk,
        item_code=item.item_code,
        title=item.title,
        category_name=str(item.category) if item.category else '',
        colour=item.colour,
        brand=item.brand,
        location_name=_parent_level_location_name(item.location) or item.location_other,
        date=item.created_at.date(),
        status=item.status,
        status_display=item.get_status_display(),
        description=description,
        photo_urls=[reverse('item_photo', args=[p.pk]) for p in photos],
    )


def _visible_found_items():
    return (
        Item.objects.filter(kind=Item.KIND_FOUND)
        .exclude(status__in=EXCLUDED_FOUND_STATUSES)
        .select_related('category', 'location', 'location__parent')
        .prefetch_related('photos')
        .order_by('-created_at')
    )


def public_board_queryset(query='', category_id=None, location_id=None, date_from=None, date_to=None):
    """Returns a list[PublicItemView] for the public found-items board — safe fields only."""
    qs = _visible_found_items()
    if query:
        qs = qs.filter(Q(title__icontains=query) | Q(description__icontains=query) | Q(location_other__icontains=query))
    if category_id:
        qs = qs.filter(category_id=category_id)
    if location_id:
        qs = qs.filter(location_id=location_id)
    if date_from:
        qs = qs.filter(event_time__date__gte=date_from)
    if date_to:
        qs = qs.filter(event_time__date__lte=date_to)
    return [_to_public_view(item) for item in qs]


def public_item_detail(item_code):
    """Returns a PublicItemView for one found item, or None if it isn't publicly visible."""
    item = _visible_found_items().filter(item_code=item_code).first()
    if item is None:
        return None
    return _to_public_view(item, excerpt=False)
