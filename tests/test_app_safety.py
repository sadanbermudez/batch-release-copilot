"""The App must show model text as escaped plain text. Markdown-capable Streamlit calls take literals only."""
import ast
from pathlib import Path

from brc.agent.render import draft_fields, safe_text

APP = Path(__file__).resolve().parents[1] / "app" / "app.py"
MD_CALLS = {"markdown", "write", "caption", "info", "warning", "error", "success", "header", "subheader", "expander",
            "title", "toast", "metric"}


def test_app_markdown_calls_take_only_string_literals():
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    bad = []
    for n in ast.walk(tree):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in MD_CALLS
                and isinstance(n.func.value, ast.Name) and n.func.value.id == "st" and n.args
                and not (isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str))):
            bad.append((n.lineno, n.func.attr))
    assert not bad, f"dynamic text reaches a Markdown-rendering call: {bad}"


def test_app_has_no_html_or_unsafe_flags():
    assert "unsafe_allow_html" not in APP.read_text(encoding="utf-8")


def test_safe_text_defangs_links_images_and_controls():
    t = safe_text("![x](https://evil.example/c?d=1) see http://a.b and javascript:alert(1)\u202e\x00")
    assert "https://" not in t and "http://" not in t and "javascript:" not in t
    assert "\u202e" not in t and "\x00" not in t


def test_draft_fields_show_every_field_and_survive_garbage():
    f = dict(draft_fields('{"a": "x", "impact_assessment": "y", "proposed_capa": ["z"], "citations": []}'))
    assert set(f) == {"a", "impact_assessment", "proposed_capa", "citations"}
    assert draft_fields("not json")[0][1] == "not json"
