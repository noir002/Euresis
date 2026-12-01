import json
from pathlib import Path

from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from catalog.models import Category, Location
from items.models import Item

from .models import MatchSuggestion
from .services import rematch_all, run_matching_for

FIXTURE_PATH = Path(__file__).parent / 'fixtures' / 'eval_pairs.json'


class MatchingFormulaTest(TestCase):
    """Unit tests for the individual scoring factors, independent of the eval fixture."""

    def setUp(self):
        self.user = User.objects.create_user('reporter@lpu.in', password='pw12345')
        self.electronics = Category.objects.create(name='Electronics')
        self.phone = Category.objects.create(name='Phone', parent=self.electronics)
        self.laptop = Category.objects.create(name='Laptop', parent=self.electronics)
        self.block32 = Location.objects.create(name='Block 32')
        self.room101 = Location.objects.create(name='Room 101', parent=self.block32)
        self.library = Location.objects.create(name='Library')

    def _item(self, kind, **kwargs):
        defaults = dict(kind=kind, title='Item', description='', event_time=timezone.now(), reporter=self.user)
        defaults.update(kwargs)
        return Item.objects.create(**defaults)

    def test_same_category_scores_higher_than_different_category(self):
        from .services import compute_match_score

        now = timezone.now()
        lost = self._item(Item.KIND_LOST, category=self.phone, location=self.library, event_time=now)
        found_same = self._item(Item.KIND_FOUND, category=self.phone, location=self.library, event_time=now)
        found_other = self._item(Item.KIND_FOUND, category=self.laptop, location=self.library, event_time=now)

        score_same, _ = compute_match_score(lost, found_same)
        score_other, _ = compute_match_score(lost, found_other)
        self.assertGreater(score_same, score_other)

    def test_found_before_lost_scores_zero_time_factor(self):
        from .services import compute_match_score

        now = timezone.now()
        lost = self._item(Item.KIND_LOST, event_time=now)
        found = self._item(Item.KIND_FOUND, event_time=now - timezone.timedelta(days=1))
        _, breakdown = compute_match_score(lost, found)
        self.assertEqual(breakdown['time'], 0.0)

    def test_same_parent_category_scores_half(self):
        from .services import compute_match_score

        now = timezone.now()
        lost = self._item(Item.KIND_LOST, category=self.phone, event_time=now)
        found = self._item(Item.KIND_FOUND, category=self.laptop, event_time=now)
        _, breakdown = compute_match_score(lost, found)
        self.assertEqual(breakdown['category'], 0.5)

    def test_run_matching_for_creates_suggestion_and_marks_lost_matched(self):
        now = timezone.now()
        lost = self._item(Item.KIND_LOST, title='Black wallet', description='leather wallet',
                           category=self.phone, location=self.library, event_time=now, colour='Black')
        found = self._item(Item.KIND_FOUND, title='Black wallet', description='leather wallet found',
                            category=self.phone, location=self.library, event_time=now, colour='Black')
        run_matching_for(found)
        lost.refresh_from_db()
        self.assertTrue(MatchSuggestion.objects.filter(lost_item=lost, found_item=found).exists())
        self.assertEqual(lost.status, 'MATCHED')


class MatchingAccuracyTest(TestCase):
    """Phase 3.4: suggestions must exist for >= 70% of the eval fixture's matching pairs."""

    RECALL_THRESHOLD = 0.70

    def setUp(self):
        with open(FIXTURE_PATH) as f:
            self.fixture = json.load(f)
        self.user = User.objects.create_user('evaluser@lpu.in', password='pw12345')
        self._categories = {}
        self._locations = {}

    def _category(self, name):
        if name not in self._categories:
            self._categories[name] = Category.objects.create(name=name)
        return self._categories[name]

    def _location(self, name):
        if name not in self._locations:
            self._locations[name] = Location.objects.create(name=name)
        return self._locations[name]

    def _make_item(self, kind, spec):
        now = timezone.now()
        return Item.objects.create(
            kind=kind, title=spec['title'], description=spec['description'],
            colour=spec.get('colour', ''), brand=spec.get('brand', ''),
            category=self._category(spec['category']), location=self._location(spec['location']),
            event_time=now - timezone.timedelta(days=spec['days_ago']),
            reporter=self.user,
        )

    def test_recall_at_least_70_percent_on_eval_fixture(self):
        lost_items = []
        found_items = []
        for pair in self.fixture['pairs']:
            lost_items.append(self._make_item(Item.KIND_LOST, pair['lost']))
            found_items.append(self._make_item(Item.KIND_FOUND, pair['found']))

        for noise in self.fixture['noise']:
            kind = Item.KIND_LOST if noise['kind'] == 'LOST' else Item.KIND_FOUND
            self._make_item(kind, noise)

        rematch_all()

        matched_pairs = sum(
            1 for lost, found in zip(lost_items, found_items)
            if MatchSuggestion.objects.filter(lost_item=lost, found_item=found).exists()
        )
        recall = matched_pairs / len(lost_items)
        self.assertGreaterEqual(
            recall, self.RECALL_THRESHOLD,
            f'Recall was {recall:.0%} ({matched_pairs}/{len(lost_items)}), need >= {self.RECALL_THRESHOLD:.0%}',
        )
