from unittest.mock import patch

from django.core import mail
from django.test import RequestFactory, TestCase
from django.urls import reverse

from accounts.models import User
from custody.services import send_otp
from custody.models import Handover

from .context_processors import unread_count
from .models import Notification
from .services import notify, send_otp_email


class NotifyServiceTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('student@lpu.in', password='pw12345')

    def test_notify_creates_notification_and_sends_matching_email(self):
        notify(
            self.user, 'A possible match was found for EUR-0001.', link='/items/EUR-0001/matches/',
            subject='Possible match for EUR-0001', template='possible_match',
        )
        self.assertEqual(Notification.objects.filter(user=self.user).count(), 1)
        notification = Notification.objects.get(user=self.user)
        self.assertFalse(notification.is_read)

        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.subject, 'Possible match for EUR-0001')
        self.assertIn('A possible match was found for EUR-0001.', email.body)
        self.assertIn('http://127.0.0.1:8000/items/EUR-0001/matches/', email.body)
        # multipart/alternative carries the HTML version alongside the plain-text body
        html_body, mimetype = email.alternatives[0]
        self.assertEqual(mimetype, 'text/html')
        self.assertIn('Possible match found', html_body)

    def test_notify_without_email_flag_skips_email(self):
        notify(self.user, 'In-app only.', email=False)
        self.assertEqual(Notification.objects.filter(user=self.user).count(), 1)
        self.assertEqual(len(mail.outbox), 0)

    def test_email_failure_is_logged_and_does_not_crash_or_lose_the_notification(self):
        with patch('notifications.services.send_mail', side_effect=RuntimeError('SMTP is down')):
            notify(self.user, 'Still shows up in-app.')  # must not raise
        self.assertEqual(Notification.objects.filter(user=self.user).count(), 1)


class HandoverOtpEmailTest(TestCase):
    """OTPs must never leak into the in-app Notification feed — email only."""

    def setUp(self):
        self.user = User.objects.create_user('claimant@lpu.in', password='pw12345')

    def test_send_otp_email_sends_mail_without_creating_a_notification(self):
        send_otp_email(self.user.email, '123456', 10)
        self.assertEqual(Notification.objects.count(), 0)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('123456', mail.outbox[0].body)

    def test_custody_send_otp_never_creates_a_notification(self):
        from accounts.models import User as U
        from claims.models import Claim
        from items.models import Item
        from django.utils import timezone

        finder = U.objects.create_user('finder9@lpu.in', password='pw12345')
        officer = U.objects.create_user('officer9@lpu.in', password='pw12345')
        found_item = Item.objects.create(kind=Item.KIND_FOUND, title='Found bag', event_time=timezone.now(), reporter=finder)
        claim = Claim.objects.create(found_item=found_item, claimant=self.user, status='APPROVED')
        handover = Handover.objects.create(claim=claim, officer=officer)

        send_otp(handover, self.user.email)
        self.assertEqual(Notification.objects.count(), 0)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Euresis handover OTP', mail.outbox[0].subject)


class UnreadCountContextProcessorTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('student2@lpu.in', password='pw12345')
        self.factory = RequestFactory()

    def test_counts_only_unread_notifications_for_the_logged_in_user(self):
        Notification.objects.create(user=self.user, message='one', is_read=False)
        Notification.objects.create(user=self.user, message='two', is_read=True)
        request = self.factory.get('/')
        request.user = self.user
        self.assertEqual(unread_count(request), {'unread_notifications_count': 1})

    def test_anonymous_user_gets_no_count(self):
        from django.contrib.auth.models import AnonymousUser
        request = self.factory.get('/')
        request.user = AnonymousUser()
        self.assertEqual(unread_count(request), {})


class NotificationViewsTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('student3@lpu.in', password='pw12345')
        self.client.login(email='student3@lpu.in', password='pw12345')

    def test_notification_list_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse('notifications:notification_list'))
        self.assertEqual(response.status_code, 302)

    def test_mark_notification_read_marks_it_and_follows_its_link(self):
        notif = Notification.objects.create(user=self.user, message='hi', link='/board/')
        response = self.client.get(reverse('notifications:mark_notification_read', args=[notif.pk]))
        notif.refresh_from_db()
        self.assertTrue(notif.is_read)
        self.assertRedirects(response, '/board/')

    def test_cannot_mark_another_users_notification_read(self):
        other = User.objects.create_user('other3@lpu.in', password='pw12345')
        notif = Notification.objects.create(user=other, message='not yours')
        response = self.client.get(reverse('notifications:mark_notification_read', args=[notif.pk]))
        self.assertEqual(response.status_code, 404)

    def test_mark_all_read_clears_every_unread_notification(self):
        Notification.objects.create(user=self.user, message='one')
        Notification.objects.create(user=self.user, message='two')
        self.client.post(reverse('notifications:mark_all_read'))
        self.assertEqual(self.user.notifications.filter(is_read=False).count(), 0)
