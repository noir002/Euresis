from .models import ActivityLog


def log_action(actor, action, target_type='', target_id='', details=''):
    """Record one audit-trail entry. Never pass passwords, OTPs or verification answers."""
    return ActivityLog.objects.create(
        actor=actor, action=action,
        target_type=str(target_type), target_id=str(target_id),
        details=details,
    )
