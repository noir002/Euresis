from django.conf import settings
from django.db import models


class Category(models.Model):
    name = models.CharField(max_length=100)
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL, related_name='children')
    retention_days = models.PositiveIntegerField(default=30)

    class Meta:
        verbose_name_plural = 'categories'
        ordering = ['name']

    def __str__(self):
        return self.name


class Location(models.Model):
    name = models.CharField(max_length=100)
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL, related_name='children')

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Item(models.Model):
    KIND_LOST = 'LOST'
    KIND_FOUND = 'FOUND'
    KIND_CHOICES = [(KIND_LOST, 'Lost'), (KIND_FOUND, 'Found')]

    FOUND_STATUS_CHOICES = [
        ('REPORTED', 'Reported'),
        ('IN_CUSTODY', 'In custody'),
        ('CLAIM_PENDING', 'Claim pending'),
        ('HANDED_OVER', 'Handed over'),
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
    title = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    colour = models.CharField(max_length=50, blank=True)
    brand = models.CharField(max_length=50, blank=True)
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, related_name='items')
    location = models.ForeignKey(Location, on_delete=models.SET_NULL, null=True, related_name='items')
    event_time = models.DateTimeField(help_text='When the item was lost or found')
    status = models.CharField(max_length=20, blank=True, choices=FOUND_STATUS_CHOICES + LOST_STATUS_CHOICES)
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reported_items')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.status:
            self.status = 'REPORTED' if self.kind == self.KIND_FOUND else 'OPEN'
        super().save(*args, **kwargs)
        if not self.item_code:
            self.item_code = f'EUR-{self.pk:04d}'
            super().save(update_fields=['item_code'])

    def __str__(self):
        return f'{self.item_code} - {self.title}'


class ItemPhoto(models.Model):
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='photos')
    image = models.ImageField(upload_to='items/%Y/%m/')

    def __str__(self):
        return f'Photo for {self.item.item_code}'


class PrivateDetail(models.Model):
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='private_details')
    question_label = models.CharField(max_length=150)
    answer_encrypted = models.BinaryField()

    def __str__(self):
        return f'{self.item.item_code}: {self.question_label}'


class MatchSuggestion(models.Model):
    lost_item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='match_as_lost')
    found_item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='match_as_found')
    score = models.FloatField()
    dismissed = models.BooleanField(default=False)

    class Meta:
        unique_together = ('lost_item', 'found_item')
        ordering = ['-score']

    def __str__(self):
        return f'{self.lost_item.item_code} <-> {self.found_item.item_code} ({self.score:.2f})'


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications')
    message = models.CharField(max_length=255)
    link = models.CharField(max_length=255, blank=True)
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user}: {self.message[:40]}'
