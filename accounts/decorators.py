"""Role-check helpers shared by function-based and class-based views.

Every Security/Admin page must check the role on the server — hiding a nav
link is never enough.
"""

from django.contrib.auth.decorators import user_passes_test
from django.contrib.auth.mixins import UserPassesTestMixin
from django.core.exceptions import PermissionDenied


def security_required(view_func):
    """Function-view decorator: 403s anyone who isn't Security (or a superuser)."""
    def check(user):
        if user.is_authenticated and user.is_security():
            return True
        raise PermissionDenied
    return user_passes_test(check)(view_func)


def admin_required(view_func):
    """Function-view decorator: 403s anyone who isn't an Administrator (or a superuser)."""
    def check(user):
        if user.is_authenticated and user.is_admin_role():
            return True
        raise PermissionDenied
    return user_passes_test(check)(view_func)


def security_or_admin_required(view_func):
    """Function-view decorator: 403s anyone who is neither Security nor an Administrator."""
    def check(user):
        if user.is_authenticated and (user.is_security() or user.is_admin_role()):
            return True
        raise PermissionDenied
    return user_passes_test(check)(view_func)


class SecurityRequiredMixin(UserPassesTestMixin):
    """Class-view mixin: 403s anyone who isn't Security (or a superuser)."""
    raise_exception = True

    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.is_security()


class AdminRequiredMixin(UserPassesTestMixin):
    """Class-view mixin: 403s anyone who isn't an Administrator (or a superuser)."""
    raise_exception = True

    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.is_admin_role()
