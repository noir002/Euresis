"""Role-check helpers shared by function-based and class-based views.

Every Security/Admin page must check the role on the server — hiding a nav
link is never enough. Each helper also distinguishes *why* access was denied:
an anonymous visitor is redirected to login (302), while a logged-in user of
the wrong role gets a 403 — a view only needs one of these, no separate
@login_required stacked on top, to get both cases right.
"""

from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.contrib.auth.mixins import UserPassesTestMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect


def security_required(view_func):
    """Function-view decorator: login-redirects an anonymous visitor, 403s anyone logged
    in who isn't Security (or a superuser)."""
    def check(user):
        if not user.is_authenticated:
            return False
        if user.is_security():
            return True
        raise PermissionDenied
    return user_passes_test(check)(view_func)


def admin_required(view_func):
    """Function-view decorator: login-redirects an anonymous visitor, 403s anyone logged
    in who isn't an Administrator (or a superuser)."""
    def check(user):
        if not user.is_authenticated:
            return False
        if user.is_admin_role():
            return True
        raise PermissionDenied
    return user_passes_test(check)(view_func)


def security_or_admin_required(view_func):
    """Function-view decorator: login-redirects an anonymous visitor, 403s anyone logged
    in who is neither Security nor an Administrator."""
    def check(user):
        if not user.is_authenticated:
            return False
        if user.is_security() or user.is_admin_role():
            return True
        raise PermissionDenied
    return user_passes_test(check)(view_func)


def verified_account_required(view_func):
    """Function-view decorator for report/claim actions: must stack *under* @login_required
    (it assumes request.user is already authenticated). Blocks a self-registered account
    until its phone is verified and an Administrator has approved it — see accounts/models.py
    for why every other way of creating a User already starts verified+approved, so this
    only ever actually gates someone who came through the public registration form."""
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.phone_verified:
            messages.error(request, 'Please verify your phone number before continuing.')
            return redirect('accounts:verify_phone')
        if not request.user.is_approved_member():
            messages.error(request, 'Your account is still awaiting administrator approval.')
            return redirect('accounts:pending_approval')
        return view_func(request, *args, **kwargs)
    return wrapper


class SecurityRequiredMixin(UserPassesTestMixin):
    """Class-view mixin: login-redirects an anonymous visitor, 403s anyone logged in who
    isn't Security (or a superuser). Relies on AccessMixin's own default
    handle_no_permission (raise_exception left unset) to make that split —
    it already raises for any authenticated failure and only redirects when anonymous."""

    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.is_security()


class AdminRequiredMixin(UserPassesTestMixin):
    """Class-view mixin: login-redirects an anonymous visitor, 403s anyone logged in who
    isn't an Administrator (or a superuser). See SecurityRequiredMixin for why
    raise_exception is deliberately left unset."""

    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.is_admin_role()
