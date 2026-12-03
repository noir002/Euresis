import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string

from .models import Notification

logger = logging.getLogger(__name__)


def notify(user, message, link='', email=True, subject='Euresis notification', template='generic', context=None):
    """Create an in-app Notification and, unless suppressed, email a matching message.

    `message` is shown in-app, so it must never contain a hidden-detail answer or an OTP —
    anything that sensitive belongs only in an email's own `context` (see send_otp_email,
    which bypasses this function entirely so an OTP never becomes an in-app Notification
    visible on a shared or borrowed device).
    """
    notification = Notification.objects.create(user=user, message=message, link=link)
    if email and user.email:
        send_template_email(user.email, subject, template, _build_context(message, link, user, context))
    return notification


def _build_context(message, link, user, extra):
    link_absolute = f'{settings.SITE_URL.rstrip("/")}{link}' if link else ''
    base = {'message': message, 'link': link, 'link_absolute': link_absolute, 'user': user}
    base.update(extra or {})
    return base


def send_template_email(to_email, subject, template, context):
    """Renders notifications/email/<template>.txt (+ .html) and sends it. A broken mail
    server must never break the request that triggered the notification, so a failure here
    is logged and swallowed rather than raised."""
    try:
        text_body = render_to_string(f'notifications/email/{template}.txt', context)
        html_body = render_to_string(f'notifications/email/{template}.html', context)
        send_mail(
            subject=subject,
            message=text_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[to_email],
            html_message=html_body,
        )
    except Exception:
        logger.exception('Failed to send "%s" email to %s', template, to_email)


def send_otp_email(to_email, otp, validity_minutes):
    """OTPs are email-only by design — never routed through notify(), which would also
    create an in-app Notification."""
    send_template_email(to_email, 'Euresis handover OTP', 'handover_otp', {
        'otp': otp, 'validity_minutes': validity_minutes,
    })
