from .models import ActivityLog


def log_activity(actor, action, target='', details=''):
    return ActivityLog.objects.create(actor=actor, action=action, target=str(target), details=details)
