"""The Help page is a copy of docs/, kept inside this folder because Home Assistant builds from it alone."""
import importlib.util
import re
from pathlib import Path

import pytest

from ble_tracker.web import PAGE

MAKER = Path(__file__).parents[2] / "docs" / "make_app_help.py"


@pytest.mark.skipif(not MAKER.exists(), reason="needs the whole repository")
def test_help_is_up_to_date():
    spec = importlib.util.spec_from_file_location("make_app_help", MAKER)
    maker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(maker)
    assert (PAGE / "help.html").read_text() == maker.page(), "run docs/make_app_help.py"


def test_links_stay_on_the_page():
    text = (PAGE / "help.html").read_text()
    anchors = set(re.findall(r'id="([^"]+)"', text))
    for href in re.findall(r'<a href="([^"]+)"', text):
        assert href == "./" or href[1:] in anchors and href[0] == "#", href
