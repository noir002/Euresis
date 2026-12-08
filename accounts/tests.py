from django.contrib.auth.models import AnonymousUser, Group
from django.core import mail
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone
from django.views.generic import TemplateView

from .decorators import AdminRequiredMixin, SecurityRequiredMixin
from .models import User
from .services import send_phone_otp, verify_phone_otp


class RegisterLoginTest(TestCase):
    def test_register_creates_user_in_student_staff_group_and_logs_in(self):
        response = self.client.post(reverse('accounts:register'), {
            'email': 'newstudent@lpu.in',
            'full_name': 'New Student',
            'reg_no': '12012399',
            'phone': '9000000099',
            'password1': 'a-very-strange-pw-1',
            'password2': 'a-very-strange-pw-1',
            'privacy_accepted': 'on',
        })
        self.assertRedirects(response, reverse('accounts:verify_phone'))
        user = User.objects.get(email='newstudent@lpu.in')
        self.assertTrue(user.groups.filter(name='Student/Staff').exists())
        self.assertIsNotNone(user.privacy_accepted_at)
        self.assertFalse(user.phone_verified)
        self.assertTrue(user.is_pending_approval())

    def test_login_with_email(self):
        User.objects.create_user('existing@lpu.in', password='pw12345')
        # AuthenticationForm's field is always named "username" in the POST data,
        # even though USERNAME_FIELD is "email" and that's what it validates against.
        response = self.client.post(reverse('accounts:login'), {
            'username': 'existing@lpu.in',
            'password': 'pw12345',
        })
        self.assertRedirects(response, reverse('dashboard'))


class _SecurityOnlyView(SecurityRequiredMixin, TemplateView):
    template_name = 'base.html'


class _AdminOnlyView(AdminRequiredMixin, TemplateView):
    template_name = 'base.html'


class RoleMixinTest(TestCase):
    """Unit-tests the class-based mixins directly (no project view uses them yet)."""

    def setUp(self):
        self.factory = RequestFactory()
        self.student = User.objects.create_user('student@lpu.in', password='pw12345')

    def test_security_mixin_blocks_non_security(self):
        request = self.factory.get('/fake-security-only/')
        request.user = self.student
        with self.assertRaises(PermissionDenied):
            _SecurityOnlyView.as_view()(request)

    def test_admin_mixin_blocks_non_admin(self):
        request = self.factory.get('/fake-admin-only/')
        request.user = self.student
        with self.assertRaises(PermissionDenied):
            _AdminOnlyView.as_view()(request)

    def test_security_mixin_redirects_an_anonymous_visitor_instead_of_403ing(self):
        request = self.factory.get('/fake-security-only/')
        request.user = AnonymousUser()
        response = _SecurityOnlyView.as_view()(request)
        self.assertEqual(response.status_code, 302)

    def test_admin_mixin_redirects_an_anonymous_visitor_instead_of_403ing(self):
        request = self.factory.get('/fake-admin-only/')
        request.user = AnonymousUser()
        response = _AdminOnlyView.as_view()(request)
        self.assertEqual(response.status_code, 302)


class PhoneOTPServiceTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('otp@lpu.in', password='pw12345', phone='9000000001')
        self.user.phone_verified = False
        self.user.save(update_fields=['phone_verified'])

    def test_send_phone_otp_emails_the_code_and_stores_a_hash(self):
        otp = send_phone_otp(self.user)
        self.user.refresh_from_db()
        self.assertTrue(self.user.phone_otp_hash)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(otp, mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].to, [self.user.email])

    def test_correct_otp_verifies_the_phone(self):
        otp = send_phone_otp(self.user)
        self.assertTrue(verify_phone_otp(self.user, otp))
        self.user.refresh_from_db()
        self.assertTrue(self.user.phone_verified)
        self.assertEqual(self.user.phone_otp_hash, '')

    def test_wrong_otp_fails_and_counts_an_attempt(self):
        send_phone_otp(self.user)
        self.assertFalse(verify_phone_otp(self.user, '000000'))
        self.user.refresh_from_db()
        self.assertFalse(self.user.phone_verified)
        self.assertEqual(self.user.phone_otp_attempts, 1)

    def test_locks_out_after_three_wrong_attempts(self):
        send_phone_otp(self.user)
        for _ in range(3):
            self.assertFalse(verify_phone_otp(self.user, '000000'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.phone_otp_locked())
        # Even the real code no longer works once locked out — a resend is required.
        self.assertFalse(verify_phone_otp(self.user, '000000'))

    def test_expired_otp_fails(self):
        otp = send_phone_otp(self.user)
        self.user.phone_otp_expiry = timezone.now() - timezone.timedelta(minutes=1)
        self.user.save(update_fields=['phone_otp_expiry'])
        self.assertFalse(verify_phone_otp(self.user, otp))


class VerifiedAccountGateTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('pending@lpu.in', password='pw12345')

    def _login(self):
        self.client.login(email='pending@lpu.in', password='pw12345')

    def test_unverified_phone_blocks_report_lost_and_redirects_to_verify(self):
        self.user.phone_verified = False
        self.user.save(update_fields=['phone_verified'])
        self._login()
        response = self.client.get(reverse('report_lost'))
        self.assertRedirects(response, reverse('accounts:verify_phone'))

    def test_verified_but_pending_approval_blocks_report_found(self):
        self.user.approval_status = User.APPROVAL_PENDING
        self.user.save(update_fields=['approval_status'])
        self._login()
        response = self.client.get(reverse('report_found'))
        self.assertRedirects(response, reverse('accounts:pending_approval'))

    def test_verified_but_pending_approval_blocks_claim_item(self):
        self.user.approval_status = User.APPROVAL_PENDING
        self.user.save(update_fields=['approval_status'])
        self._login()
        response = self.client.get(reverse('claim_item', args=['EUR-0001']))
        self.assertRedirects(response, reverse('accounts:pending_approval'))

    def test_verified_and_approved_user_reaches_report_lost(self):
        self._login()
        response = self.client.get(reverse('report_lost'))
        self.assertEqual(response.status_code, 200)


class ManageUsersTest(TestCase):
    def setUp(self):
        admin_group, _ = Group.objects.get_or_create(name='Administrator')
        self.admin = User.objects.create_user('admin@lpu.in', password='pw12345')
        self.admin.groups.add(admin_group)
        self.pending_user = User.objects.create_user('newcomer@lpu.in', password='pw12345')
        self.pending_user.approval_status = User.APPROVAL_PENDING
        self.pending_user.phone_verified = False
        self.pending_user.save(update_fields=['approval_status', 'phone_verified'])
        self.client.login(email='admin@lpu.in', password='pw12345')

    def test_non_admin_cannot_reach_manage_users(self):
        student = User.objects.create_user('student@lpu.in', password='pw12345')
        self.client.logout()
        self.client.login(email='student@lpu.in', password='pw12345')
        response = self.client.get(reverse('accounts:manage_users'))
        self.assertEqual(response.status_code, 403)

    def test_manage_users_lists_the_pending_registration(self):
        response = self.client.get(reverse('accounts:manage_users'))
        self.assertContains(response, 'newcomer@lpu.in')

    def test_approve_user_flips_status_and_emails_them(self):
        response = self.client.post(reverse('accounts:approve_user', args=[self.pending_user.pk]))
        self.assertRedirects(response, reverse('accounts:manage_users'))
        self.pending_user.refresh_from_db()
        self.assertTrue(self.pending_user.is_approved_member())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.pending_user.email])

    def test_reject_user_deletes_the_registration_and_emails_them(self):
        email = self.pending_user.email
        response = self.client.post(reverse('accounts:reject_user', args=[self.pending_user.pk]))
        self.assertRedirects(response, reverse('accounts:manage_users'))
        self.assertFalse(User.objects.filter(pk=self.pending_user.pk).exists())
        self.assertEqual(mail.outbox[0].to, [email])

    def test_delete_user_requires_typing_the_exact_email(self):
        self.pending_user.approval_status = User.APPROVAL_APPROVED
        self.pending_user.phone_verified = True
        self.pending_user.save(update_fields=['approval_status', 'phone_verified'])

        wrong = self.client.post(reverse('accounts:delete_user', args=[self.pending_user.pk]), {
            'confirm_email': 'not-the-right-email@lpu.in',
        })
        self.assertRedirects(wrong, reverse('accounts:delete_user_confirm', args=[self.pending_user.pk]))
        self.pending_user.refresh_from_db()
        self.assertTrue(self.pending_user.is_active)
        self.assertEqual(self.pending_user.email, 'newcomer@lpu.in')

        right = self.client.post(reverse('accounts:delete_user', args=[self.pending_user.pk]), {
            'confirm_email': 'newcomer@lpu.in',
        })
        self.assertRedirects(right, reverse('accounts:manage_users'))
        self.pending_user.refresh_from_db()
        self.assertFalse(self.pending_user.is_active)
        self.assertNotEqual(self.pending_user.email, 'newcomer@lpu.in')
