from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    reg_no = models.CharField(max_length=30, blank=True)
    phone = models.CharField(max_length=20, blank=True)

    def is_security(self):
        return self.is_superuser or self.groups.filter(name='Security').exists()

    def is_administrator(self):
        return self.is_superuser or self.groups.filter(name='Administrator').exists()

    def __str__(self):
        return self.username
