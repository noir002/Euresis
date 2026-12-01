from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from claims.models import Claim
from items.crypto import encrypt_answer
from items.models import Item, PrivateDetail


class ClaimFlowTest(TestCase):
    def setUp(self):
        self.finder = User.objects.create_user('finder@lpu.in', password='pw12345')
        self.claimant = User.objects.create_user('claimant@lpu.in', password='pw12345')
        self.found_item = Item.objects.create(
            kind=Item.KIND_FOUND, title='Found wallet', description='desc',
            event_time=timezone.now(), reporter=self.finder,
        )
        self.detail1 = PrivateDetail.objects.create(
            item=self.found_item, question_label='Q1', answer_encrypted=encrypt_answer('blue')
        )
        self.detail2 = PrivateDetail.objects.create(
            item=self.found_item, question_label='Q2', answer_encrypted=encrypt_answer('leather')
        )

    def test_finder_cannot_claim_own_item(self):
        self.client.login(email='finder@lpu.in', password='pw12345')
        response = self.client.get(reverse('claim_item', args=[self.found_item.pk]))
        self.assertEqual(response.status_code, 403)

    def test_correct_answers_pass_verification(self):
        self.client.login(email='claimant@lpu.in', password='pw12345')
        response = self.client.post(reverse('claim_item', args=[self.found_item.pk]), {
            f'answer_{self.detail1.pk}': 'blue',
            f'answer_{self.detail2.pk}': 'leather',
        })
        self.assertEqual(response.status_code, 200)
        claim = Claim.objects.get(found_item=self.found_item, claimant=self.claimant)
        self.assertEqual(claim.status, 'PASSED')
        self.found_item.refresh_from_db()
        self.assertEqual(self.found_item.status, 'CLAIM_PENDING')

    def test_wrong_answers_lock_after_three_attempts(self):
        self.client.login(email='claimant@lpu.in', password='pw12345')
        url = reverse('claim_item', args=[self.found_item.pk])
        for _ in range(3):
            self.client.post(url, {
                f'answer_{self.detail1.pk}': 'wrong',
                f'answer_{self.detail2.pk}': 'wrong',
            })
        claim = Claim.objects.get(found_item=self.found_item, claimant=self.claimant)
        self.assertEqual(claim.status, 'FAILED')
        self.assertEqual(claim.attempts, 3)

        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'locked')
