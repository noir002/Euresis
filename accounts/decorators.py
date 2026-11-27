from django.contrib.auth.decorators import user_passes_test
from django.core.exceptions import PermissionDenied


def security_required(view_func):
    def check(user):
        if user.is_authenticated and user.is_security():
            return True
        raise PermissionDenied
    return user_passes_test(check)(view_func)


def admin_required(view_func):
    def check(user):
        if user.is_authenticated and user.is_administrator():
            return True
        raise PermissionDenied
    return user_passes_test(check)(view_func)
