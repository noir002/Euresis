from django.test import TestCase
from django.urls import reverse

from accounts.models import User

# Every /security/ and /reports/ URL, with the minimal kwargs needed to reverse() it.
# Listed by hand (not introspected from the urlconf) so a new URL only gets this
# guarantee once someone deliberately adds it here.
SECURITY_AND_REPORTS_URLS = [
    ('custody:security_dashboard', {}),
    ('custody:custody_list', {}),
    ('custody:intake_create', {}),
    ('custody:custody_log', {'item_pk': 1}),
    ('custody:custody_inventory', {}),
    ('custody:claims_review', {}),
    ('custody:claim_decide', {'claim_pk': 1, 'decision': 'approve'}),
    ('custody:match_review', {}),
    ('custody:handover_list', {}),
    ('custody:handover_detail', {'claim_pk': 1}),
    ('custody:handover_receipt', {'claim_pk': 1}),
    ('custody:handover_photo', {'pk': 1}),
    ('custody:disposal_list', {}),
    ('custody:disposal_record', {'item_pk': 1}),
    ('custody:disposal_approve', {'item_pk': 1}),
    ('reports:admin_reports', {}),
    ('reports:admin_reports_csv', {}),
    ('reports:run_ageing', {}),
]


class SecurityAndReportsRoleAccessTest(TestCase):
    """Phase 9.1: every /security/ and /reports/ URL must redirect an anonymous guest to
    login (302) and 403 a logged-in Student/Staff user — none of them should 404 (a typo'd
    name), leak their content, or 403 a guest before they even get the chance to log in."""

    def setUp(self):
        self.student = User.objects.create_user('student@lpu.in', password='pw12345')

    def test_anonymous_guest_is_redirected_to_login(self):
        login_path = reverse('accounts:login')
        for name, kwargs in SECURITY_AND_REPORTS_URLS:
            with self.subTest(url=name):
                response = self.client.get(reverse(name, kwargs=kwargs))
                self.assertEqual(response.status_code, 302, f'{name} did not redirect an anonymous guest')
                self.assertTrue(
                    response['Location'].startswith(login_path),
                    f'{name} redirected an anonymous guest to {response["Location"]!r}, not login',
                )

    def test_logged_in_student_gets_403(self):
        self.client.login(email='student@lpu.in', password='pw12345')
        for name, kwargs in SECURITY_AND_REPORTS_URLS:
            with self.subTest(url=name):
                response = self.client.get(reverse(name, kwargs=kwargs))
                self.assertEqual(response.status_code, 403, f'{name} did not 403 a logged-in student')
