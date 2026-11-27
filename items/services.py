import difflib
import io

from django.conf import settings
from django.core.files.base import ContentFile
from PIL import Image, ImageOps


def process_photo(uploaded_file):
    """Strip EXIF/GPS, fix orientation, downscale, return a ContentFile."""
    image = Image.open(uploaded_file)
    image = ImageOps.exif_transpose(image)
    if image.mode in ('RGBA', 'P'):
        image = image.convert('RGB')

    max_dim = settings.MAX_IMAGE_DIMENSION
    if max(image.size) > max_dim:
        image.thumbnail((max_dim, max_dim), Image.LANCZOS)

    buffer = io.BytesIO()
    image.save(buffer, format='JPEG', quality=85)
    buffer.seek(0)
    name = getattr(uploaded_file, 'name', 'photo.jpg')
    base = name.rsplit('.', 1)[0]
    return ContentFile(buffer.read(), name=f'{base}.jpg')


def _category_score(a, b):
    if a and b:
        if a.id == b.id:
            return 1.0
        if a.parent_id and a.parent_id == b.id:
            return 0.5
        if b.parent_id and b.parent_id == a.id:
            return 0.5
    return 0.0


def _location_score(a, b):
    if a and b:
        if a.id == b.id:
            return 1.0
        if a.parent_id and a.parent_id == b.id:
            return 0.5
        if b.parent_id and b.parent_id == a.id:
            return 0.5
    return 0.0


def _text_score(lost, found):
    a = f'{lost.title} {lost.description}'.lower()
    b = f'{found.title} {found.description}'.lower()
    return difflib.SequenceMatcher(None, a, b).ratio()


def _time_score(lost, found):
    delta_days = (found.event_time - lost.event_time).total_seconds() / 86400.0
    if delta_days < 0:
        return 0.0
    if delta_days <= 2:
        return 1.0
    if delta_days >= 30:
        return 0.0
    return max(0.0, 1 - (delta_days - 2) / 28.0)


def notify(user, message, link=''):
    from .models import Notification
    return Notification.objects.create(user=user, message=message, link=link)


def compute_match_score(lost, found):
    category = _category_score(lost.category, found.category)
    if lost.colour and found.colour and lost.colour.strip().lower() == found.colour.strip().lower():
        category = min(1.0, category + 0.1)
    elif lost.brand and found.brand and lost.brand.strip().lower() == found.brand.strip().lower():
        category = min(1.0, category + 0.1)

    text = _text_score(lost, found)
    location = _location_score(lost.location, found.location)
    time = _time_score(lost, found)

    return 0.40 * category + 0.25 * text + 0.20 * location + 0.15 * time
