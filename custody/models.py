from django.conf import settings
from django.db import models

from claims.models import Claim
from items.models import Item


class CustodyRecord(models.Model):
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='custody_records')
    from_holder = models.CharField(max_length=150, blank=True)
    to_holder = models.CharField(max_length=150)
    shelf_location = models.CharField(max_length=150, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='custody_actions')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.item.item_code}: {self.from_holder} -> {self.to_holder}'


class Handover(models.Model):
    claim = models.OneToOneField(Claim, on_delete=models.CASCADE, related_name='handover')
    officer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='handovers')
    otp_hash = models.CharField(max_length=128, blank=True)
    otp_expiry = models.DateTimeField(null=True, blank=True)
    id_checked = models.BooleanField(default=False)
    proof_photo = models.ImageField(upload_to='handovers/%Y/%m/', null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f'Handover for claim #{self.claim_id}'


class DisposalRecord(models.Model):
    METHOD_CHOICES = [('DONATE', 'Donate'), ('DESTROY', 'Destroy'), ('TRANSFER', 'Transfer')]

    item = models.OneToOneField(Item, on_delete=models.CASCADE, related_name='disposal')
    method = models.CharField(max_length=10, choices=METHOD_CHOICES)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='disposals_approved')
    disposed_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Disposal of {self.item.item_code} ({self.method})'
