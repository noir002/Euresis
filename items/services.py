import io

from django.conf import settings
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_IMAGE_FORMATS = {'JPEG', 'PNG', 'WEBP'}


class PhotoValidationError(Exception):
    """Raised for an upload that isn't a small JPEG/PNG/WEBP image."""


def process_photo(uploaded_file):
    """Validate, strip EXIF/GPS, fix orientation, downscale, and return a ContentFile.

    Raises PhotoValidationError if the upload is too large, unreadable, or not one of
    the allowed formats — callers should catch this and skip/report the file.
    """
    if uploaded_file.size > settings.MAX_UPLOAD_SIZE:
        raise PhotoValidationError('Image is larger than 5 MB.')

    try:
        probe = Image.open(uploaded_file)
        probe.verify()  # cheap integrity check; the file must be reopened afterwards
    except (UnidentifiedImageError, OSError):
        raise PhotoValidationError('File is not a readable image.')

    uploaded_file.seek(0)
    image = Image.open(uploaded_file)
    if image.format not in ALLOWED_IMAGE_FORMATS:
        raise PhotoValidationError(f'Unsupported image format: {image.format}')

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


def save_private_details(item, qa_pairs):
    """Encrypt and store the found-item's hidden verification questions/answers."""
    from core.crypto import encrypt_answer
    from .models import PrivateDetail

    for label, answer in qa_pairs:
        PrivateDetail.objects.create(item=item, question_label=label, answer_encrypted=encrypt_answer(answer))


def notify(user, message, link=''):
    from .models import Notification
    return Notification.objects.create(user=user, message=message, link=link)
