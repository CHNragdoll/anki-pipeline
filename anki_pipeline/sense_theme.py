"""Shared contrast rules for native cards and previously compiled study pages."""
import re
from pathlib import Path

TEMPLATES = Path(__file__).with_name("templates")


def sense_theme_css() -> str:
    rules = (TEMPLATES / 'sense-dark.css').read_text(encoding='utf-8')

    def scoped(root):
        return re.sub(r'(^|, )(?=\.)', lambda match: match[0] + root + ' ', rules, flags=re.M)

    explicit = scoped(':is(.nightMode, .night_mode, html[data-study-theme="dark"])')
    system = scoped('html:not([data-study-theme="light"])')
    return explicit + '@media (prefers-color-scheme: dark) {\n' + system + '}\n'


def themed_model(model):
    """Project a vocabulary template without changing its stored source or note IDs."""
    fields = {f["name"] for f in model.get("flds", [])}
    if not {"Examples", "Definition", "Word"} <= fields:
        return model
    css = sense_theme_css()
    if css in model["css"]:
        return model
    return {**model, "css": model["css"] + "\n" + css,
            "mod": max(model["mod"] + 1, 1797054160)}
