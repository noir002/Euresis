from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.views.generic import TemplateView

from .decorators import AdminRequiredMixin, SecurityRequiredMixin
from .models import User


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
        self.assertRedirects(response, reverse('dashboard'))
        user = User.objects.get(email='newstudent@lpu.in')
        self.assertTrue(user.groups.filter(name='Student/Staff').exists())
        self.assertIsNotNone(user.privacy_accepted_at)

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
