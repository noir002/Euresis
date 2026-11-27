from django.conf import settings
from django.db import models

from items.models import Item


class Claim(models.Model):
    STATUS_CHOICES = [
        ('SUBMITTED', 'Submitted'),
        ('PASSED', 'Passed verification'),
        ('FAILED', 'Failed verification'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
        ('COMPLETED', 'Completed'),
    ]

    found_item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='claims')
    claimant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='claims')
    lost_item = models.ForeignKey(Item, on_delete=models.SET_NULL, null=True, blank=True, related_name='claims_as_lost')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='SUBMITTED')
    attempts = models.PositiveIntegerField(default=0)
    score = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-score', '-created_at']

    def __str__(self):
        return f'Claim #{self.pk} on {self.found_item.item_code} by {self.claimant}'

    def is_locked(self):
        return self.attempts >= 3 and self.status == 'FAILED'
