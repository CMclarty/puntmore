"""Nothing in the reader can place a bet: it has no code path that clicks a price or types a stake.

Read from the source itself: every call that acts on a page (a click, a fill, a key, the
mouse) is listed, and the only ones allowed are the sign-in's two fills and its one click, on
the sign-in form's own fields and button. Nothing names a price cell, the betslip or a stake
anywhere but the parser that reads prices.
"""
from __future__ import annotations

import ast
from pathlib import Path

from dogsreader import pages, signin

PKG = Path(pages.__file__).resolve().parent
MODULES = sorted(p for p in PKG.glob("*.py"))
ACTS = {"click", "dblclick", "tap", "dispatch_event", "press", "press_sequentially", "type", "fill",
        "check", "uncheck", "set_checked", "select_option", "set_input_files", "hover", "focus",
        "drag_to", "drag_and_drop", "select_text"}
PRICE_WORDS = ("bet-buttons", "back-cell", "lay-cell", "price-button", "betslip", "addbet", "back all",
               "lay all", "stake", "place bet", "placebets", "multiples")


def _calls(path: Path):
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            yield node
        if isinstance(node, ast.Attribute) and node.attr in ("mouse", "keyboard", "touchscreen"):
            raise AssertionError(f"{path.name} uses the page's {node.attr}")


def test_the_only_page_actions_are_the_sign_ins_two_fills_and_one_click():
    acts = []
    for path in MODULES:
        for call in _calls(path):
            if call.func.attr in ACTS:
                target = call.func.value
                acts.append((path.name, call.func.attr, target.id if isinstance(target, ast.Name) else "?"))
    assert sorted(acts) == [("signin.py", "click", "button"), ("signin.py", "fill", "password"),
                            ("signin.py", "fill", "user")]


def test_the_sign_ins_click_is_on_the_log_in_button_only():
    src = (PKG / "signin.py").read_text()
    assert "button = page.locator(pages.SUBMIT_BUTTON).first" in src
    assert "user = page.locator(pages.USER_FIELD).first" in src
    assert "password = page.locator(pages.PASSWORD_FIELD).first" in src
    assert pages.SUBMIT_BUTTON == "input#ssc-lis"
    assert (pages.USER_FIELD, pages.PASSWORD_FIELD) == ("input#ssc-liu", "input#ssc-lipw")


def _strings(path: Path) -> list[str]:
    """Every string in the module's code (its docstrings left out: they describe, they act on nothing)."""
    tree = ast.parse(path.read_text())
    docs = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                docs.add(id(first.value))
    return [n.value.lower() for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs]


def test_no_module_but_the_parser_names_a_price_cell_or_the_betslip():
    for path in MODULES:
        if path.name == "pages.py":
            continue
        for text in _strings(path):
            for word in PRICE_WORDS:
                assert word not in text, (path.name, word, text[:80])


def test_the_parser_only_reads():
    src = (PKG / "pages.py").read_text()
    assert ".locator(" not in src and ".click(" not in src and ".goto(" not in src


def test_the_reader_uses_only_the_scrapers_launch_its_challenge_check_and_its_screenshot():
    """It imports the Scraper's browser module for its launch options, its challenge check and
    its time-limited screenshot (OBSERVE mode's saves); never its clicks, its consent banner or
    its scrolling."""
    used = set()
    for path in MODULES:
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "browser":
                used.add(node.attr)
    assert used == {"launch_options", "blocked", "screenshot"}


def test_the_page_extract_clicks_nothing():
    assert "click" not in pages.EXTRACT_JS.lower()
    assert signin.MAX_SIGNINS == 3 and signin.WINDOW_H == 6
