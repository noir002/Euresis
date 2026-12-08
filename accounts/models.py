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

    APPROVAL_PENDING = 'PENDING'
    APPROVAL_APPROVED = 'APPROVED'
    APPROVAL_REJECTED = 'REJECTED'
    APPROVAL_CHOICES = [
        (APPROVAL_PENDING, 'Pending review'),
        (APPROVAL_APPROVED, 'Approved'),
        (APPROVAL_REJECTED, 'Rejected'),
    ]
    MAX_PHONE_OTP_ATTEMPTS = 3

    username = None
    first_name = None
    last_name = None
    email = models.EmailField('email address', unique=True)
    full_name = models.CharField(max_length=150, blank=True)
    reg_no = models.CharField('registration / employee no.', max_length=30, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    privacy_accepted_at = models.DateTimeField(null=True, blank=True)

    # Both default to "already done" — only the public /accounts/register/ flow ever sets
    # these to False/PENDING. That keeps every other way of creating a User (seed_demo,
    # createsuperuser, Django admin, and every test fixture's create_user() call) working
    # exactly as before, since none of those are a stranger claiming to be a campus member.
    approval_status = models.CharField(max_length=10, choices=APPROVAL_CHOICES, default=APPROVAL_APPROVED)
    phone_verified = models.BooleanField(default=True)
    phone_otp_hash = models.CharField(max_length=128, blank=True)
    phone_otp_expiry = models.DateTimeField(null=True, blank=True)
    phone_otp_attempts = models.PositiveIntegerField(default=0)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    objects = UserManager()

    def phone_otp_locked(self):
        return self.phone_otp_attempts >= self.MAX_PHONE_OTP_ATTEMPTS

    def is_pending_approval(self):
        return self.approval_status == self.APPROVAL_PENDING

    def is_approved_member(self):
        return self.approval_status == self.APPROVAL_APPROVED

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
