from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from claims.models import Claim
from items.models import Item


class SecurityAccessTest(TestCase):
    def setUp(self):
        self.student = User.objects.create_user('student@lpu.in', password='pw12345')

    def test_non_security_cannot_open_handover(self):
        self.client.login(email='student@lpu.in', password='pw12345')
        response = self.client.get(reverse('custody:handover_list'))
        self.assertEqual(response.status_code, 403)


class ClaimApprovalTest(TestCase):
    def setUp(self):
        self.security_group, _ = Group.objects.get_or_create(name='Security')
        self.officer = User.objects.create_user('officer@lpu.in', password='pw12345')
        self.officer.groups.add(self.security_group)

        self.finder = User.objects.create_user('finder@lpu.in', password='pw12345')
        self.claimant1 = User.objects.create_user('claimant1@lpu.in', password='pw12345')
        self.claimant2 = User.objects.create_user('claimant2@lpu.in', password='pw12345')

        self.found_item = Item.objects.create(
            kind=Item.KIND_FOUND, title='Found bag', description='desc',
            event_time=timezone.now(), reporter=self.finder, status='CLAIM_PENDING',
        )
        self.claim1 = Claim.objects.create(found_item=self.found_item, claimant=self.claimant1, status='PASSED', score=0.9)
        self.claim2 = Claim.objects.create(found_item=self.found_item, claimant=self.claimant2, status='PASSED', score=0.7)

    def test_approving_one_claim_rejects_others(self):
        self.client.login(email='officer@lpu.in', password='pw12345')
        response = self.client.post(reverse('custody:claim_decide', args=[self.claim1.pk, 'approve']))
        self.assertEqual(response.status_code, 302)

        self.claim1.refresh_from_db()
        self.claim2.refresh_from_db()
        self.assertEqual(self.claim1.status, 'APPROVED')
        self.assertEqual(self.claim2.status, 'REJECTED')
