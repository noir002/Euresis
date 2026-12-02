import io
import threading
import time

from PIL import Image

from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import OperationalError, connections
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from claims.models import Claim
from custody.models import Handover
from custody.services import generate_otp, send_otp
from items.models import Item


def _small_jpeg(name='proof.jpg'):
    buffer = io.BytesIO()
    Image.new('RGB', (20, 20), color='green').save(buffer, format='JPEG')
    return SimpleUploadedFile(name, buffer.getvalue(), content_type='image/jpeg')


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


class ConcurrentClaimApprovalTest(TransactionTestCase):
    """TransactionTestCase (not TestCase) so the two threads see real, separate
    transactions instead of sharing the single outer transaction TestCase wraps
    every test in — only then can we actually exercise the select_for_update() path."""

    def setUp(self):
        security_group, _ = Group.objects.get_or_create(name='Security')
        self.officer = User.objects.create_user('officer@lpu.in', password='pw12345')
        self.officer.groups.add(security_group)

        finder = User.objects.create_user('finder@lpu.in', password='pw12345')
        claimant1 = User.objects.create_user('claimant1@lpu.in', password='pw12345')
        claimant2 = User.objects.create_user('claimant2@lpu.in', password='pw12345')

        self.found_item = Item.objects.create(
            kind=Item.KIND_FOUND, title='Found bag', description='desc',
            event_time=timezone.now(), reporter=finder, status='CLAIM_PENDING',
        )
        self.claim1 = Claim.objects.create(found_item=self.found_item, claimant=claimant1, status='PASSED', score=0.9)
        self.claim2 = Claim.objects.create(found_item=self.found_item, claimant=claimant2, status='PASSED', score=0.7)

    def test_only_one_concurrent_approval_wins(self):
        # Log both clients in up front and outside the race — a session write is itself a
        # write transaction, and racing it too would test SQLite's single-writer lock
        # instead of the view's select_for_update() section we actually care about.
        client_a, client_b = Client(), Client()
        client_a.login(email='officer@lpu.in', password='pw12345')
        client_b.login(email='officer@lpu.in', password='pw12345')

        barrier = threading.Barrier(2)
        results = {}

        def approve(client, claim_pk, key):
            barrier.wait()  # line both threads up so they hit claim_decide at nearly the same instant
            try:
                # SQLite's shared-cache test database serialises writers more bluntly than
                # Postgres would (a real "database table is locked" rather than a queued
                # wait) — retrying here only works around that test-environment quirk; the
                # view's own transaction.atomic()+select_for_update() is what's under test.
                for attempt in range(10):
                    try:
                        results[key] = client.post(reverse('custody:claim_decide', args=[claim_pk, 'approve'])).status_code
                        break
                    except OperationalError:
                        if attempt == 9:
                            raise
                        time.sleep(0.2)
            finally:
                connections.close_all()  # this thread's connection must not leak into the next test

        t1 = threading.Thread(target=approve, args=(client_a, self.claim1.pk, 'a'))
        t2 = threading.Thread(target=approve, args=(client_b, self.claim2.pk, 'b'))
        t1.start()
        t2.start()
        t1.join(timeout=15)
        t2.join(timeout=15)

        self.claim1.refresh_from_db()
        self.claim2.refresh_from_db()
        statuses = {self.claim1.status, self.claim2.status}

        # Both requests "succeeded" at the HTTP level (claim_decide always redirects), but
        # the two claims must not both end up APPROVED — exactly one wins.
        self.assertEqual(results.get('a'), 302)
        self.assertEqual(results.get('b'), 302)
        self.assertEqual(statuses, {'APPROVED', 'REJECTED'})


class HandoverFlowTest(TestCase):
    def setUp(self):
        security_group, _ = Group.objects.get_or_create(name='Security')
        self.officer = User.objects.create_user('officer@lpu.in', password='pw12345')
        self.officer.groups.add(security_group)

        finder = User.objects.create_user('finder@lpu.in', password='pw12345')
        self.claimant = User.objects.create_user('claimant@lpu.in', password='pw12345')
        self.found_item = Item.objects.create(
            kind=Item.KIND_FOUND, title='Found bag', event_time=timezone.now(), reporter=finder,
        )
        self.client.login(email='officer@lpu.in', password='pw12345')

    def test_handover_blocked_unless_claim_approved(self):
        claim = Claim.objects.create(found_item=self.found_item, claimant=self.claimant, status='PASSED')
        response = self.client.get(reverse('custody:handover_detail', args=[claim.pk]))
        self.assertEqual(response.status_code, 404)

    def test_wrong_otp_rejected_and_counts_as_an_attempt(self):
        claim = Claim.objects.create(found_item=self.found_item, claimant=self.claimant, status='APPROVED')
        handover = Handover.objects.create(claim=claim, officer=self.officer)
        send_otp(handover, self.claimant.email)

        response = self.client.post(reverse('custody:handover_detail', args=[claim.pk]), {
            'otp': '000000', 'id_checked': 'on', 'proof_photo': _small_jpeg(),
        })
        self.assertEqual(response.status_code, 200)  # re-renders the form, no redirect
        handover.refresh_from_db()
        self.assertEqual(handover.otp_attempts, 1)
        self.assertIsNone(handover.completed_at)

    def test_expired_otp_rejected(self):
        claim = Claim.objects.create(found_item=self.found_item, claimant=self.claimant, status='APPROVED')
        handover = Handover.objects.create(claim=claim, officer=self.officer)
        otp = send_otp(handover, self.claimant.email)
        handover.otp_expiry = timezone.now() - timezone.timedelta(minutes=1)
        handover.save(update_fields=['otp_expiry'])

        response = self.client.post(reverse('custody:handover_detail', args=[claim.pk]), {
            'otp': otp, 'id_checked': 'on', 'proof_photo': _small_jpeg(),
        })
        self.assertEqual(response.status_code, 200)
        handover.refresh_from_db()
        self.assertIsNone(handover.completed_at)

    def test_three_wrong_otps_lock_until_resend(self):
        claim = Claim.objects.create(found_item=self.found_item, claimant=self.claimant, status='APPROVED')
        handover = Handover.objects.create(claim=claim, officer=self.officer)
        send_otp(handover, self.claimant.email)
        url = reverse('custody:handover_detail', args=[claim.pk])

        for _ in range(Handover.MAX_OTP_ATTEMPTS):
            self.client.post(url, {'otp': '000000', 'id_checked': 'on', 'proof_photo': _small_jpeg()})
        handover.refresh_from_db()
        self.assertTrue(handover.otp_locked())

        # A 4th attempt, even with proof it would have been correct, still doesn't get checked.
        otp = generate_otp()
        from django.contrib.auth.hashers import make_password
        handover.otp_hash = make_password(otp)
        handover.save(update_fields=['otp_hash'])
        response = self.client.post(url, {'otp': otp, 'id_checked': 'on', 'proof_photo': _small_jpeg()})
        self.assertEqual(response.status_code, 302)  # redirected back, not completed
        handover.refresh_from_db()
        self.assertIsNone(handover.completed_at)

    def test_proof_photo_required_to_complete_handover(self):
        claim = Claim.objects.create(found_item=self.found_item, claimant=self.claimant, status='APPROVED')
        handover = Handover.objects.create(claim=claim, officer=self.officer)
        otp = send_otp(handover, self.claimant.email)

        response = self.client.post(reverse('custody:handover_detail', args=[claim.pk]), {
            'otp': otp, 'id_checked': 'on',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'field is required', status_code=200)
        handover.refresh_from_db()
        self.assertIsNone(handover.completed_at)

    def test_correct_otp_with_photo_completes_handover(self):
        claim = Claim.objects.create(found_item=self.found_item, claimant=self.claimant, status='APPROVED')
        handover = Handover.objects.create(claim=claim, officer=self.officer)
        otp = send_otp(handover, self.claimant.email)

        response = self.client.post(reverse('custody:handover_detail', args=[claim.pk]), {
            'otp': otp, 'id_checked': 'on', 'proof_photo': _small_jpeg(),
        })
        self.assertRedirects(response, reverse('custody:handover_receipt', args=[claim.pk]))
        claim.refresh_from_db()
        self.found_item.refresh_from_db()
        handover.refresh_from_db()
        self.assertEqual(claim.status, 'COMPLETED')
        self.assertEqual(self.found_item.status, 'HANDED_OVER')
        self.assertIsNotNone(handover.completed_at)
        self.assertTrue(handover.proof_photo)
