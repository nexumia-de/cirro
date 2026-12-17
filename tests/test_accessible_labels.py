"""Every icon-only button has an accessible label besides its tooltip
(issue #131). Checked in the source: a `Gtk.Button` or `Gtk.MenuButton`
created with `icon_name` and without `label` must get
`update_property([Gtk.AccessibleProperty.LABEL], ...)` in the same
module (a button created inline: on a call result in the same function, such
as `marker.get_child()`)."""

import ast
from pathlib import Path

CIRRO = Path(__file__).parent.parent / "cirro"
BUTTONS = {"Button", "MenuButton", "ToggleButton"}


def target_name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{target_name(node.value)}.{node.attr}"
    return None


def is_icon_button(call):
    func = call.func
    if not (isinstance(func, ast.Attribute) and func.attr in BUTTONS):
        return False
    keywords = {k.arg for k in call.keywords}
    return "icon_name" in keywords and "label" not in keywords and "child" not in keywords


def labelled(function):
    names = set()
    for node in ast.walk(function):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "update_property"
            and "AccessibleProperty.LABEL" in ast.unparse(node.args[0])
        ):
            names.add(target_name(node.func.value))
    return names


def unlabelled():
    missing = []
    for path in sorted(CIRRO.rglob("*.py")):
        tree = ast.parse(path.read_text())
        module_names = labelled(tree)
        for function in ast.walk(tree):
            if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            names = labelled(function)
            for node in ast.walk(function):
                if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Call):
                    if isinstance(node, ast.Call) and is_icon_button(node):
                        # Created inline, never assigned: cannot be labelled.
                        parent_assigned = any(
                            isinstance(a, ast.Assign) and a.value is node
                            for a in ast.walk(function)
                        )
                        if not parent_assigned and None not in names:
                            missing.append(f"{path.name}:{node.lineno}")
                    continue
                if is_icon_button(node.value):
                    name = target_name(node.targets[0])
                    if name not in module_names:
                        missing.append(f"{path.name}:{node.lineno} {name}")
    return missing


def test_icon_only_buttons_have_accessible_labels():
    assert unlabelled() == []
