import io

from PIL import Image
from PIL.TiffImagePlugin import IFDRational

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from catalog.models import Category, Location
from core.crypto import encrypt_answer
from items.models import Item, ItemPhoto, PrivateDetail
from items.services import PhotoValidationError, process_photo


def _jpeg_with_gps_exif():
    """Builds an in-memory JPEG that carries EXIF, including a GPS tag."""
    image = Image.new('RGB', (40, 40), color='blue')
    exif = image.getexif()
    exif[0x0112] = 1  # Orientation
    gps_ifd = exif.get_ifd(0x8825)
    gps_ifd[1] = 'N'  # GPSLatitudeRef
    gps_ifd[2] = (IFDRational(28, 1), IFDRational(36, 1), IFDRational(0, 1))  # GPSLatitude
    exif[0x8825] = gps_ifd
    buffer = io.BytesIO()
    image.save(buffer, format='JPEG', exif=exif)
    return buffer.getvalue()


class PublicBoardPrivacyTest(TestCase):
    def setUp(self):
        self.reporter = User.objects.create_user('finder@lpu.in', password='pw12345')
        self.other_user = User.objects.create_user('bystander@lpu.in', password='pw12345')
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

    def test_no_private_answers_leak_on_board_for_any_status(self):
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

    def test_no_private_answers_leak_on_item_detail_for_any_status(self):
        """Checked both anonymous and as an unrelated logged-in user, for every status."""
        statuses = ['REPORTED', 'IN_CUSTODY', 'CLAIM_PENDING', 'HANDED_OVER', 'DISPOSED']
        for status in statuses:
            secret = f'super-secret-{status.lower()}'
            item = self._make_found_item(status, secret)
            url = reverse('item_detail', args=[item.item_code])

            response = self.client.get(url)
            if status in ('HANDED_OVER', 'DISPOSED'):
                self.assertEqual(response.status_code, 403, status)
            else:
                self.assertEqual(response.status_code, 200, status)
                content = response.content.decode()
                self.assertNotIn(secret, content)
                self.assertNotIn('Secret question', content)
                self.assertNotIn(self.reporter.email, content)

            self.client.login(email='bystander@lpu.in', password='pw12345')
            response = self.client.get(url)
            if status in ('HANDED_OVER', 'DISPOSED'):
                self.assertEqual(response.status_code, 403, status)
            else:
                content = response.content.decode()
                self.assertNotIn(secret, content)
                self.assertNotIn('Secret question', content)
                self.assertNotIn(self.reporter.email, content)
            self.client.logout()

    def test_owner_and_security_see_decrypted_answers(self):
        item = self._make_found_item('REPORTED', 'the-real-answer')
        url = reverse('item_detail', args=[item.item_code])

        self.client.login(email='finder@lpu.in', password='pw12345')
        response = self.client.get(url)
        self.assertNotIn('the-real-answer', response.content.decode())  # owner view doesn't decrypt either

        from django.contrib.auth.models import Group
        security_group, _ = Group.objects.get_or_create(name='Security')
        officer = User.objects.create_user('officer@lpu.in', password='pw12345')
        officer.groups.add(security_group)
        self.client.login(email='officer@lpu.in', password='pw12345')
        response = self.client.get(url)
        self.assertIn('the-real-answer', response.content.decode())


class PhotoProcessingTest(TestCase):
    def test_exif_and_gps_are_stripped(self):
        upload = SimpleUploadedFile('photo.jpg', _jpeg_with_gps_exif(), content_type='image/jpeg')
        result = process_photo(upload)
        processed_image = Image.open(result)
        self.assertEqual(processed_image.format, 'JPEG')
        self.assertEqual(dict(processed_image.getexif()), {})

    def test_non_image_upload_rejected(self):
        upload = SimpleUploadedFile('not_a_photo.txt', b'hello world', content_type='text/plain')
        with self.assertRaises(PhotoValidationError):
            process_photo(upload)

    @override_settings(MAX_UPLOAD_SIZE=10)
    def test_oversized_upload_rejected(self):
        upload = SimpleUploadedFile('photo.jpg', _jpeg_with_gps_exif(), content_type='image/jpeg')
        with self.assertRaises(PhotoValidationError):
            process_photo(upload)


class ReportFoundValidationTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('finder@lpu.in', password='pw12345')
        self.client.login(email='finder@lpu.in', password='pw12345')

    def _post(self, **extra):
        data = {
            'title': 'Found wallet', 'description': 'desc', 'colour': '', 'brand': '',
            'category': '', 'location': '', 'event_time': '2026-01-01T10:00',
            'held_by': 'finder',
        }
        data.update(extra)
        return self.client.post(reverse('report_found'), data)

    def test_fewer_than_two_hidden_details_rejected(self):
        response = self._post(question_1='Only one question', answer_1='answer')
        self.assertEqual(response.status_code, 200)  # re-renders the form, not the success page
        self.assertFalse(Item.objects.filter(kind=Item.KIND_FOUND).exists())

    def test_two_hidden_details_accepted(self):
        response = self._post(
            question_1='Question one', answer_1='answer one',
            question_2='Question two', answer_2='answer two',
        )
        self.assertEqual(response.status_code, 200)
        item = Item.objects.get(kind=Item.KIND_FOUND)
        self.assertEqual(item.private_details.count(), 2)
        self.assertContains(response, item.item_code)


class LocationFreeformTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('finder9@lpu.in', password='pw12345')
        self.block = Location.objects.create(name='Block 9')
        self.client.login(email='finder9@lpu.in', password='pw12345')

    def _post_lost(self, **extra):
        data = {
            'title': 'Lost bottle', 'description': 'desc', 'colour': '', 'brand': '',
            'category': '', 'location': '', 'location_other': '', 'event_time': '2026-01-01T10:00',
        }
        data.update(extra)
        return self.client.post(reverse('report_lost'), data)

    def test_freeform_location_used_when_no_dropdown_pick(self):
        self._post_lost(location_other='Behind the cricket ground')
        item = Item.objects.get(title='Lost bottle')
        self.assertIsNone(item.location_id)
        self.assertEqual(item.location_other, 'Behind the cricket ground')
        self.assertEqual(item.location_display, 'Behind the cricket ground')

    def test_dropdown_choice_wins_over_freeform_text(self):
        self._post_lost(location=str(self.block.pk), location_other='Ignored freeform text')
        item = Item.objects.get(title='Lost bottle')
        self.assertEqual(item.location_id, self.block.pk)
        self.assertEqual(item.location_other, '')
        self.assertEqual(item.location_display, 'Block 9')

    def test_neither_location_given_displays_nothing(self):
        self._post_lost()
        item = Item.objects.get(title='Lost bottle')
        self.assertIsNone(item.location_display)


class PublicBoardFreeformSearchTest(TestCase):
    def setUp(self):
        self.reporter = User.objects.create_user('finder10@lpu.in', password='pw12345')

    def test_public_board_search_matches_freeform_location(self):
        Item.objects.create(
            kind=Item.KIND_FOUND, title='Found umbrella', location_other='Near the old banyan tree',
            event_time=timezone.now(), reporter=self.reporter,
        )
        response = self.client.get(reverse('public_board'), {'q': 'banyan tree'})
        self.assertContains(response, 'Found umbrella')


class ItemEditCloseTest(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user('owner@lpu.in', password='pw12345')
        self.other = User.objects.create_user('other@lpu.in', password='pw12345')
        self.lost_item = Item.objects.create(
            kind=Item.KIND_LOST, title='Lost keys', event_time=timezone.now(), reporter=self.owner,
        )

    def test_non_owner_cannot_edit(self):
        self.client.login(email='other@lpu.in', password='pw12345')
        response = self.client.get(reverse('item_edit', args=[self.lost_item.item_code]))
        self.assertEqual(response.status_code, 404)

    def test_owner_can_close_open_lost_report(self):
        self.client.login(email='owner@lpu.in', password='pw12345')
        response = self.client.post(reverse('item_close', args=[self.lost_item.item_code]))
        self.lost_item.refresh_from_db()
        self.assertEqual(self.lost_item.status, 'CLOSED')
        self.assertRedirects(response, reverse('item_detail', args=[self.lost_item.item_code]))

    def test_edit_blocked_once_claim_is_active(self):
        found_item = Item.objects.create(
            kind=Item.KIND_FOUND, title='Found keys', event_time=timezone.now(), reporter=self.other,
        )
        from claims.models import Claim
        Claim.objects.create(found_item=found_item, claimant=self.owner, status='SUBMITTED')
        # The found item's reporter is "other", not "owner" — edit the claimant's own report instead.
        self.client.login(email='other@lpu.in', password='pw12345')
        self.assertFalse(found_item.is_editable_by(self.other))
        response = self.client.get(reverse('item_edit', args=[found_item.item_code]))
        self.assertRedirects(response, reverse('item_detail', args=[found_item.item_code]))


class AgeItemsCommandTest(TestCase):
    """Phase 5.4: age_items moves expired, unclaimed found items to DISPOSAL_LIST and
    skips anything with an open claim; it also warns once, not repeatedly."""

    def setUp(self):
        from custody.models import CustodyRecord
        self.CustodyRecord = CustodyRecord
        self.finder = User.objects.create_user('finder3@lpu.in', password='pw12345')
        self.category = Category.objects.create(name='Bottles', retention_days=14)

    def _found_item_in_custody_since(self, days_ago):
        item = Item.objects.create(
            kind=Item.KIND_FOUND, title='Found bottle', category=self.category,
            event_time=timezone.now(), reporter=self.finder, status='IN_CUSTODY',
        )
        record = self.CustodyRecord.objects.create(item=item, to_holder='Security custody')
        self.CustodyRecord.objects.filter(pk=record.pk).update(
            created_at=timezone.now() - timezone.timedelta(days=days_ago)
        )
        return item

    def test_expired_unclaimed_item_moves_to_disposal_list(self):
        from django.core.management import call_command
        item = self._found_item_in_custody_since(days_ago=15)  # retention is 14 days
        call_command('age_items', stdout=io.StringIO())
        item.refresh_from_db()
        self.assertEqual(item.status, 'DISPOSAL_LIST')

    def test_item_with_open_claim_is_not_disposed(self):
        from django.core.management import call_command
        from claims.models import Claim
        item = self._found_item_in_custody_since(days_ago=15)
        claimant = User.objects.create_user('claimant3@lpu.in', password='pw12345')
        Claim.objects.create(found_item=item, claimant=claimant, status='SUBMITTED')

        call_command('age_items', stdout=io.StringIO())
        item.refresh_from_db()
        self.assertEqual(item.status, 'IN_CUSTODY')

    def test_warning_sent_once_before_expiry_not_twice(self):
        from django.core.management import call_command
        item = self._found_item_in_custody_since(days_ago=10)  # 4 days left of a 14-day retention
        call_command('age_items', stdout=io.StringIO())
        item.refresh_from_db()
        self.assertTrue(item.disposal_warning_sent)
        self.assertEqual(item.status, 'IN_CUSTODY')
        self.assertEqual(self.finder.notifications.count(), 1)

        call_command('age_items', stdout=io.StringIO())  # running it again the same day must not re-warn
        self.assertEqual(self.finder.notifications.count(), 1)


class DashboardMatchCountTest(TestCase):
    """Phase 7: the student dashboard shows how many live match suggestions each lost report has."""

    def test_dismissed_matches_are_not_counted(self):
        from matching.models import MatchSuggestion

        owner = User.objects.create_user('owner4@lpu.in', password='pw12345')
        finder = User.objects.create_user('finder6@lpu.in', password='pw12345')
        lost_item = Item.objects.create(kind=Item.KIND_LOST, title='Lost phone', event_time=timezone.now(), reporter=owner)
        found_a = Item.objects.create(kind=Item.KIND_FOUND, title='Found phone A', event_time=timezone.now(), reporter=finder)
        found_b = Item.objects.create(kind=Item.KIND_FOUND, title='Found phone B', event_time=timezone.now(), reporter=finder)
        MatchSuggestion.objects.create(lost_item=lost_item, found_item=found_a, score=0.8)
        MatchSuggestion.objects.create(lost_item=lost_item, found_item=found_b, score=0.7, dismissed=True)

        self.client.login(email='owner4@lpu.in', password='pw12345')
        response = self.client.get(reverse('dashboard'))
        dashboard_item = response.context['my_lost'].get(pk=lost_item.pk)
        self.assertEqual(dashboard_item.match_count, 1)


class ServePhotoTest(TestCase):
    """Phase 8.3: photos are streamed through a permission-checked Django view, not a raw
    media URL, so one stops being viewable the moment its item is handed over or disposed."""

    def setUp(self):
        self.finder = User.objects.create_user('finder7@lpu.in', password='pw12345')
        self.bystander = User.objects.create_user('bystander7@lpu.in', password='pw12345')
        self.item = Item.objects.create(
            kind=Item.KIND_FOUND, title='Found bag', event_time=timezone.now(),
            reporter=self.finder, status='REPORTED',
        )
        upload = SimpleUploadedFile('photo.jpg', _jpeg_with_gps_exif(), content_type='image/jpeg')
        self.photo = ItemPhoto.objects.create(item=self.item, image=process_photo(upload))

    def test_anonymous_visitor_can_view_a_publicly_listed_items_photo(self):
        response = self.client.get(reverse('item_photo', args=[self.photo.pk]))
        self.assertEqual(response.status_code, 200)

    def test_anonymous_visitor_cannot_view_a_handed_over_items_photo(self):
        self.item.status = 'HANDED_OVER'
        self.item.save(update_fields=['status'])
        response = self.client.get(reverse('item_photo', args=[self.photo.pk]))
        self.assertEqual(response.status_code, 404)

    def test_owner_can_still_view_it_after_handover(self):
        self.item.status = 'HANDED_OVER'
        self.item.save(update_fields=['status'])
        self.client.login(email='finder7@lpu.in', password='pw12345')
        response = self.client.get(reverse('item_photo', args=[self.photo.pk]))
        self.assertEqual(response.status_code, 200)

    def test_bystander_cannot_view_it_after_disposal(self):
        self.item.status = 'DISPOSED'
        self.item.save(update_fields=['status'])
        self.client.login(email='bystander7@lpu.in', password='pw12345')
        response = self.client.get(reverse('item_photo', args=[self.photo.pk]))
        self.assertEqual(response.status_code, 404)
