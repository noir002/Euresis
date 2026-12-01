from django.conf import settings
from django.db import models

from items.models import Item, PrivateDetail

# Claims that still count as "active" — a claimant may only have one of these per found item.
ACTIVE_STATUSES = ['SUBMITTED', 'FAILED', 'PASSED', 'APPROVED']


class Claim(models.Model):
    STATUS_CHOICES = [
        ('SUBMITTED', 'Submitted'),
        ('PASSED', 'Passed verification'),
        ('FAILED', 'Failed verification'),
        ('LOCKED', 'Locked (3 failed attempts)'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
        ('COMPLETED', 'Completed'),
        ('WITHDRAWN', 'Withdrawn'),
    ]

    found_item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='claims')
    claimant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='claims')
    lost_item = models.ForeignKey(Item, on_delete=models.SET_NULL, null=True, blank=True, related_name='claims_as_lost')
    note = models.CharField(max_length=300, blank=True, help_text="Claimant's own note, e.g. why they think it's theirs.")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='SUBMITTED')
    attempts = models.PositiveIntegerField(default=0)
    score = models.FloatField(null=True, blank=True)
    verify_in_person = models.BooleanField(
        default=False, help_text='Found item has fewer than 2 hidden details — Security must verify in person.',
    )
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='claims_decided',
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    reject_reason = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-score', '-created_at']
        constraints = [
            # "One active claim per (found_item, claimant)" — once a claim is
            # rejected/withdrawn/completed, the row stops counting, so a fresh claim can start.
            models.UniqueConstraint(
                fields=['found_item', 'claimant'],
                condition=models.Q(status__in=ACTIVE_STATUSES),
                name='one_active_claim_per_item_per_claimant',
            ),
            # The real safety net against a double-approval race: the database itself refuses
            # a second APPROVED row for the same found_item, regardless of request timing —
            # this holds even on SQLite, where select_for_update() is a documented no-op.
            models.UniqueConstraint(
                fields=['found_item'],
                condition=models.Q(status='APPROVED'),
                name='one_approved_claim_per_found_item',
            ),
        ]

    def __str__(self):
        return f'Claim #{self.pk} on {self.found_item.item_code} by {self.claimant}'

    def is_locked(self):
        return self.status == 'LOCKED'

    def is_withdrawable(self):
        return self.status in ('SUBMITTED', 'FAILED', 'PASSED')


class VerificationAnswer(models.Model):
    """Records whether one hidden-detail question was answered correctly — never the raw text."""

    claim = models.ForeignKey(Claim, on_delete=models.CASCADE, related_name='verification_answers')
    private_detail = models.ForeignKey(PrivateDetail, on_delete=models.CASCADE, related_name='verification_answers')
    is_correct = models.BooleanField()
    answered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['private_detail_id']

    def __str__(self):
        return f'Claim #{self.claim_id}: {self.private_detail.question_label} ({"correct" if self.is_correct else "wrong"})'
