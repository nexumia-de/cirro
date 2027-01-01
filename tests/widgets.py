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


def menu_entries(model):
    """[(label, action)] of a menu model."""

    def value(position, name):
        return model.get_item_attribute_value(position, name, None).get_string()

    return [(value(i, "label"), value(i, "action")) for i in range(model.get_n_items())]
