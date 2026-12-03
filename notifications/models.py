from django.conf import settings
from django.db import models


class Notification(models.Model):
    """In-app notification. Never store an OTP or a hidden-detail answer in `message` —
    those belong only in an email template's own context (see notifications/services.py)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications')
    message = models.CharField(max_length=255)
    link = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user}: {self.message[:40]}'
