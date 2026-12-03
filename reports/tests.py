from datetime import timedelta

from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from catalog.models import Category
from claims.models import Claim
from custody.models import Handover
from items.models import Item

from .views import _median


class MedianTest(TestCase):
    def test_median_of_empty_list_is_zero(self):
        self.assertEqual(_median([]), 0.0)

    def test_median_of_odd_length_list(self):
        self.assertEqual(_median([3, 1, 2]), 2)

    def test_median_of_even_length_list_averages_the_middle_two(self):
        self.assertEqual(_median([1, 2, 3, 4]), 2.5)


class ReportsAccessTest(TestCase):
    def setUp(self):
        self.student = User.objects.create_user('student@lpu.in', password='pw12345')
        security_group, _ = Group.objects.get_or_create(name='Security')
        self.officer = User.objects.create_user('officer@lpu.in', password='pw12345')
        self.officer.groups.add(security_group)
        admin_group, _ = Group.objects.get_or_create(name='Administrator')
        self.admin = User.objects.create_user('admin@lpu.in', password='pw12345')
        self.admin.groups.add(admin_group)

    def test_student_cannot_view_reports(self):
        self.client.login(email='student@lpu.in', password='pw12345')
        response = self.client.get(reverse('reports:admin_reports'))
        self.assertEqual(response.status_code, 403)

    def test_security_sees_a_reduced_report(self):
        self.client.login(email='officer@lpu.in', password='pw12345')
        response = self.client.get(reverse('reports:admin_reports'))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Run ageing now')
        self.assertNotContains(response, 'Verification failure rate')

    def test_admin_sees_the_full_report(self):
        self.client.login(email='admin@lpu.in', password='pw12345')
        response = self.client.get(reverse('reports:admin_reports'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Run ageing now')
        self.assertContains(response, 'Verification failure rate')

    def test_security_cannot_run_ageing_or_download_csv(self):
        self.client.login(email='officer@lpu.in', password='pw12345')
        self.assertEqual(self.client.post(reverse('reports:run_ageing')).status_code, 403)
        self.assertEqual(self.client.get(reverse('reports:admin_reports_csv')).status_code, 403)


class ReportsMetricsTest(TestCase):
    def setUp(self):
        admin_group, _ = Group.objects.get_or_create(name='Administrator')
        self.admin = User.objects.create_user('admin2@lpu.in', password='pw12345')
        self.admin.groups.add(admin_group)
        self.client.login(email='admin2@lpu.in', password='pw12345')

        self.category = Category.objects.create(name='Bottles', retention_days=14)
        self.finder = User.objects.create_user('finder4@lpu.in', password='pw12345')
        self.claimant = User.objects.create_user('claimant4@lpu.in', password='pw12345')

    def _handed_over_item(self, reported_days_ago, returned_days_after_report):
        now = timezone.now()
        reported_at = now - timedelta(days=reported_days_ago)
        item = Item.objects.create(
            kind=Item.KIND_FOUND, title='Found bottle', category=self.category,
            event_time=now, reporter=self.finder, status='HANDED_OVER',
        )
        Item.objects.filter(pk=item.pk).update(created_at=reported_at)
        claim = Claim.objects.create(found_item=item, claimant=self.claimant, status='COMPLETED')
        handover = Handover.objects.create(claim=claim, completed_at=reported_at + timedelta(days=returned_days_after_report))
        return item, handover

    def test_return_rate_and_avg_median_days(self):
        self._handed_over_item(reported_days_ago=10, returned_days_after_report=2)
        self._handed_over_item(reported_days_ago=10, returned_days_after_report=4)
        response = self.client.get(reverse('reports:admin_reports'))
        metrics = response.context['metrics']
        self.assertEqual(metrics['found_total'], 2)
        self.assertEqual(metrics['handed_over'], 2)
        self.assertEqual(metrics['return_rate'], 100.0)
        self.assertEqual(metrics['avg_days'], 3.0)
        self.assertEqual(metrics['median_days'], 3.0)

    def test_date_range_filters_out_items_reported_before_the_range(self):
        self._handed_over_item(reported_days_ago=40, returned_days_after_report=1)  # outside range
        self._handed_over_item(reported_days_ago=2, returned_days_after_report=1)  # inside range
        start = (timezone.now() - timedelta(days=5)).date().isoformat()
        response = self.client.get(reverse('reports:admin_reports'), {'start': start})
        self.assertEqual(response.context['metrics']['found_total'], 1)

    def test_csv_export_per_table(self):
        self._handed_over_item(reported_days_ago=1, returned_days_after_report=1)
        response = self.client.get(reverse('reports:admin_reports_csv'), {'table': 'category'})
        self.assertEqual(response.status_code, 200)
        self.assertIn('by_category', response['Content-Disposition'])
        content = response.content.decode()
        self.assertIn('Bottles', content)
        self.assertNotIn('Return rate', content)

    def test_full_csv_export_includes_every_table(self):
        self._handed_over_item(reported_days_ago=1, returned_days_after_report=1)
        response = self.client.get(reverse('reports:admin_reports_csv'))
        content = response.content.decode()
        self.assertIn('Return rate (%)', content)
        self.assertIn('Bottles', content)
