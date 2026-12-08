"""Phone-number verification for new self-registrations.

No real SMS gateway is configured for this project, so the "phone OTP" is emailed to the
account's own address instead — it verifies the person controls the email on file (and that a
phone number is recorded against the account) rather than that they control the phone itself.
Swapping in a real SMS provider later only means changing what send_phone_otp does with the
generated code; the hashing, expiry and attempt-counting below stay the same either way — the
same shape as custody/services.py's handover OTP.
"""

import secrets
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.utils import timezone

from notifications.services import send_template_email

OTP_VALIDITY_MINUTES = 10


def generate_otp():
    return f'{secrets.randbelow(1_000_000):06d}'


def send_phone_otp(user):
    otp = generate_otp()
    user.phone_otp_hash = make_password(otp)
    user.phone_otp_expiry = timezone.now() + timedelta(minutes=OTP_VALIDITY_MINUTES)
    user.phone_otp_attempts = 0
    user.save(update_fields=['phone_otp_hash', 'phone_otp_expiry', 'phone_otp_attempts'])
    send_template_email(user.email, 'Verify your Euresis phone number', 'phone_otp', {
        'otp': otp, 'validity_minutes': OTP_VALIDITY_MINUTES, 'phone': user.phone,
    })
    return otp


def verify_phone_otp(user, submitted_otp):
    """Checks the code and counts the attempt. Returns True only on a correct, unexpired
    code — every call (right or wrong) counts towards the 3-attempt cap, same as the
    handover OTP, after which a resend is required."""
    if user.phone_otp_locked():
        return False
    if not user.phone_otp_hash or not user.phone_otp_expiry or timezone.now() > user.phone_otp_expiry:
        return False

    user.phone_otp_attempts += 1
    user.save(update_fields=['phone_otp_attempts'])
    if check_password(submitted_otp, user.phone_otp_hash):
        user.phone_verified = True
        user.phone_otp_hash = ''
        user.save(update_fields=['phone_verified', 'phone_otp_hash'])
        return True
    return False
