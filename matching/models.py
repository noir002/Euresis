from django.db import models

from items.models import Item


class MatchSuggestion(models.Model):
    lost_item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='match_as_lost')
    found_item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='match_as_found')
    score = models.FloatField()
    breakdown = models.JSONField(default=dict, blank=True, help_text='Per-factor scores: category/text/location/time')
    dismissed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('lost_item', 'found_item')
        ordering = ['-score']

    def __str__(self):
        return f'{self.lost_item.item_code} <-> {self.found_item.item_code} ({self.score:.2f})'
