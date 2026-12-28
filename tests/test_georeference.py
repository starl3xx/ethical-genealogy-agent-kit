"""ui/overlays/georeference.py: the fit, its honest error, and the picture."""

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

OVERLAYS = Path(__file__).resolve().parent.parent / "ui/overlays"
spec = importlib.util.spec_from_file_location("georeference", OVERLAYS / "georeference.py")
geo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(geo)

try:
    from PIL import Image
except ImportError:
    Image = None


def towns(bend=0.0, places=((0, 0), (4, 0), (8, 0), (0, 3), (4, 3), (8, 3), (0, 6), (4, 6), (8, 6), (2, 1), (6, 5), (2, 5))):
    """Invented towns on an invented sheet: 100 pixels for one degree, and a bend."""
    return [{"name": f"Town {i}", "lon": lon, "lat": lat, "at": [100 * lon + bend * lon * lon, 700 + 100 * geo.to_y(lat) + bend * lon * lat]} for i, (lon, lat) in enumerate(places)]


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = geo.main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


class GeoreferenceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def sheet(self, **more):
        path = self.folder / "test.points.json"
        path.write_text(json.dumps({"id": "test", "title": "Test", "year": "1800", "credit": "Nobody", "bounds": [1, 1, 7, 5], "width": 600, "points": towns(), **more}), encoding="utf-8")
        return path

    def test_a_flat_sheet_needs_no_bend_and_a_bent_sheet_gets_one(self):
        self.assertEqual(geo.choose(towns())[0], 1)
        degree, tried = geo.choose(towns(bend=2))
        self.assertEqual(degree, 2)
        self.assertGreater(tried[1], 1)
        x, y = geo.Fit(towns(bend=2), 2)(5, geo.to_y(2.5))
        self.assertAlmostEqual(x, 550, delta=.2)
        self.assertAlmostEqual(y, 700 + 100 * geo.to_y(2.5) + 25, delta=.2)

    def test_the_error_is_in_kilometers_and_names_the_wrong_town(self):
        points = towns()
        points[4]["at"][0] += 50  # half a degree at 3 degrees north: about 56 km
        self.assertAlmostEqual(geo.judge(points, 1)[4], 55.6, delta=1)
        code, out, _ = run(self.sheet(points=points), "--check")
        self.assertEqual(code, 0)
        self.assertRegex(out.splitlines()[1], r"Town 4 .*look at this town again")

    def test_a_map_of_a_few_streets_tells_its_error_in_meters(self):
        code, out, _ = run(OVERLAYS.parent / "scans/pictures/springfield-1890.points.json", "--check")
        self.assertEqual(code, 0)
        self.assertRegex(out.splitlines()[-1], r"Typical error 1 m, largest 2 m\.")
        self.assertNotIn("look at this town again", out)
        self.assertEqual([geo.tidy(km) for km in (5.349, .00112)], [5.3, .001])

    def test_useless_input_is_refused_with_a_reason(self):
        line = towns(places=[(i, 0) for i in range(6)])
        for more, words in (({"points": line}, "close to one line"), ({"points": towns()[:3]}, "at least 4"), ({"bounds": [7, 1, 1, 5]}, "bounds"), ({"cut": [[30, 20]]}, "cut")):
            code, _, err = run(self.sheet(**more), "--check")
            self.assertEqual(code, 1)
            self.assertIn(words, err)

    def test_towns_in_three_rows_still_give_a_flat_fit(self):
        rows = towns(places=[(lon, lat) for lon in (0, 2, 5, 8) for lat in (0, 3, 6)])
        degree, tried = geo.choose(rows)
        self.assertEqual((degree, 3 in tried), (1, False))

    def test_mistakes_get_a_sentence_and_not_a_traceback(self):
        code, _, err = run(self.sheet(points=[{**p, "at": [0, 0]} for p in towns()]), "--check")
        self.assertEqual(code, 1)
        self.assertIn("same spot", err)
        own = self.folder / "test.json"
        own.write_text(self.sheet().read_text(encoding="utf-8"), encoding="utf-8")
        before = own.read_bytes()
        code, _, err = run(own, "--scan", self.folder / "scan.png")
        self.assertEqual((code, own.read_bytes()), (1, before))
        self.assertIn("replace your points file", err)

    @unittest.skipUnless(Image, "Pillow is not installed")
    def test_a_wrong_scan_gets_a_sentence_too(self):
        (self.folder / "text.jpg").write_text("not a picture", encoding="utf-8")
        for name in ("nothing.jpg", "text.jpg"):
            code, _, err = run(self.sheet(), "--scan", self.folder / name)
            self.assertEqual(code, 1)
            self.assertIn("Cannot make the picture", err)
        self.assertFalse((self.folder / "test.webp").exists())

    def test_a_cut_moves_only_the_towns_behind_it(self):
        sheet = geo.read(self.sheet(cut=[[300, 313]]))
        self.assertEqual([p["at"][0] for p in sheet["points"][:3]], [0, 387, 787])

    def test_the_sheets_in_the_kit_say_the_error_of_their_points(self):
        found = sorted((OVERLAYS / "sheets").glob("*.points.json"))
        self.assertTrue(found)
        for path in found:
            sheet, data = geo.read(path), json.loads(path.with_name(path.name.replace(".points", "")).read_text(encoding="utf-8"))
            unseen = geo.judge(sheet["points"], geo.choose(sheet["points"])[0])
            self.assertEqual(data["error"], {"typicalKm": geo.tidy(geo.middle(unseen)), "largestKm": geo.tidy(max(unseen)), "towns": len(unseen)})
            self.assertEqual({k: data[k] for k in ("title", "year", "credit", "url", "bounds")}, {k: sheet[k] for k in ("title", "year", "credit", "url", "bounds")})

    @unittest.skipUnless(Image, "Pillow is not installed")
    def test_the_picture_puts_a_mark_at_its_real_place(self):
        scan = Image.new("RGB", (813, 720), "white")
        scan.paste("black", (300, 0, 313, 720))  # the gap between two halves
        x, y = round(500 + 13), round(700 + 100 * geo.to_y(2))
        scan.paste("red", (x - 8, y - 8, x + 9, y + 9))
        scan.save(self.folder / "scan.png")
        points = [{**p, "at": [p["at"][0] + (13 if p["at"][0] >= 300 else 0), p["at"][1]]} for p in towns()]
        code, out, err = run(self.sheet(points=points, cut=[[300, 313]], edge=[[150, 0], [813, 0], [813, 720], [150, 720]]), "--scan", self.folder / "scan.png", "--quality", 90)
        self.assertEqual((code, err), (0, ""))
        picture = Image.open(self.folder / "test.webp").convert("RGBA")
        spot = (round((5 - 1) * 100), round((geo.to_y(2) - geo.to_y(5)) * 100))
        red, green, _, alpha = picture.getpixel(spot)
        self.assertTrue(red > 200 and green < 60 and alpha == 255, picture.getpixel(spot))
        self.assertEqual(picture.getpixel((20, 100))[3], 0, "outside the edge the sheet is clear")
        self.assertGreater(min(picture.getpixel((200, 100))[:3]), 240, "the black gap is gone")
        self.assertEqual(json.loads((self.folder / "test.json").read_text())["image"], "test.webp")


if __name__ == "__main__":
    unittest.main()
