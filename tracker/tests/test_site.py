import copy
import re
import xml.etree.ElementTree as ET

import pytest
import yaml

from ble_tracker.site import SiteError, load_site, parse_site
from conftest import TRACKER

SAMPLE = TRACKER / "sample" / "site.yaml"


def raw():
    return yaml.safe_load(SAMPLE.read_text())


def test_sample_loads():
    site = load_site(SAMPLE)
    assert [r.type for r in site.radios.values()].count("mast") == 1
    assert site.radio_position("mast1") == pytest.approx((6.0, 4.5, 3.0))
    assert site.areas["floor1"].contains(6, 4) and not site.areas["floor1"].contains(16, 4)
    assert site.areas["ground"].contains(100, 100)


def test_drawing_agrees_with_the_file():
    site = load_site(SAMPLE)
    root = ET.parse(SAMPLE.parent / site.map["file"]).getroot()
    circles = {c.get("id"): c for c in root.iter("{http://www.w3.org/2000/svg}circle")}
    assert set(circles) == set(site.radios)
    upm, (u, v) = site.map["units_per_metre"], site.map["origin"]
    for name, c in circles.items():
        x, y, _ = site.radio_position(name)
        assert (float(c.get("cx")), float(c.get("cy"))) == pytest.approx((u + x * upm, v - y * upm), abs=1)


def test_documented_examples_load():
    doc = (TRACKER.parent / "docs" / "site_file.md").read_text()
    parse_site(yaml.safe_load(re.findall(r"```yaml\n(.*?)```", doc, re.S)[0]))


def test_units_flip_and_scale():
    data = raw()
    data["units"] = {"x": 0.5, "y": -0.5}
    assert parse_site(data).ground(2, 4) == (1.0, -2.0)


def test_compass():
    site = load_site(SAMPLE)
    assert site.compass(0, 1) == 0 and site.compass(1, 0) == 90


@pytest.mark.parametrize("change, message", [
    (lambda d: d.update(version=2), "version"),
    (lambda d: d.update(layers=[1]), "unknown layers"),
    (lambda d: d["radios"][0].pop("area"), "missing area"),
    (lambda d: d["radios"][0].update(area="attic"), "no area"),
    (lambda d: d["radios"][1].update(heading=10), "only a mast"),
    (lambda d: d["radios"][1].update(name="mast1"), "twice"),
    (lambda d: d["radios"][1].update(name="a/b"), "a name is"),
    (lambda d: d["radios"][1].update(x="3"), "expected a number"),
    (lambda d: d["areas"][1].update(outline=[[0, 0], [1, 1]]), "at least 3"),
    (lambda d: d.update(units={"x": 0}), "must not be 0"),
    (lambda d: d.update(origin={"lat": 1.0}), "both lat and lon"),
])
def test_rejected(change, message):
    data = copy.deepcopy(raw())
    change(data)
    with pytest.raises(SiteError, match=message):
        parse_site(data)
