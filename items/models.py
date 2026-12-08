from django.conf import settings
from django.db import models

from catalog.models import Category, Location


class Item(models.Model):
    KIND_LOST = 'LOST'
    KIND_FOUND = 'FOUND'
    KIND_CHOICES = [(KIND_LOST, 'Lost'), (KIND_FOUND, 'Found')]

    # FOUND: REPORTED -> IN_CUSTODY -> CLAIM_PENDING -> HANDED_OVER
    #                                                 -> DISPOSAL_LIST -> DISPOSED
    FOUND_STATUS_CHOICES = [
        ('REPORTED', 'Reported'),
        ('IN_CUSTODY', 'In custody'),
        ('CLAIM_PENDING', 'Claim pending'),
        ('HANDED_OVER', 'Handed over'),
        ('DISPOSAL_LIST', 'On disposal list'),
        ('DISPOSED', 'Disposed'),
    ]
    LOST_STATUS_CHOICES = [
        ('OPEN', 'Open'),
        ('MATCHED', 'Matched'),
        ('RESOLVED', 'Resolved'),
        ('CLOSED', 'Closed'),
    ]

    item_code = models.CharField(max_length=20, unique=True, blank=True)
    kind = models.CharField(max_length=5, choices=KIND_CHOICES)
    title = models.CharField(max_length=80)
    description = models.TextField(max_length=1000, blank=True)
    colour = models.CharField(max_length=50, blank=True)
    brand = models.CharField(max_length=50, blank=True)
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, related_name='items')
    location = models.ForeignKey(Location, on_delete=models.SET_NULL, null=True, blank=True, related_name='items')
    location_other = models.CharField(
        max_length=150, blank=True,
        help_text="Freeform location, used when the catalog list doesn't have the right place.",
    )
    event_time = models.DateTimeField(help_text='When the item was lost or found')
    status = models.CharField(max_length=20, blank=True, choices=FOUND_STATUS_CHOICES + LOST_STATUS_CHOICES)
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reported_items')
    finder_note = models.CharField(
        max_length=200, blank=True,
        help_text='Set by Security when logging a found item on behalf of a walk-in finder.',
    )
    disposal_warning_sent = models.BooleanField(
        default=False, help_text='A "nearing retention expiry" notice has gone out — see age_items.',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    ACTIVE_CLAIM_STATUSES = ['SUBMITTED', 'PASSED', 'APPROVED']

    def save(self, *args, **kwargs):
        if not self.status:
            self.status = 'REPORTED' if self.kind == self.KIND_FOUND else 'OPEN'
        super().save(*args, **kwargs)
        if not self.item_code:
            self.item_code = f'EUR-{self.pk:04d}'
            super().save(update_fields=['item_code'])

    def has_active_claim(self):
        return self.claims.filter(status__in=self.ACTIVE_CLAIM_STATUSES).exists()

    @property
    def location_display(self):
        """The location to show in a template — the catalog entry if one was picked, otherwise
        whatever freeform text the reporter typed in (or nothing, if neither was given)."""
        if self.location_id:
            return str(self.location)
        return self.location_other or None

    def custody_since(self):
        """When the item actually entered Security custody, for retention-period purposes —
        falls back to the report date if it was never logged into custody (shouldn't normally
        happen, but a safe default beats an AttributeError)."""
        first_record = self.custody_records.order_by('created_at').first()
        return first_record.created_at if first_record else self.created_at

    def is_visible_to(self, user):
        """Whether `user` may see this item's full detail and photos — the owner and Security
        always can; everyone else only for a found item still publicly listed. Shared by
        item_detail (the page) and serve_photo (its images), so the two can never disagree."""
        if user.is_authenticated and (user.pk == self.reporter_id or user.is_security()):
            return True
        return self.kind == self.KIND_FOUND and self.status not in ('HANDED_OVER', 'DISPOSED')

    def is_editable_by(self, user):
        return user.is_authenticated and user.pk == self.reporter_id and not self.has_active_claim()

    def is_closeable_by(self, user):
        return (
            user.is_authenticated and user.pk == self.reporter_id
            and self.kind == self.KIND_LOST and self.status in ('OPEN', 'MATCHED')
        )

    def __str__(self):
        return f'{self.item_code} - {self.title}'


class ItemPhoto(models.Model):
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='photos')
    image = models.ImageField(upload_to='items/%Y/%m/')

    def __str__(self):
        return f'Photo for {self.item.item_code}'


class PrivateDetailManager(models.Manager):
    """Scopes access to hidden Q&A rows. Public/owner item views must not import this model at
    all; only claims verification and the Security item view should ever query it."""

    def for_item(self, item):
        return self.get_queryset().filter(item=item)


class PrivateDetail(models.Model):
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='private_details')
    question_label = models.CharField(max_length=150)
    answer_encrypted = models.BinaryField()

    objects = PrivateDetailManager()

    def __str__(self):
        return f'{self.item.item_code}: {self.question_label}'
