"""The demo data in ui/ may hold only invented people and public history.

A list of forbidden family names would itself publish those names. So this test works the other way
round: it lists what is allowed. To add a sample person, place or file, add it here in the same change.
"""

import hashlib
import importlib.util
import json
import re
import unittest
from pathlib import Path

UI = Path(__file__).resolve().parent.parent / "ui"

# Invented people. Nobody here lived.
PEOPLE = {
    "Clara Solheim", "Anders Solheim", "Helena Weber", "Lars Solheim", "Ingrid Nygaard", "Karl Weber", "Fiona MacRae",
    "Ole Solheim", "Marit Bakken", "Nils Nygaard", "Brita Lunde", "Johann Weber", "Anna Keller", "Duncan MacRae",
    "Flora Matheson", "Knut Solheim", "Sigrid Hauge", "Georg Weber", "Magdalena Vogt", "Matthias Keller",
    "Alexander MacRae", "Isobel Munro", "Angus Matheson", "Jakob Weber", "Farquhar MacRae", "Christina MacLennan",
}
LINES_AND_REGIONS = {"Solheim", "Nygaard", "Weber", "MacRae", "Norway", "Germany", "Scotland", "Nova Scotia", "Wisconsin"}
PLACES = {
    "Milwaukee, Wisconsin", "Voss, Norway", "Hardanger, Norway", "Freiburg, Germany", "Offenburg, Germany",
    "Kintail, Scotland", "Lochalsh, Scotland", "Pictou, Nova Scotia", "Bergen", "Bremen", "Greenock", "New York", "Pictou",
}
# Abraham Lincoln (1809–1865), from pages of the National Park Service. The addresses are in the file.
LINCOLN_STOPS = {
    "Sinking Spring Farm, Kentucky", "Knob Creek Farm, Kentucky", "Little Pigeon Creek, Indiana", "Macon County, Illinois",
    "New Salem, Illinois", "Springfield, Illinois", "Indianapolis, Indiana", "Cincinnati, Ohio", "Columbus, Ohio",
    "Pittsburgh, Pennsylvania", "Cleveland, Ohio", "Westfield, New York", "Buffalo, New York", "Albany, New York",
    "New York City", "Trenton, New Jersey", "Philadelphia, Pennsylvania", "Harrisburg, Pennsylvania", "Baltimore, Maryland",
    "Washington, D.C.",
}
# Every word with a capital letter that a note, a title or a description may use.
LINCOLN_WORDS = set("""
    A Abraham Albany At Baltimore Bedell Born Buffalo Chronology Cincinnati Cleveland Columbus Decatur Depot Gentryville Grace Great
    Hall Harrisburg He Here Hodgenville Horses Hudson Inaugural Independence Indianapolis Journey Lincoln National New Ohio Park
    Philadelphia Pittsburgh Plot Service Springfield Station Street The Trenton Two Washington Western Westfield York
""".split())
SERVICE = {
    "World War I", "Civil War", "Baden Revolution", "Napoleonic Wars", "Revolutionary War",
    "Army Nurse Corps", "an invented Wisconsin regiment", "Nordlys",
}
ALLOWED = {
    "name": PEOPLE | LINES_AND_REGIONS,
    "place": PLACES, "from": PLACES, "to": PLACES,
    "war": SERVICE, "unit": SERVICE, "ship": SERVICE,
}
# Every other text field, with the only shape it may have.
SHAPES = {
    "about": r"An invented family\..*",
    "id": r"[a-z]+", "region": r"[a-z]+", "code": r"[A-Z]{2}(-[A-Z]{3})?",
    "date": r"(about )?(\d{1,2} [A-Z][a-z]{2} )?1[5-9]\d\d", "when": r"(about )?1[5-9]\d\d(–1[5-9]\d\d)?",
    "evidence": r"record|reported|family|lead", "status": r"confirmed|inferred|tentative|probable",
}
DATA_FILES = {
    "package.json", "fan/schema.json", "medallions/schema.json", "maps/schema.json", "routes/schema.json", "overlays/schema.json", "scans/schema.json",
    "sample/family.json", "sample/places.json", "sample/lincoln.json",
}
# Made by ui/maps/build_geography.py from Natural Earth. After a rebuild, put the new hash here.
GEOGRAPHY = {
    "maps/world.json": "34fd1dba2b20cbf3ee614adc42f8b4108054b468558bc5321a037e85c6f11c98",
    "maps/counties/IL.json": "73623d39cb58663ea98be5614e095d373c113db99dca8829863d1228433e0f50",
    "maps/counties/IN.json": "0a3ce8c248717b8a5509852983233122c3f038aa29d0c31972ec71b9042378aa",
    "maps/counties/KY.json": "794dbdb1b810231716330a42045d4d1cbad628c5499d0c00971887ef968d1df1",
    "maps/counties/index.json": "9b7ac7f04d47b4a8b761f770e16f95298b2c0c154ff8e1fee98dee72e31e8e2b",
}
# Old maps from the Library of Congress, made by ui/overlays/georeference.py. Only maps that anybody may use.
SHEETS = {
    "overlays/sheets/colton-1860.json": "76cbdce17df58079ddd25bde2c92d1460dbb4912456574467da93ad8f884bf8e",
    "overlays/sheets/colton-1860.points.json": "087573f203934a11078df8e59e85c96b4a731d0e590a48a911337993dc0e3c2b",
    "overlays/sheets/colton-1860.webp": "139a45143d1072ef2338881b4b1140feeadb9328f2332c2a6ad8f8e1d6c9ed64",
    "overlays/sheets/illinois-1851.json": "fc04c798808190e157db6d2d4144379d626b97b81d3cae8856262202d1981a37",
    "overlays/sheets/illinois-1851.points.json": "9b51b40a8ab9fd1417001ed612d79fce124bb64b7cdba8f54ac17f3f89688619",
    "overlays/sheets/illinois-1851.webp": "7677542de6191ca20475b4b69844523e3c3bf157a06dcd15014eca069192370f",
}
# Springfield, Illinois: two pictures from the Library of Congress, one from the U.S. Geological Survey, and Lincoln's last days there.
SCANS = {
    "scans/pictures/springfield-1867.json": "0cd9f4e9a799087a5277c3492d897c2bec936c938d8f4302063e17aecc246ffb",
    "scans/pictures/springfield-1867.webp": "1652ebc55be9760af31e09a94e5b7dcb955e3f450e4d96f5a4504fe2a11a3431",
    "scans/pictures/springfield-1890.points.json": "0b92aea32426892f990f25189d4facb11a709e8d3daa7fa7f6bd095e5cc872e1",
    "scans/pictures/springfield-1890.webp": "607d95b78006b96e4f68f7d7d21c53143c118fafee2b049fce46f1f025fb0d36",
    "scans/pictures/springfield-2019.webp": "08cef3836eb4c94b8df5eec7bae7bc75fc2deb9b341196704685bf18e3cceff8",
    "scans/pictures/springfield-blocks.json": "5a2703b2a5c4fa372f17f97829528a0e9e1ad64c599a896585541c472012651b",
}
CODE = {".js", ".css", ".html", ".md", ".py", ".pyc"}


def leaves(value, key=""):
    """Every (field name, value) pair in a JSON document."""
    if isinstance(value, dict):
        for name, child in value.items():
            yield from leaves(child, name)
    elif isinstance(value, list):
        for child in value:
            yield from leaves(child, key)
    else:
        yield key, value


def read(name):
    return json.loads((UI / name).read_text(encoding="utf-8"))


def faults(value, schema, where="$", base=None):
    """The part of JSON Schema that the kit uses. A field that the schema does not know is a fault too."""
    base = base or UI / "fan/schema.json"
    if "$ref" in schema:
        file, _, pointer = schema["$ref"].partition("#")
        base = (base.parent / file).resolve() if file else base
        schema = json.loads(base.read_text(encoding="utf-8"))
        for step in pointer.strip("/").split("/"):
            schema = schema[step]
    kinds = {"object": dict, "array": list, "string": str, "integer": int, "number": (int, float)}
    if "type" in schema and (not isinstance(value, kinds[schema["type"]]) or isinstance(value, bool)):
        return [f"{where}: not {schema['type']}"]
    found = []
    if "enum" in schema and value not in schema["enum"]:
        found.append(f"{where}: {value!r} is not allowed")
    if "pattern" in schema and not re.search(schema["pattern"], value):
        found.append(f"{where}: {value!r} has the wrong form")
    if "minimum" in schema and value < schema["minimum"]:
        found.append(f"{where}: {value} is too small")
    if "maximum" in schema and value > schema["maximum"]:
        found.append(f"{where}: {value} is too large")
    if isinstance(value, dict):
        found += [f"{where}: {name} is missing" for name in schema.get("required", []) if name not in value]
        for name, child in value.items():
            part = schema.get("properties", {}).get(name, schema.get("additionalProperties"))
            found += faults(child, part, f"{where}.{name}", base) if part else [f"{where}: unknown field {name}"]
    if isinstance(value, list):
        for i, child in enumerate(value):
            found += faults(child, schema["items"], f"{where}[{i}]", base)
    return found


class UiHygieneTests(unittest.TestCase):
    def setUp(self):
        self.family = read("sample/family.json")

    def test_every_data_file_and_picture_is_on_the_list(self):
        found = {p.relative_to(UI).as_posix() for p in UI.rglob("*") if p.is_file() and p.suffix not in CODE and p.name != ".DS_Store"}
        self.assertEqual(found, DATA_FILES | GEOGRAPHY.keys() | SHEETS.keys() | SCANS.keys())
        for name, digest in {**GEOGRAPHY, **SHEETS, **SCANS}.items():
            self.assertEqual(hashlib.sha256((UI / name).read_bytes()).hexdigest(), digest, name)

    def test_sample_family_holds_only_listed_names_and_places(self):
        for key, value in leaves(self.family):
            if not isinstance(value, str):
                self.assertIn(key, {"n", "hue", "records"})
            elif key in ALLOWED:
                self.assertIn(value, ALLOWED[key], f"{key}: not on the list of invented or public names")
            else:
                self.assertIn(key, SHAPES, f"unknown text field {key}")
                self.assertRegex(value, f"^(?:{SHAPES[key]})$", key)

    def test_nobody_in_the_sample_could_be_alive(self):
        for person in self.family["people"]:
            self.assertLess(int(person["born"]["date"][-4:]), 1900, person["name"])

    def test_sample_family_follows_the_schema(self):
        schema = read("fan/schema.json")
        self.assertEqual(faults(self.family, schema), [])
        self.family["people"][1]["crossing"]["status"] = "proved"
        self.family["people"][2]["nickname"] = "x"
        self.assertEqual(len(faults(self.family, schema)), 2, "the check itself must notice a fault")

    def test_sample_places_and_journeys_are_public(self):
        places, lincoln = read("sample/places.json"), read("sample/lincoln.json")
        self.assertEqual(faults(places, read("maps/schema.json")), [])
        self.assertEqual(faults(lincoln, read("routes/schema.json")), [])
        self.assertLessEqual(set(places["spots"]), PLACES)
        for source in lincoln["sources"].values():
            self.assertRegex(source["url"], r"^https://www\.nps\.gov/")
        for route in lincoln["routes"]:
            for stop in route["stops"]:
                self.assertIn(stop["name"], LINCOLN_STOPS)
        for key, value in leaves(lincoln):
            if key in {"note", "title", "about"}:
                self.assertLessEqual(set(re.findall(r"\b[A-Z][A-Za-z]*", value)), LINCOLN_WORDS, value)

    def test_old_maps_follow_the_schema_and_name_the_archive(self):
        for name in SHEETS:
            if name.endswith(".json") and ".points" not in name:
                sheet = read(name)
                self.assertEqual(faults(sheet, read("overlays/schema.json")), [])
                self.assertRegex(sheet["url"], r"^https://hdl\.loc\.gov/")
                self.assertIn("Library of Congress", sheet["credit"])
                self.assertLess(int(sheet["year"]), 1900)
                self.assertIn(f"overlays/sheets/{sheet['image']}", SHEETS)

    def test_scans_follow_the_schema_and_name_who_keeps_them(self):
        for name in ("springfield-1867", "springfield-blocks"):
            scan = read(f"scans/pictures/{name}.json")
            self.assertEqual(faults(scan, read("scans/schema.json"), base=UI / "scans/schema.json"), [])
            self.assertIn("Library of Congress", scan["credit"])
            for picture in filter(None, (scan, scan.get("other"))):
                self.assertRegex(picture["url"], r"^https://((hdl|www)\.loc\.gov|imagery\.nationalmap\.gov)/")
                self.assertIn(f"scans/pictures/{picture['image']}", SCANS)
            for spot in scan.get("places", []) + scan.get("stops", []):
                self.assertTrue(all(0 < at < side for at, side in zip(spot["at"], scan["size"])), spot["name"])
            for source in scan.get("sources", {}).values():
                self.assertRegex(source["url"], r"^https://www\.nps\.gov/")

    def test_geography_script_keeps_each_border_once(self):
        spec = importlib.util.spec_from_file_location("build_geography", UI / "maps/build_geography.py")
        geo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(geo)
        left, right = [[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]], [[1, 0], [2, 0], [2, 1], [1, 1], [1, 0]]
        lines = geo.shared_lines([left, right], 10)
        steps = [frozenset(pair) for line in lines for pair in zip(line, line[1:])]
        self.assertEqual((len(steps), len(set(steps))), (7, 7), "two squares have seven sides, not eight")
        self.assertEqual(len(geo.shared_lines([left], 10)[0]), 5, "an island is a closed line")
        self.assertEqual(geo.pack([[1, 2], [1.5, 2], [1.5, 2]], 10), [10, 20, 5, 0])
        self.assertEqual(geo.simplify([[0, 0], [1, .001], [2, 0], [2, 2]], .01), [[0, 0], [2, 0], [2, 2]])

    def test_modules_make_no_request_of_their_own(self):
        for path in sorted(p for p in UI.rglob("*") if p.suffix in {".js", ".css", ".html"}):
            text, name = path.read_text(encoding="utf-8"), path.relative_to(UI).as_posix()
            text = text.replace("http://www.w3.org/2000/svg", "")
            self.assertNotRegex(text, r"(?:https?:)?//[a-z0-9-]+\.[a-z]", f"{name}: no outside address")
            self.assertNotRegex(text, r"XMLHttpRequest|sendBeacon|WebSocket|EventSource|localStorage|document\.cookie", name)
            if name != "core/dom.js":
                self.assertNotIn("fetch(", text, f"{name}: load files through core/dom.js")


if __name__ == "__main__":
    unittest.main()
