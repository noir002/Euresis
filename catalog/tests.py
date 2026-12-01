from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import Category, Location


class CatalogConstraintTest(TestCase):
    def test_duplicate_category_name_under_same_parent_rejected(self):
        Category.objects.create(name='Phone')
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Category.objects.create(name='Phone')

    def test_same_name_allowed_under_different_parents(self):
        electronics = Category.objects.create(name='Electronics')
        documents = Category.objects.create(name='Documents')
        Category.objects.create(name='Charger', parent=electronics)
        # Same leaf name under a different parent is fine — parent disambiguates it.
        Category.objects.create(name='Charger', parent=documents)
        self.assertEqual(Category.objects.filter(name='Charger').count(), 2)

    def test_deleting_category_in_use_deactivates_instead(self):
        from items.models import Item
        from django.contrib.auth import get_user_model

        category = Category.objects.create(name='Keys')
        user = get_user_model().objects.create_user(email='finder@lpu.in', password='pw12345')
        Item.objects.create(kind=Item.KIND_FOUND, title='Found keys', category=category,
                             event_time='2026-01-01T00:00:00Z', reporter=user)

        category.delete()
        category.refresh_from_db()
        self.assertFalse(category.is_active)
        self.assertTrue(Category.objects.filter(pk=category.pk).exists())

    def test_duplicate_location_name_under_same_parent_rejected(self):
        Location.objects.create(name='Block 32')
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Location.objects.create(name='Block 32')
