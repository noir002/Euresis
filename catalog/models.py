from django.db import models


class Category(models.Model):
    name = models.CharField(max_length=100)
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL, related_name='children')
    retention_days = models.PositiveIntegerField(default=30)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name_plural = 'categories'
        ordering = ['name']
        constraints = [
            # NULL != NULL in SQL, so a plain (name, parent) constraint would let two top-level
            # categories share a name. Split it into a top-level case and a nested case.
            models.UniqueConstraint(fields=['name'], condition=models.Q(parent__isnull=True),
                                     name='unique_category_name_top_level'),
            models.UniqueConstraint(fields=['name', 'parent'], condition=models.Q(parent__isnull=False),
                                     name='unique_category_name_per_parent'),
        ]

    def delete(self, *args, **kwargs):
        """Block deleting a category still in use — deactivate instead."""
        if self.items.exists() or self.children.exists():
            self.is_active = False
            self.save(update_fields=['is_active'])
        else:
            super().delete(*args, **kwargs)

    def __str__(self):
        return self.name


class Location(models.Model):
    KIND_CHOICES = [
        ('BLOCK', 'Block'),
        ('HOSTEL', 'Hostel'),
        ('AREA', 'Area'),
        ('ROOM', 'Room'),
    ]

    name = models.CharField(max_length=100)
    kind = models.CharField(max_length=10, choices=KIND_CHOICES, default='AREA')
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL, related_name='children')
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(fields=['name'], condition=models.Q(parent__isnull=True),
                                     name='unique_location_name_top_level'),
            models.UniqueConstraint(fields=['name', 'parent'], condition=models.Q(parent__isnull=False),
                                     name='unique_location_name_per_parent'),
        ]

    def delete(self, *args, **kwargs):
        """Block deleting a location still in use — deactivate instead."""
        if self.items.exists() or self.children.exists():
            self.is_active = False
            self.save(update_fields=['is_active'])
        else:
            super().delete(*args, **kwargs)

    def __str__(self):
        return self.name
