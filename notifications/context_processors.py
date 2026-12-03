def unread_count(request):
    """Adds `unread_notifications_count` to every template context, for the navbar bell."""
    if request.user.is_authenticated:
        return {'unread_notifications_count': request.user.notifications.filter(is_read=False).count()}
    return {}
