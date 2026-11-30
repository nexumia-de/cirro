"""Helpers for tests that look into a widget tree."""


def descendants(widget, kind):
    """All widgets of type `kind` below `widget`, in order."""
    found = []
    child = widget.get_first_child()
    while child:
        if isinstance(child, kind):
            found.append(child)
        found.extend(descendants(child, kind))
        child = child.get_next_sibling()
    return found
