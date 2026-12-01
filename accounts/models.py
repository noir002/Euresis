from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    """Creates users keyed by email instead of username."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError('Users must have an email address.')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', False)
        extra_fields.setdefault('is_superuser', False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    """Campus account. Login is by email, not username (no username field)."""

    username = None
    first_name = None
    last_name = None
    email = models.EmailField('email address', unique=True)
    full_name = models.CharField(max_length=150, blank=True)
    reg_no = models.CharField('registration / employee no.', max_length=30, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    privacy_accepted_at = models.DateTimeField(null=True, blank=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    objects = UserManager()

    def is_security(self):
        return self.is_superuser or self.groups.filter(name='Security').exists()

    def is_admin_role(self):
        return self.is_superuser or self.groups.filter(name='Administrator').exists()

    def get_full_name(self):
        return self.full_name or self.email

    def get_short_name(self):
        return self.full_name.split(' ')[0] if self.full_name else self.email

    def accept_privacy_notice(self):
        self.privacy_accepted_at = timezone.now()

    def anonymise(self):
        """Scrub personal identifiers on account deletion while keeping claims/handovers intact."""
        self.full_name = ''
        self.reg_no = ''
        self.phone = ''
        self.email = f'deleted-user-{self.pk}@euresis.invalid'
        self.is_active = False
        self.set_unusable_password()

    def __str__(self):
        return self.full_name or self.email
