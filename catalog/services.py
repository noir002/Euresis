def grouped_choices(model):
    """Builds Django choices grouped by parent, e.g. for a <select> with <optgroup>s.

    Top-level entries with children become a group; top-level entries with no children
    are listed ungrouped. Only active rows are offered.
    """
    choices = []
    for parent in model.objects.filter(parent__isnull=True, is_active=True).order_by('name'):
        children = list(parent.children.filter(is_active=True).order_by('name'))
        if children:
            choices.append((parent.name, [(str(c.pk), c.name) for c in children]))
        else:
            choices.append((str(parent.pk), parent.name))
    return choices
