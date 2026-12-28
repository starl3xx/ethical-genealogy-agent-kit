"""The demo data in ui/ may hold only invented people and public history.

A list of forbidden family names would itself publish those names. So this test works the other way
round: it lists what is allowed. To add a sample person, place or file, add it here in the same change.
"""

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
DATA_FILES = {"package.json", "fan/schema.json", "medallions/schema.json", "sample/family.json"}
CODE = {".js", ".css", ".html", ".md"}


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


def faults(value, schema, where="$", base=None):
    """The part of JSON Schema that the kit uses. A field that the schema does not know is a fault too."""
    base = base or UI / "fan/schema.json"
    if "$ref" in schema:
        file, _, pointer = schema["$ref"].partition("#")
        base = (base.parent / file).resolve()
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
        self.family = json.loads((UI / "sample/family.json").read_text(encoding="utf-8"))

    def test_every_data_file_and_picture_is_on_the_list(self):
        found = {p.relative_to(UI).as_posix() for p in UI.rglob("*") if p.is_file() and p.suffix not in CODE and p.name != ".DS_Store"}
        self.assertEqual(found, DATA_FILES)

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
        schema = json.loads((UI / "fan/schema.json").read_text(encoding="utf-8"))
        self.assertEqual(faults(self.family, schema), [])
        self.family["people"][1]["crossing"]["status"] = "proved"
        self.family["people"][2]["nickname"] = "x"
        self.assertEqual(len(faults(self.family, schema)), 2, "the check itself must notice a fault")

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
