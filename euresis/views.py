from django.shortcuts import render

from catalog.models import Location
from items.models import Item
from items.public import public_board_queryset

HUB_ITEM_LIMIT = 4
HUB_COUNT_LIMIT = 6


def home(request):
    live_found = Item.objects.filter(kind=Item.KIND_FOUND).exclude(status__in=['HANDED_OVER', 'DISPOSED'])

    # Goes through the same safe projection as the public board — this mosaic is public too.
    found_items = public_board_queryset()[:HUB_ITEM_LIMIT]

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
