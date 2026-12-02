import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from django.utils import timezone

OTP_VALIDITY_MINUTES = 10
OTP_RESEND_COOLDOWN_SECONDS = 60


def generate_otp():
    return f'{secrets.randbelow(1_000_000):06d}'


def send_otp(handover, email):
    otp = generate_otp()
    handover.otp_hash = make_password(otp)
    handover.otp_expiry = timezone.now() + timedelta(minutes=OTP_VALIDITY_MINUTES)
    handover.otp_attempts = 0
    handover.save(update_fields=['otp_hash', 'otp_expiry', 'otp_attempts'])
    send_mail(
        subject='Euresis handover OTP',
        message=f'Your one-time code for collecting your item is {otp}. It expires in {OTP_VALIDITY_MINUTES} minutes.',
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[email] if email else [],
        fail_silently=True,
    )
    return otp


def can_resend_otp(handover):
    if not handover.otp_expiry:
        return True
    sent_at = handover.otp_expiry - timedelta(minutes=OTP_VALIDITY_MINUTES)
    return (timezone.now() - sent_at).total_seconds() >= OTP_RESEND_COOLDOWN_SECONDS


def verify_otp(handover, otp):
    """Checks the OTP and counts the attempt. Returns True only on a correct, unexpired code —
    every call (right or wrong) counts towards the 3-attempt cap, after which a resend is required."""
    if handover.otp_locked():
        return False
    if not handover.otp_hash or not handover.otp_expiry or timezone.now() > handover.otp_expiry:
        return False

    handover.otp_attempts += 1
    handover.save(update_fields=['otp_attempts'])
    return check_password(otp, handover.otp_hash)
