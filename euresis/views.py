from django.shortcuts import render

from catalog.models import Location
from items.models import Item

HUB_ITEM_LIMIT = 4
HUB_COUNT_LIMIT = 6


def home(request):
    live_found = Item.objects.filter(kind=Item.KIND_FOUND).exclude(status__in=['HANDED_OVER', 'DISPOSED'])

    found_items = (
        live_found.select_related('location').prefetch_related('photos').order_by('-created_at')[:HUB_ITEM_LIMIT]
    )

    hubs = []
    for location in Location.objects.filter(parent__isnull=True).order_by('name'):
        count = live_found.filter(location__in=[location, *location.children.all()]).count()
        if count:
            hubs.append({'name': location.name, 'count': count})
    hubs.sort(key=lambda h: h['count'], reverse=True)
    hubs = hubs[:HUB_COUNT_LIMIT]

    return render(request, 'home.html', {
        'found_items': found_items,
        'hubs': hubs,
    })
