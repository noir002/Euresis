import hashlib
import random

from django.core.mail import send_mail
from django.conf import settings
from django.utils import timezone
from datetime import timedelta


def generate_otp():
    return f'{random.randint(0, 999999):06d}'


def hash_otp(otp):
    return hashlib.sha256(otp.encode('utf-8')).hexdigest()


def send_otp(handover, email):
    otp = generate_otp()
    handover.otp_hash = hash_otp(otp)
    handover.otp_expiry = timezone.now() + timedelta(minutes=10)
    handover.save(update_fields=['otp_hash', 'otp_expiry'])
    send_mail(
        subject='Euresis handover OTP',
        message=f'Your one-time code for collecting your item is {otp}. It expires in 10 minutes.',
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[email] if email else [],
        fail_silently=True,
    )
    return otp


def verify_otp(handover, otp):
    if not handover.otp_hash or not handover.otp_expiry:
        return False
    if timezone.now() > handover.otp_expiry:
        return False
    return handover.otp_hash == hash_otp(otp)
