from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from catalog.models import Category, Location
from items.crypto import encrypt_answer
from items.models import Item, PrivateDetail


class PublicBoardPrivacyTest(TestCase):
    def setUp(self):
        self.reporter = User.objects.create_user('finder@lpu.in', password='pw12345')
        self.category = Category.objects.create(name='Keys')
        self.location = Location.objects.create(name='Library')

    def _make_found_item(self, status, secret):
        item = Item.objects.create(
            kind=Item.KIND_FOUND, title=f'Item {status}', description='desc',
            category=self.category, location=self.location,
            event_time=timezone.now(), reporter=self.reporter, status=status,
        )
        PrivateDetail.objects.create(item=item, question_label='Secret question', answer_encrypted=encrypt_answer(secret))
        return item

    def test_no_private_answers_leak_for_any_status(self):
        statuses = ['REPORTED', 'IN_CUSTODY', 'CLAIM_PENDING', 'HANDED_OVER', 'DISPOSED']
        secrets = {}
        for status in statuses:
            secret = f'super-secret-{status.lower()}'
            secrets[status] = secret
            self._make_found_item(status, secret)

        response = self.client.get(reverse('public_board'))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        for secret in secrets.values():
            self.assertNotIn(secret, content)
        self.assertNotIn('Secret question', content)
