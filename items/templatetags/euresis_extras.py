from django import template

register = template.Library()

STATUS_COLORS = {
    'REPORTED': 'bg-slate-200 text-slate-700',
    'IN_CUSTODY': 'bg-amber-200 text-amber-800',
    'CLAIM_PENDING': 'bg-blue-200 text-blue-800',
    'HANDED_OVER': 'bg-emerald-200 text-emerald-800',
    'DISPOSAL_LIST': 'bg-amber-200 text-amber-800',
    'DISPOSED': 'bg-red-200 text-red-800',
    'OPEN': 'bg-slate-200 text-slate-700',
    'MATCHED': 'bg-blue-200 text-blue-800',
    'RESOLVED': 'bg-emerald-200 text-emerald-800',
    'CLOSED': 'bg-red-200 text-red-800',
    'SUBMITTED': 'bg-slate-200 text-slate-700',
    'PASSED': 'bg-blue-200 text-blue-800',
    'FAILED': 'bg-red-200 text-red-800',
    'LOCKED': 'bg-red-200 text-red-800',
    'APPROVED': 'bg-emerald-200 text-emerald-800',
    'REJECTED': 'bg-red-200 text-red-800',
    'COMPLETED': 'bg-emerald-200 text-emerald-800',
    'WITHDRAWN': 'bg-slate-200 text-slate-700',
}


@register.filter
def status_badge(status):
    return STATUS_COLORS.get(status, 'bg-slate-200 text-slate-700')


@register.filter
def editable_by(item, user):
    return item.is_editable_by(user)


@register.filter
def closeable_by(item, user):
    return item.is_closeable_by(user)


@register.filter
def get_item(dictionary, key):
    """Looks up `key` in a dict/QueryDict — lets a template read `request.POST["question_" + i]`
    for a dynamic, loop-generated field name, which the dot-lookup syntax can't do."""
    return dictionary.get(key, '')
