"""The star history chart of the README."""
from __future__ import annotations

import importlib.util
import unittest
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("star_history", ROOT / "docs" / "assets" / "star_history.py")
stars = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stars)

START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def fake(exact: bool):
    def get(path, accept=""):
        if path == "":
            return {"created_at": "2026-01-01T00:00:00Z", "stargazers_count": 3}
        if path.startswith("/stargazers?"):
            if not exact:
                raise urllib.error.URLError("no")
            return [{"starred_at": f"2026-01-01T0{h}:17:{h}5Z", "user": {"login": "somebody"}} for h in (3, 1, 2)]
        return [{"week": int(START.timestamp()), "total": 2, "days": [2, 0, 0, 0, 0, 0, 0]}]
    return get


class StarHistoryTests(unittest.TestCase):
    def test_each_star_is_a_point_and_no_name_is_kept(self):
        with mock.patch.object(stars, "get", fake(True)):
            points, count, now = stars.history([])
        self.assertEqual([n for _, n in points], [0, 1, 2, 3])
        self.assertTrue(all((t.minute, t.second) == (0, 0) for t, _ in points), "an exact time can lead to a person")
        svg = stars.chart([*points, (now, count)], count, now, stars.THEMES["light"])
        ET.fromstring(svg)
        self.assertIn("3 stars", svg)
        self.assertNotIn("somebody", svg)

    def test_without_exact_times_earlier_points_stay(self):
        earlier = [(START + timedelta(hours=1), 2)]
        with mock.patch.object(stars, "get", fake(False)):
            points, _, _ = stars.history(earlier)
            again, _, _ = stars.history(points[1:])
        self.assertEqual([n for _, n in points], [0, 2, 3])
        self.assertEqual(again, points, "an hour without new stars changes nothing")

    def test_long_and_empty_histories_draw(self):
        for days, count in ((0.1, 0), (2, 7), (40, 1234), (900, 25000)):
            end = START + timedelta(days=days)
            ET.fromstring(stars.chart([(START, 0), (end, count)], count, end, stars.THEMES["dark"]))
            step, top = stars.nice(count)
            self.assertGreaterEqual(top, count)
            self.assertLessEqual(top // step, 6)

    def test_the_readme_shows_it(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("/stars/stars-light.svg", readme)
        self.assertIn("/stars/stars-dark.svg", readme)
        self.assertNotIn("/stargazers", readme)


if __name__ == "__main__":
    unittest.main()
