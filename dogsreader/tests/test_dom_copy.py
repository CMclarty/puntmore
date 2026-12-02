"""dogsreader/dom.py is the Scraper's DOM (scraper/parsers/dom.py), copied: the code below the
two docstrings is the same, so a fix to one is made to both."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _code(path: Path) -> str:
    src = path.read_text()
    return src[src.index('"""', 3) + 3:]


def test_the_copy_is_the_scrapers_dom():
    assert _code(ROOT / "dogsreader" / "dom.py") == _code(ROOT / "scraper" / "parsers" / "dom.py")
