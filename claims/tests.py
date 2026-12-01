from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from claims.models import Claim, VerificationAnswer
from core.crypto import encrypt_answer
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
        response = self.client.get(reverse('claim_item', args=[self.found_item.item_code]))
        self.assertEqual(response.status_code, 403)

    def test_correct_answers_pass_verification(self):
        self.client.login(email='claimant@lpu.in', password='pw12345')
        response = self.client.post(reverse('claim_item', args=[self.found_item.item_code]), {
            f'answer_{self.detail1.pk}': 'blue',
            f'answer_{self.detail2.pk}': 'leather',
        })
        self.assertEqual(response.status_code, 200)
        claim = Claim.objects.get(found_item=self.found_item, claimant=self.claimant)
        self.assertEqual(claim.status, 'PASSED')
        self.found_item.refresh_from_db()
        self.assertEqual(self.found_item.status, 'CLAIM_PENDING')

    def test_verification_answers_recorded_without_raw_text(self):
        self.client.login(email='claimant@lpu.in', password='pw12345')
        self.client.post(reverse('claim_item', args=[self.found_item.item_code]), {
            f'answer_{self.detail1.pk}': 'BLUE', f'answer_{self.detail2.pk}': 'leather.',
        })
        claim = Claim.objects.get(found_item=self.found_item, claimant=self.claimant)
        answers = VerificationAnswer.objects.filter(claim=claim).select_related('private_detail')
        self.assertEqual(answers.count(), 2)
        self.assertTrue(all(a.is_correct for a in answers))  # punctuation normalised away
        # The model has nowhere to put a raw answer string — only a boolean survives.
        self.assertEqual({f.name for f in VerificationAnswer._meta.fields},
                          {'id', 'claim', 'private_detail', 'is_correct', 'answered_at'})

    def test_wrong_answers_lock_after_three_attempts(self):
        self.client.login(email='claimant@lpu.in', password='pw12345')
        url = reverse('claim_item', args=[self.found_item.item_code])
        for _ in range(3):
            self.client.post(url, {
                f'answer_{self.detail1.pk}': 'wrong',
                f'answer_{self.detail2.pk}': 'wrong',
            })
        claim = Claim.objects.get(found_item=self.found_item, claimant=self.claimant)
        self.assertEqual(claim.status, 'LOCKED')
        self.assertEqual(claim.attempts, 3)

        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'locked')

    def test_claimant_can_withdraw_before_decision(self):
        self.client.login(email='claimant@lpu.in', password='pw12345')
        self.client.post(reverse('claim_item', args=[self.found_item.item_code]), {
            f'answer_{self.detail1.pk}': 'wrong', f'answer_{self.detail2.pk}': 'wrong',
        })
        claim = Claim.objects.get(found_item=self.found_item, claimant=self.claimant)
        self.assertEqual(claim.status, 'FAILED')

        response = self.client.post(reverse('withdraw_claim', args=[claim.pk]))
        self.assertRedirects(response, reverse('my_claims'))
        claim.refresh_from_db()
        self.assertEqual(claim.status, 'WITHDRAWN')

    def test_withdrawing_allows_a_fresh_claim(self):
        self.client.login(email='claimant@lpu.in', password='pw12345')
        url = reverse('claim_item', args=[self.found_item.item_code])
        self.client.post(url, {f'answer_{self.detail1.pk}': 'wrong', f'answer_{self.detail2.pk}': 'wrong'})
        first_claim = Claim.objects.get(found_item=self.found_item, claimant=self.claimant)
        self.client.post(reverse('withdraw_claim', args=[first_claim.pk]))

        response = self.client.post(url, {f'answer_{self.detail1.pk}': 'blue', f'answer_{self.detail2.pk}': 'leather'})
        self.assertEqual(response.status_code, 200)
        claims = Claim.objects.filter(found_item=self.found_item, claimant=self.claimant).order_by('id')
        self.assertEqual(claims.count(), 2)
        self.assertEqual(claims.last().status, 'PASSED')


class VerifyInPersonTest(TestCase):
    def test_item_with_one_hidden_detail_skips_straight_to_security(self):
        finder = User.objects.create_user('finder2@lpu.in', password='pw12345')
        claimant = User.objects.create_user('claimant2@lpu.in', password='pw12345')
        found_item = Item.objects.create(
            kind=Item.KIND_FOUND, title='Found keys', event_time=timezone.now(), reporter=finder,
        )
        PrivateDetail.objects.create(item=found_item, question_label='Only one question',
                                     answer_encrypted=encrypt_answer('answer'))

        self.client.login(email='claimant2@lpu.in', password='pw12345')
        response = self.client.get(reverse('claim_item', args=[found_item.item_code]))
        self.assertEqual(response.status_code, 200)
        claim = Claim.objects.get(found_item=found_item, claimant=claimant)
        self.assertTrue(claim.verify_in_person)
        self.assertEqual(claim.status, 'SUBMITTED')
        found_item.refresh_from_db()
        self.assertEqual(found_item.status, 'CLAIM_PENDING')
