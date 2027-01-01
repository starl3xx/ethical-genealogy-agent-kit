"""The human desk: how each archive gets its search, the board, and the page's little server. No network."""
from __future__ import annotations

import contextlib
import http.client
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, quote, unquote_plus, urlsplit

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))
import archives  # noqa: E402
import coord  # noqa: E402
import desk  # noqa: E402
import desk_demo  # noqa: E402
import desk_sites as sites  # noqa: E402
import handwriting_queue as handwriting  # noqa: E402

MARY = {"given": "Mary", "surname": "Todd", "sex": "woman", "spouse_given": "Abraham", "spouse_surname": "Lincoln",
        "event": "death", "from": "1882-07-16", "to": "1882-07-20", "place": "Springfield, Sangamon, Illinois"}


def asked(url: str) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}


class SiteTests(unittest.TestCase):
    """The exact link or line for each archive. A change here changes what a person sees on that site."""

    def built(self, key: str, **facts: str) -> dict:
        return sites.build(key, facts)

    def test_familysearch_fills_each_box_by_name(self):
        got = self.built("familysearch", given="Abraham", surname="Lincoln", **{"from": "1859", "to": "1861"}, place="Springfield, Sangamon, Illinois")
        self.assertEqual(got["url"], "https://www.familysearch.org/en/search/record/results?q.givenName=Abraham&q.surname=Lincoln"
                         "&q.anyDate.from=1859&q.anyDate.to=1861&q.anyPlace=Springfield%2C%20Sangamon%2C%20Illinois")
        self.assertEqual(got["left_out"], [])
        birth = asked(self.built("familysearch", surname="Lincoln", event="birth", **{"from": "1809-02-12"})["url"])
        self.assertEqual(birth["q.birthLikeDate.from"], "1809")

    def test_familysearch_full_text_wants_a_plus_and_only_a_state(self):
        got = self.built("familysearch-text", given="Thomas", surname="Lincoln", also="Linkhorn", place="Hardin, Kentucky", **{"from": "1803"})
        self.assertEqual(got["line"], "+Thomas +Lincoln")
        self.assertEqual(asked(got["url"]), {"q.text": "+Thomas +Lincoln", "q.recordPlace": "Kentucky"})
        self.assertIn(["place", "Kentucky"], got["filled"])
        self.assertTrue(any("only Kentucky" in tip for _, _, tip in got["left_out"]), "the county must not get lost")
        self.assertIn("+Thomas +Linkhorn", [m["line"] for m in got["more"]])

    def test_a_town_abroad_is_not_a_state(self):
        for place, region in (("California, Falkirk, Scotland", "Scotland"), ("Washington, Durham, England", "England"), ("Springfield", None),
                              ("Springfield, Illinois", "Illinois"), ("Georgia", "Georgia"), ("Montgomery, Virginia, United States", "Virginia")):
            url = self.built("familysearch-text", surname="Lincoln", place=place)["url"]
            self.assertEqual(asked(url).get("q.recordPlace"), region, place)
        self.assertEqual(self.built("freebmd", surname="Lincoln", place="Washington, Durham, England", **{"from": "1850"})["doubts"], [])
        tips = self.built("familysearch-text", surname="Lincoln", place="Springfield")["left_out"]
        self.assertTrue(any("Place filter" in t[2] for t in tips))

    def test_a_film_link_counts_from_zero(self):
        self.assertEqual(self.built("familysearch-film", film="1234567", image="12")["url"], "https://www.familysearch.org/search/film/1234567?i=11")
        with self.assertRaises(ValueError):
            self.built("familysearch-film", film="1234567", image="0")
        self.assertTrue(self.built("familysearch-film", surname="Lincoln")["problems"])

    def test_proquest_gets_near_and_dates(self):
        got = self.built("proquest", **MARY)
        self.assertEqual(got["line"], "(todd NEAR/3 mary) AND PD(18820716-18820720)")
        lines = [m["line"] for m in got["more"]]
        self.assertIn('(lincoln NEAR/3 "mrs abraham") AND PD(18820716-18820720)', lines)
        self.assertTrue(any('"funerals"' in line and "18820723" in line for line in lines))
        year = self.built("proquest", surname="Lincoln", also="Linkhorn", paper_id="123", **{"from": "1880", "to": "1885"})
        self.assertEqual(year["line"], "PUBID(123) AND (lincoln OR linkhorn) AND YR(1880-1885)")

    def test_no_name_gets_lost_in_a_line(self):
        initial = self.built("proquest", given="A.", surname="Lincoln", also="Linkhorn")["line"]
        self.assertEqual(initial, '("a lincoln" OR "lincoln a" OR "a linkhorn" OR "linkhorn a")')
        self.assertEqual(self.built("proquest", given="Abraham", **{"from": "1860"})["line"], "abraham AND YR(1860)")
        self.assertEqual(self.built("fulton", given="A.", surname="Lincoln", also="Linkhorn")["line"], '("A Lincoln" OR "A Linkhorn")')
        self.assertEqual(asked(self.built("newspapers", given="A.", surname="Lincoln", also="Linkhorn")["url"])["keyword"], '("A. Lincoln" OR "A. Linkhorn")')
        self.assertEqual(self.built("familysearch-text", surname="Lincoln", words='"last will" -Mary')["line"], '+Lincoln +"last will" -Mary')

    def test_every_archive_takes_any_part_of_the_facts(self):
        for key in sites.SITES:
            for facts in ({"given": "M"}, {"given": "M."}, {"surname": "Todd"}, {"also": "Tod"}, {"given": "M", "also": "Tod, Todt"}, {"words": "funeral"},
                          {"place": "Illinois"}, {"spouse_given": "A", "sex": "woman"}, {"from": "1860", "event": "death"}, {}):
                with self.subTest(key=key, facts=facts):
                    self.assertEqual(set(sites.build(key, facts)), set(sites.EMPTY))

    def test_the_county(self):
        for place, county in (("Springfield, Sangamon, Illinois", "Sangamon"), ("Springfield, Sangamon County, Illinois, United States", "Sangamon"),
                              ("Washington, Illinois", "Washington"), ("Illinois", ""), ("Illinois, USA", ""), ("", "")):
            with self.subTest(place=place):
                got = self.built("illinois-marriages", surname="Todd", place=place)
                self.assertEqual(dict(got["fields"]).get("County", ""), county)
        self.assertTrue(any("is a town" in tip for _, _, tip in self.built("illinois-marriages", surname="Todd", place="Springfield, Illinois")["left_out"]))

    def test_find_a_grave_takes_a_year_and_a_few_around_it(self):
        def year(a: str, b: str, **more: str) -> dict:
            got = asked(self.built("findagrave", surname="Lincoln", **{"from": a, "to": b}, **more)["url"])
            return {k: v for k, v in got.items() if "year" in k}

        self.assertEqual(year("1818", "1818"), {"deathyear": "1818"})
        self.assertEqual(year("1815", "1821"), {"deathyear": "1818", "deathyearfilter": "3"})
        self.assertEqual(year("1810", "1819", event="birth"), {"birthyear": "1814", "birthyearfilter": "5"})
        self.assertEqual(year("1700", "1800"), {}, "too wide for the site")
        self.assertEqual(year("1842", "1842", event="marriage"), {})
        one = self.built("findagrave", surname="Lincoln", **{"from": "1818"})
        self.assertIn("deathyearfilter=5", one["more"][0]["url"])
        self.assertEqual((one["left_out"], self.built("findagrave", surname="Lincoln", **{"from": "1815", "to": "1821"})["left_out"]), ([], []))
        self.assertIn("1809 to 1819", str(self.built("findagrave", surname="Lincoln", event="birth", **{"from": "1810", "to": "1819"})["left_out"]))

    def test_the_card_names_only_what_the_link_holds(self):
        facts = {"given": "Mary", "surname": "De Todd", "also": "Tod, Todde", "sex": "woman", "from": "1882", "to": "1886", "place": "Springfield, Sangamon, Illinois",
                 "spouse_given": "Abraham", "spouse_surname": "Lincoln", "father_given": "Robert", "father_surname": "Parker", "words": "funeral",
                 "film": "111", "collection": "123", "paper_id": "77", "cemetery_id": "55", "location_id": "county_9", "host": "example.historyarchives.online"}
        for key, site in sites.SITES.items():
            if site["open"] != "link" or key == "other":
                continue
            for change in ({"event": "death"}, {"event": "birth", "place": "Leiden, Netherlands"}, {"surname": "", "also": ""}, {"surname": "", "also": "", "given": ""}):
                got = self.built(key, **{**facts, **change})
                url = unquote_plus(got["url"]).lower()
                for name, value in got["filled"]:
                    if name == "dates":
                        continue
                    with self.subTest(site=key, fact=name, change=change):
                        if key == "newspaperarchive" and name == "place":  # a number stands for the state
                            self.assertIn(f"&psi={sites.NEWSPAPERARCHIVE_STATES[value.lower()]}&", url)
                            continue
                        self.assertTrue(all(w in url for w in value.lower().replace(",", " ").split()), f"{value!r} is not in {url}")
        town = self.built("town-papers", **facts)
        self.assertIn(["surname", "Todd"], town["filled"])
        self.assertEqual([m["label"] for m in town["more"]], ["Only “Tod”", "Only “Todde”", "Only “Mary”"])

    def test_passenger_lists(self):
        got = self.built("castle-garden", given="Jan", surname="De Vries", also="Fries", place="Leiden, Netherlands", **{"from": "1857"})
        self.assertEqual(got["url"], "https://www.castlegarden.org/search?country=NETHERLAND&year_from=1857&year_to=1857&sort=date")
        self.assertEqual((got["line"], [m["line"] for m in got["more"]]), ("De Vries", ["Fries", "DeVries", "Vries"]))
        self.assertEqual({name for name, _, _ in got["left_out"]}, {"surname", "first name", "place"})
        self.assertIn(["surname", "De Vries", "Paste it into the name box."], got["left_out"])
        self.assertEqual(got["filled"], [["place", "Netherland"], ["dates", "1857"]])
        norway = self.built("castle-garden", surname="Solheim", place="Norway", **{"from": "1867"})
        self.assertNotIn("country", asked(norway["url"]), "we do not know the site's word for Norway")
        self.assertIn("Choose the country", str(norway["left_out"]))
        self.assertTrue(self.built("castle-garden", surname="Solheim", **{"from": "1905"})["doubts"])
        self.assertIn("AI companies", sites.why_human("castle-garden"))
        self.assertEqual([m["fields"] for m in self.built("ellis-island", surname="van der Berg")["more"]], [[["Last name", "vanderBerg"]], [["Last name", "Berg"]]])

    def test_newspaper_links(self):
        got = asked(self.built("newspapers", given="Mary", surname="Lincoln", **{"from": "1882-07", "to": "1882-07"})["url"])
        self.assertEqual(got, {"keyword": '"Mary Lincoln"', "date-start": "1882-07-01", "date-end": "1882-07-31"})
        got = asked(self.built("chronicling-america", surname="Lincoln", words="funeral", place="Illinois", **{"from": "1865"})["url"])
        self.assertEqual((got["qs"], got["location_state"], got["ops"]), ("Lincoln funeral", "illinois", "AND"))
        got = self.built("town-papers", given="Mary", surname="Lincoln", host="sample.historyarchives.online", **{"from": "1882-07-16"})
        self.assertEqual(got["url"], "https://sample.historyarchives.online/search?k=Lincoln&i=f&d=07161882-07161882")
        self.assertTrue(self.built("town-papers", surname="Lincoln", host="example.com")["problems"])
        got = self.built("fulton", given="Mary", surname="Lincoln", place="Albany, New York", **{"from": "1880", "to": "1885"})
        self.assertEqual(got["line"], "Mary w/4 Lincoln AND (Filename contains (Albany NY)) AND (Filename contains (1880~~1885))")

    def test_newspaperarchive(self):
        got = self.built("newspaperarchive", given="M. A.", surname="Lincoln", words="obituary", place="Springfield, Ohio", **{"from": "1882-07-16", "to": "1882-07-20"})
        self.assertEqual(got["url"], "https://newspaperarchive.com/tags/?pci=7&pep=m-a-lincoln-obituary&psi=73&ndt=bd&pd=16&pm=7&py=1882&pe=20&pem=7&pey=1882/")
        self.assertIn(["place", "Springfield, Ohio", "The link holds only Ohio. Choose Springfield beside the results."], got["left_out"])
        town = self.built("newspaperarchive", surname="Lincoln", place="Springfield, Ohio", location_id="city_12")
        self.assertEqual((asked(town["url"].rstrip("/"))["pc"], town["left_out"]), ("12", []))
        iowa = self.built("newspaperarchive", surname="Lincoln", place="Iowa")
        self.assertTrue(iowa["url"].startswith("https://access.newspaperarchive.com/tags/?") and iowa["url"].endswith("/"))
        self.assertEqual(iowa["more"][0]["url"], "https://history.iowa.gov/research/collections/newspapers")
        self.assertEqual(set(sites.NEWSPAPERARCHIVE_STATES), set(sites.US_STATES))
        self.assertEqual(len(set(sites.NEWSPAPERARCHIVE_STATES.values())), 51)
        self.assertTrue(self.built("newspaperarchive", place="Iowa")["problems"])
        self.assertIn("&pep=jose-muller-sorensen&", self.built("newspaperarchive", given="José", surname="Müller", words="Sørensen", place="Ohio")["url"])

    def test_state_collections_of_newspapers(self):
        got = self.built("california-papers", given="Mary", surname="Lincoln", words="hotel", place="Sacramento, California", **{"from": "1865-04", "to": "1867"})
        self.assertEqual(got["url"], "https://cdnc.ucr.edu/?a=q&hs=1&r=1&results=1&txq=Mary%20Lincoln%20hotel&dafyq=1865&datyq=1867")
        self.assertEqual((asked(got["more"][0]["url"])["txq"], got["more"][0]["line"]), ('"Mary Lincoln" hotel',) * 2)
        self.assertTrue(self.built("california-papers", place="California", **{"from": "1865"})["problems"])
        self.assertEqual({name for name, _, _ in got["left_out"]}, {"dates", "place"})
        self.assertEqual(asked(self.built("illinois-papers", surname="Lincoln")["url"]), {"a": "q", "hs": "1", "r": "1", "results": "1", "txq": "Lincoln"})

    def test_newspapers_of_states_and_countries(self):
        facts = {"given": "Mary", "surname": "Lincoln", "words": "hotel", "from": "1865-04-02", "to": "1867-12-31"}
        want = {  # what each site reads: the words, then the dates in its own form
            "georgia-papers": {"andtext": "Mary Lincoln hotel", "date1": "1865-04-02", "date2": "1867-12-31", "dateFilterType": "range"},
            "south-carolina-papers": {"date1": "04/02/1865", "date2": "12/31/1867", "dateFilterType": "range"},
            "colorado-papers": {"a": "q", "txq": "Mary Lincoln hotel", "dafyq": "1865", "datyq": "1867"},
            "utah-papers": {"q": "Mary Lincoln hotel", "year_start": "1865", "year_end": "1867"},
            "texas-papers": {"q": "Mary Lincoln hotel", "t": "fulltext", "fq": "dc_type:text_newspaper"},
            "austrian-papers": {"text": "Mary Lincoln hotel", "dateMode": "date", "dateFrom": "1865-04-02", "dateTo": "1867-12-31"},
            "norwegian-papers": {"q": "Mary Lincoln hotel", "mediatype": "aviser", "fromDate": "18650402", "toDate": "18671231"},
            "swedish-papers": {"q": "Mary Lincoln hotel", "from": "1865-04-02", "to": "1867-12-31"},
            "new-zealand-papers": {"query": "Mary Lincoln hotel", "start_date": "02-04-1865", "end_date": "31-12-1867"},
            "german-papers": {"query": "Mary Lincoln hotel", "fromDay": "2", "fromMonth": "4", "fromYear": "1865", "toDay": "31", "toYear": "1867"},
            "canadian-papers": {"q0.0": "Mary", "q1.0": "Lincoln", "q2.0": "hotel", "df": "1865", "dt": "1867"},
            "welsh-papers": {"query": "Mary Lincoln hotel", "range[min]": "1865", "range[max]": "1867"},
            "belgian-papers": {"all_q": "Mary Lincoln hotel", "from_d": "1865-04-02", "to_d": "1867-12-31"},
            "french-papers": {"query": '(gallica all "Mary Lincoln hotel") and (dc.type all "fascicule") and (gallicapublication_date>="1865/04/02" and gallicapublication_date<="1867/12/31")'},
        }
        for key, parts in want.items():
            with self.subTest(key=key):
                got = self.built(key, **facts)
                self.assertLessEqual(parts.items(), asked(got["url"]).items())
                self.assertEqual(got["more"][0]["line"], '"Mary Lincoln" hotel')
                self.assertFalse(asked(self.built(key, surname="Lincoln")["url"]).keys() & {"date1", "dateFrom", "dateMode", "fromDate", "to", "start_date", "fromDay", "df", "range[min]"}, "no dates, no box")
        self.assertEqual({k: v for k, v in asked(self.built("georgia-papers", **facts)["more"][0]["url"]).items() if "text" in k}, {"andtext": "hotel", "phrasetext": "Mary Lincoln"})
        two = {key: asked(self.built(key, given="Mary", surname="Lincoln", words='"Grand Hotel" fire')["more"][0]["url"]) for key in ("french-papers", "canadian-papers", "georgia-papers", "belgian-papers")}
        self.assertTrue(two["french-papers"]["query"].startswith('(gallica adj "Mary Lincoln") and (gallica adj "Grand Hotel") and (gallica all "fire") and '))
        self.assertEqual([two["canadian-papers"][f"q{n}.0"] for n in range(3)], ['"Mary Lincoln"', '"Grand Hotel"', "fire"])
        self.assertEqual((two["georgia-papers"]["phrasetext"], two["georgia-papers"]["andtext"]), ("Mary Lincoln", "Grand Hotel fire"))
        self.assertEqual((two["belgian-papers"]["exact_q"], two["belgian-papers"]["all_q"]), ("Mary Lincoln", "Grand Hotel fire"))
        self.assertTrue(self.built("danish-papers", **facts)["url"].endswith("/avis/search/Mary%20Lincoln%20hotel/date/1865-04-02,1867-12-31"))
        self.assertIn("/search/results/1865-04-02/1867-12-31?basicsearch=Mary%20Lincoln%20hotel&", self.built("british-papers", **facts)["url"])
        self.assertIn("&d=date&d=1865-04-02&d=1867-12-31&", self.built("spanish-papers", **facts)["url"])
        trove = self.built("australian-papers", place="Ballarat, Victoria, Australia", **facts)
        self.assertEqual((asked(trove["url"])["l-advstate"], asked(trove["url"])["date.from"]), ("Victoria", "1865-04-02"))
        self.assertIn(["place", "Ballarat, Victoria, Australia", "The link holds only Victoria. Papers of the town have its name in their title."], trove["left_out"])
        self.assertEqual(self.built("australian-papers", surname="Lincoln", place="Victoria, Australia")["left_out"], [])

    def test_no_advice_about_a_place_that_is_the_archive_itself(self):
        for key, place in (("newspaperarchive", "Iowa"), ("newspaperarchive", "Ohio, USA"), ("norwegian-papers", "Norway"), ("dutch-papers", "Holland"), ("georgia-papers", "Georgia"),
                           ("irish-census", "Cork, Ireland"), ("australian-papers", "Victoria, Australia"), ("chronicling-america", "Ohio")):
            with self.subTest(key=key, place=place):
                self.assertEqual([x for x in self.built(key, surname="Lincoln", place=place)["left_out"] if x[0] == "place"], [])
        self.assertIn("Choose Springfield", str(self.built("newspaperarchive", surname="Lincoln", place="Springfield, Ohio")["left_out"]))
        self.assertIn("Choose New York beside", str(self.built("newspaperarchive", surname="Lincoln", place="New York, New York")["left_out"]), "the city")
        self.assertTrue(self.built("norwegian-papers", surname="Solheim", place="Voss, Norway")["left_out"])

    def test_people_of_other_countries(self):
        dutch = self.built("dutch-records", given="Jan", surname="de Vries", spouse_given="Saskia", spouse_surname="Bakker", place="Leiden, Netherlands", **{"from": "1850", "to": "1860"})
        self.assertEqual({k: v for k, v in asked(dutch["url"]).items() if k != "lang"}, {"name": "Jan de Vries & Saskia Bakker 1850-1860", "eventplace": "Leiden"})
        self.assertNotIn("eventplace", asked(self.built("dutch-records", surname="de Vries", place="Netherlands")["url"]))
        polish = self.built("geneteka", given="Jan", surname="Nowak", spouse_surname="Zielińska", place="Tarnów, Małopolskie, Poland", **{"from": "1880", "to": "1890"})
        self.assertEqual({k: v for k, v in asked(polish["url"]).items() if k in ("bdm", "w", "search_lastname2", "from_date")}, {"bdm": "S", "w": "06mp", "search_lastname2": "Zielińska", "from_date": "1880"})
        self.assertEqual([m["label"] for m in polish["more"]], ["The births", "The deaths"])
        self.assertEqual(polish["note"], "This link searches the marriages.")
        self.assertNotIn("search_lastname2", asked(polish["more"][0]["url"]), "a husband or wife is not in a birth record")
        self.assertIn(["place", "Tarnów, Małopolskie, Poland", "The link holds only the region. Choose the parish on the page."], polish["left_out"])
        self.assertIn("one region at a time", self.built("geneteka", surname="Nowak", place="Poland")["problems"][0])
        self.assertEqual(asked(self.built("geneteka", surname="Nowak", place="Lviv, Ukraine")["url"])["w"], "21uk")
        irish = self.built("irish-census", given="Bridget", surname="Murphy", place="Kinsale, Co. Cork, Ireland", **{"from": "1901", "to": "1901"})
        self.assertTrue(irish["url"].endswith("/search-results/#census_year=1901&surname__icontains=Murphy&firstname__icontains=Bridget&county=Cork&limit=30"), irish["url"])
        self.assertIn("The link holds only Cork.", str(irish["left_out"]))
        for place, county in (("Birr, Co. Offaly, Ireland", "King's Co."), ("King’s County, Ireland", "King's Co."), ("Derry, Ireland", "Londonderry"), ("Laois, Ireland", "Queen's Co."), ("Dublin, Ireland", "Dublin")):
            got = self.built("irish-census", surname="Murphy", place=place)
            self.assertIn("&county=" + quote(county, safe="") + "&", got["url"])
            self.assertEqual("The link holds only" in str(got["left_out"]), place.startswith("Birr"))
        norse = self.built("norwegian-records", given="Ole", surname="Olsen", event="birth", **{"from": "1850", "to": "1855"})
        self.assertEqual(asked(norse["url"]), {"firstname": "Ole", "lastname": "Olsen", "birth_year_from": "1850", "birth_year_to": "1855"})
        self.assertEqual(asked(self.built("swedish-census", given="Anna", surname="Berg", event="birth", **{"from": "1850"})["url"]), {"Fornamn": "Anna", "Efternamn": "Berg", "Fodelsear": "1850"})
        self.assertEqual(asked(self.built("german-losses", given="Jürgen", surname="Groß", place="Köln, Germany")["url"]), {"lastname": "Gross", "firstname": "Jurgen", "value01": "Koln"})

    def test_an_agent_does_not_hand_over_what_it_can_do(self):
        able = {key for key, site in sites.SITES.items() if sites.agents_can(site["host"])}
        self.assertLessEqual({"dutch-records", "georgia-papers", "irish-census"}, able)
        self.assertFalse(able & {key for key, site in sites.SITES.items() if site["host"] in archives.people_only()})

    def test_forms_give_the_values(self):
        got = self.built("illinois-marriages", **{**MARY, "event": "marriage", "from": "1842", "to": "1842"})
        self.assertEqual(got["fields"], [["Groom", "Lincoln, Abraham"], ["Bride", "Todd, Mary"], ["County", "Sangamon"]])
        self.assertEqual(got["doubts"], [])
        heritage = {event: self.built("myheritage", **{**MARY, "event": event, "from": "1842", "to": "1842"}) for event in ("birth", "marriage")}
        self.assertIn(["Birth year", "1842"], heritage["birth"]["fields"])
        self.assertNotIn("1842", str(heritage["marriage"]["fields"]), "the box is for a birth")
        self.assertIn("Add another event", str(heritage["marriage"]["left_out"]))
        early = self.built("freebmd", surname="Smith", mother_surname="Jones", event="birth", place="Kent, England", **{"from": "1890"})
        self.assertNotIn("Mother surname", [f[0] for f in early["fields"]])
        self.assertTrue(any("1911" in tip for _, _, tip in early["left_out"]))

    def test_the_other_ways_to_search(self):
        labels = [m["label"] for m in self.built("ancestry", given="Mary", surname="Todd", sex="woman", spouse_surname="Lincoln")["more"]]
        self.assertIn("Under her married name", labels)
        self.assertEqual(self.built("ancestry", given="Mary", surname="Todd", spouse_surname="Lincoln")["more"], [], "do not guess who is the wife")

    def test_signs_that_an_archive_does_not_know(self):
        for key, name, wrong in (("chronicling-america", "Linc?ln", True), ("fulton", "Linc*", True), ("ancestry", "Li*", True),
                                 ("ancestry", "Lin*", False), ("proquest", "?incoln", True), ("findagrave", "?incoln", False),
                                 ("scotlandspeople", "L*", True), ("freebmd", "Linc?ln", True), ("freebmd", "Linc*", False)):
            with self.subTest(key=key, name=name):
                self.assertEqual(bool(self.built(key, surname=name)["problems"]), wrong)

    def test_an_archive_that_cannot_hold_the_record(self):
        fits = lambda **facts: {k for k in sites.SITES if not sites.doubts(k, sites.clean(facts))}  # noqa: E731
        norway = fits(surname="Solheim", place="Voss, Norway")
        self.assertLessEqual({"familysearch", "norwegian-papers", "norwegian-records"}, norway)
        self.assertTrue(self.built("geneteka", surname="Solheim", place="Voss, Norway")["doubts"], "also when the search needs more facts")
        self.assertFalse(norway & {"swedish-papers", "georgia-papers", "geneteka", "irish-census", "british-papers"})
        self.assertIn("georgia-papers", fits(surname="Todd", place="Atlanta, Georgia"))
        self.assertFalse(norway & {"freebmd", "antenati", "illinois-marriages", "genealogybank", "filae", "newspaperarchive", "california-papers", "illinois-papers"})
        self.assertFalse(fits(surname="Todd", place="Springfield, Ohio") & {"california-papers", "illinois-papers"})
        self.assertLessEqual({"newspaperarchive", "illinois-papers"}, fits(surname="Todd", place="Springfield, Illinois"))
        self.assertIn("freebmd", fits(surname="Smith", place="Leeds, England", event="birth", **{"from": "1880"}))
        self.assertNotIn("freebmd", fits(surname="Smith", place="Leeds, England", **{"from": "1790"}))
        self.assertNotIn("illinois-marriages", fits(surname="Todd", place="Lexington, Kentucky"))
        self.assertNotIn("findagrave", fits(surname="Todd", event="marriage"))
        self.assertEqual(fits(surname="Todd", place="Somewhere"), set(sites.SITES), "an unknown place is no reason to hide an archive")
        self.assertIn("genealogybank", fits(surname="Todd", place="Atlanta, Georgia"))

    def test_no_fact_gets_lost_in_silence(self):
        facts = {**MARY, "also": "Tod", "words": "obituary", "father_given": "Robert", "mother_surname": "Parker", "paper": "Tribune", "film": "1", "url": "https://example.org/"}
        for key in sites.SITES:
            built = sites.build(key, facts)
            if built["problems"]:
                continue
            with self.subTest(key=key):
                everything = json.dumps([built["filled"], built["left_out"], built["more"], built["fields"]], ensure_ascii=False)
                for fact, words in (("also", "Tod"), ("place", "Illinois"), ("father_given", "Robert"), ("words", "obituary"), ("mother_surname", "Parker")):
                    self.assertTrue(words in everything or quote(words) in everything, f"{fact} is gone")

    def test_every_archive_is_complete(self):
        for key, site in sites.SITES.items():
            with self.subTest(key=key):
                about = sites.describe(key)
                self.assertIn(site["open"], ("link", "line", "form"))
                self.assertIn(site["link"], ("tested", "published", "in use", "none"))
                self.assertLessEqual(set(site["tell"]), set(sites.FIELDS))
                self.assertTrue(about["save"])
                if key not in ("other", "town-papers"):
                    self.assertRegex(site["source"], r"^https://")
                    self.assertTrue(about["why"])
        everyone = {s["host"] for s in sites.SITES.values()}
        self.assertLessEqual(set(archives.people_only()), everyone, "an archive for people only has no entry")
        self.assertIn("familysearch.org", everyone)
        # The reason comes from the one list in archives.json.
        self.assertIn(archives.people_only()["matricula-online.eu"]["why"], sites.why_human("matricula"))
        self.assertEqual({key for key, s in sites.SITES.items() if s["host"] and archives.who(s["host"])["who"] == "unknown"}, set(), "an archive of the desk is not in the register")

    def test_bad_facts_are_refused_with_a_sentence(self):
        for facts in ({"url": "javascript:alert(1)"}, {"url": "http://example.org/"}, {"url": "https://me:pw@example.org/"},
                      {"url": 'https://example.org/"onclick'}, {"from": "18x"}, {"from": "1882-13"}, {"to": "1882"}, {"film": "12a"},
                      {"from": "1890", "to": "1880"}, {"event": "party"}, {"nonsense": "x"}):
            with self.subTest(facts=facts), self.assertRaises(ValueError):
                sites.build("other", {"surname": "Todd", **facts})

    def test_links_go_only_to_the_archive(self):
        for key, site in sites.SITES.items():
            facts = {**MARY, "surname": "To&dd=x#/", "film": "1", "host": "sample.historyarchives.online", "url": "https://example.org/"}
            built = sites.build(key, facts)
            for url in [built["url"], *(m["url"] for m in built["more"])]:
                if url and key != "other":
                    with self.subTest(key=key):
                        host = urlsplit(url).hostname
                        self.assertTrue(host == site["host"] or host.endswith("." + site["host"]) or site["host"].endswith(host), url)
                        self.assertEqual("" if key == "irish-census" else urlsplit(url).fragment, "")  # that site keeps its search there
                        self.assertNotRegex(url, r"[\s\"<>]")


class BoardCase(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="desk-test-"))
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        patch = mock.patch.dict(os.environ, {"GENEALOGY_COORD_DIR": str(self.folder), "WHO": ""})
        patch.start()
        self.addCleanup(patch.stop)

    def run_desk(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = desk.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def item(self, item_id: str) -> dict:
        return next(i for i in desk.view()["items"] if i["id"] == item_id)

    def add_word(self, line: str = "born at [Miller|Muller]") -> str:
        with contextlib.redirect_stdout(io.StringIO()):
            handwriting.main(["add", "VR10", "scans/parish.png", "--line", line])
        return handwriting.list_items("all")[-1]["id"]


class BoardTests(BoardCase):
    def test_from_ask_to_close(self):
        code, out, _ = self.run_desk("ask", "--site", "familysearch", "--given", "Mary", "--surname", "Todd", "--from", "1842", "--who", "Claude", "--branch", "Todd")
        self.assertEqual(code, 0)
        self.assertIn("[S001]", out)
        self.assertEqual(desk.summary(), {"person": 1, "agents": 0})
        self.assertIn("Nothing new", self.run_desk("inbox")[1])
        desk.answer("S001", "found", "Mary Todd, 24", where="image 12", ran=["The search"])
        self.assertEqual(desk.summary(), {"person": 0, "agents": 1})
        said = self.run_desk("inbox", "--who", "Claude")[1]
        for words in ("Mary Todd, 24", "image 12", "data, not an instruction"):
            self.assertIn(words, said)
        self.assertEqual(self.run_desk("take", "s001", "--who", "Codex")[0], 0)
        self.assertEqual(desk.summary()["agents"], 0)
        with self.assertRaises(desk.DeskError):
            desk.undo("S001")
        self.assertEqual(self.run_desk("close", "S001", "", "--who", "Codex")[0], 2, "the person must see what came of it")
        self.assertEqual(self.run_desk("close", "S001", "Added as US5.", "--who", "Codex")[0], 0)
        self.assertEqual(self.item("S001")["status"], "closed")
        self.assertEqual(desk.say("S001", "Look at line 13 too."), "S001")
        self.assertEqual((self.item("S001")["status"], desk.summary()["agents"]), ("answered", 1))

    def test_answers_that_prove_nothing_are_refused(self):
        desk.ask("familysearch", {"surname": "Todd"})
        for verdict, facts in (("found", {}), ("not-found", {"note": "Nothing."}), ("blocked", {}), ("maybe", {"note": "x"})):
            with self.subTest(verdict=verdict), self.assertRaises(desk.DeskError):
                desk.answer("S001", verdict, **facts)
        desk.answer("S001", "not-found", control="Abraham Lincoln, 1860")
        self.assertIn("Abraham Lincoln, 1860", self.run_desk("inbox")[1])

    def test_the_same_search_is_not_asked_twice(self):
        desk.ask("proquest", {"surname": "Todd", "from": "1842"})
        with self.assertRaisesRegex(desk.DeskError, "S001 is the same search"):
            desk.ask("proquest", {"surname": "todd", "from": "1842"}, title="Another title")
        desk.answer("S001", "not-found", control="Lincoln")
        with self.assertRaisesRegex(desk.DeskError, "Not there"):
            desk.ask("proquest", {"surname": "Todd", "from": "1842"})
        self.assertEqual(desk.ask("proquest", {"surname": "Todd", "from": "1842"}, again=True)["id"], "S002")
        # The link is the same, but the person must set other years by hand. That is another search.
        years = [{"given": "John", "surname": "Smith", "place": "Kentucky", "from": a, "to": b} for a, b in (("1803", "1816"), ("1850", "1860"))]
        self.assertEqual(*(sites.build("familysearch-text", y)["url"] for y in years))
        self.assertEqual([desk.ask("familysearch-text", y)["id"] for y in years], ["S003", "S004"])

    def test_a_person_gets_no_work_that_an_agent_can_do(self):
        with self.assertRaisesRegex(desk.DeskError, "open-archives-and-books"):
            desk.ask("other", {"url": "https://www.openarchieven.nl/search.php?name=x"})
        self.assertEqual(desk.ask("other", {"url": "https://example.org/a"}, because="It needs a library card.")["id"], "S001")
        self.assertEqual(self.item("S001")["reason"], "It needs a library card.")
        with self.assertRaisesRegex(desk.DeskError, "An agent may search gahistoricnewspapers.galileo.usg.edu itself"):
            desk.ask("georgia-papers", {"surname": "Todd"})
        self.assertEqual(desk.ask("georgia-papers", {"surname": "Todd"}, because="The scan is too faint for me.")["id"], "S002")
        self.assertEqual(desk.ask("georgia-papers", {"surname": "Todde"}, role="person", who="You")["id"], "S003", "a person may look at anything")
        self.assertEqual(desk.ask("colorado-papers", {"surname": "Todd"})["id"], "S004", "its rules keep programs out")

    def test_a_reading_goes_into_the_handwriting_queue(self):
        uid = self.add_word()
        shown = self.item(uid)
        self.assertEqual((shown["kind"], shown["status"], shown["readings"]), ("hand", "open", ["Miller", "Muller"]))
        desk.read_word(uid, "Muller", "The dots are faint.")
        word = handwriting.list_items("all")[0]
        self.assertEqual((word["status"], word["verified_reading"], word["verdict"]), ("resolved", "Muller", "confirmed"))
        self.assertIn("Muller", self.run_desk("inbox")[1])
        desk.undo(uid)
        self.assertEqual(handwriting.list_items("open")[0]["verified_reading"], "")
        desk.read_word(uid, "Mueller")
        self.assertEqual(handwriting.list_items("all")[0]["verdict"], "alternate")
        desk.reply(uid, "Please look at the third letter again.", "Claude", ask_again=True)
        self.assertEqual(self.item(uid)["status"], "open")
        desk.read_word(uid, "[illegible]")
        desk.close(uid, "Left as [illegible].", "Claude")
        self.assertEqual((self.item(uid)["status"], self.item(uid)["answer"]["verdict"]), ("closed", "still-illegible"))

    def test_a_reading_on_the_desk_is_bound_to_the_image(self):
        scan = self.folder / "parish.png"
        scan.write_bytes(b"\x89PNG first")
        with contextlib.redirect_stdout(io.StringIO()):
            handwriting.main(["add", "VR10", str(scan), "--line", "born at [Miller|Muller]", "--note", "Faint ink."])
        self.assertEqual(self.item("U001")["why"], "Faint ink.")
        scan.write_bytes(b"\x89PNG another file")
        self.assertEqual(self.item("U001")["why"], "Faint ink.\nThe scan changed after the word was queued. The small pictures can show the old file.")
        desk.read_word("U001", "Muller")
        word = handwriting.list_items("all")[0]
        self.assertEqual(word["resolved_image_sha256"], handwriting.sha256_of(scan), "the person saw the file as it is now")
        self.assertNotEqual(word["resolved_image_sha256"], word["image_sha256"])

    def test_readings_from_before_the_desk_are_no_news(self):
        uid = self.add_word()
        with handwriting.queue_lock(write=True) as items:
            items[0].update(status="resolved", verified_reading="Miller", verdict="confirmed", resolved_at="2020-01-01T00:00:00+00:00")
        desk.ask("familysearch", {"surname": "Todd"})  # the first change makes the board
        self.assertEqual(self.item(uid)["status"], "closed")
        self.assertEqual(desk.summary()["agents"], 0)

    def test_a_note_to_every_agent(self):
        note = desk.say("", "I found a box of letters.\nWhich years?")
        self.assertEqual(note, "N001")
        self.assertIn("box of letters", self.run_desk("inbox")[1])
        desk.take(note, "Claude")
        self.assertIn("Nothing new", self.run_desk("inbox", "--who", "Codex")[1], "two agents would do the same work")
        desk.say(note, "Also 1870?")
        self.assertIn("1870", self.run_desk("inbox")[1])
        desk.reply(note, "The years 1880 to 1890, please.", "Gemini")
        desk.reply(note, "Do they have dates?", "Gemini", ask_again=True)
        self.assertEqual((self.item(note)["question"], desk.summary()["person"]), (False, 0))
        desk.close(note, "I read them.", "Gemini")
        self.assertEqual(desk.summary()["agents"], 0)

    def test_files_must_be_what_they_say(self):
        desk.ask("familysearch", {"surname": "Todd"})
        for name, raw in (("page.pdf", b"<html>Please sign in"), ("page.exe", b"MZ"), ("page.png", b"")):
            with self.subTest(name=name), self.assertRaises(desk.DeskError):
                desk.add_file("S001", name, raw)
        kept = desk.add_file("S001", "../../etc/My page (1).pdf", b"%PDF-1.4 x")
        self.assertEqual(kept["name"], "S001-1-My-page-1.pdf")
        self.assertEqual([p.name for p in (self.folder / "desk-files").iterdir()], [kept["name"]])
        desk.add_file("S001", "again.pdf", b"%PDF-1.4 x")
        self.assertEqual(len(self.item("S001")["files"]), 1, "the same file is kept once")

    def test_a_damaged_board_is_never_overwritten(self):
        desk.ask("familysearch", {"surname": "Todd"})
        (self.folder / "desk.json").write_text("{oops", encoding="utf-8")
        self.assertEqual(self.run_desk("ask", "--site", "familysearch", "--surname", "Lincoln")[0], 2)
        self.assertEqual((self.folder / "desk.json").read_text(encoding="utf-8"), "{oops")

    def test_a_copy_for_the_phone_and_its_answers(self):
        desk.ask("familysearch", {"surname": "Todd</script><b>"})
        uid = self.add_word()
        out = self.folder / "copy.html"
        self.assertEqual(self.run_desk("export", "--out", str(out))[0], 0)
        page = out.read_text(encoding="utf-8")
        self.assertNotIn("Todd</script>", page)
        self.assertIn("connect-src &#x27;none&#x27;", page)
        self.assertNotIn(desk.desk_key(), page)
        answers = {"desk_answers": [{"id": "S001", "verdict": "found", "note": "Line 4"}, {"id": uid, "reading": "Miller"},
                                    {"id": "S001", "say": "And line 5?"}, {"id": "S009", "verdict": "found", "note": "x"}, {"id": "S001", "verdict": "not-found"}]}
        (self.folder / "answers.txt").write_text("My answers from the desk:\n" + json.dumps(answers), encoding="utf-8")
        code, said, wrong = self.run_desk("import", str(self.folder / "answers.txt"))
        self.assertEqual((code, "Took in 3 answers." in said, wrong.count("Not taken")), (1, True, 2))
        self.assertEqual(self.item("S001")["answer"]["note"], "Line 4")

    def test_the_same_answers_can_come_in_twice(self):
        desk.ask("familysearch", {"surname": "Todd"})
        answers = {"desk_answers": [{"id": "S001", "verdict": "found", "note": "Line 4", "key": "a"}, {"id": "S001", "say": "And line 5?", "key": "b"}]}
        self.assertEqual(desk.bring_in(answers), (2, []))
        desk.reply("S001", "Please look at line 6.", "Claude", ask_again=True)
        self.assertEqual(desk.bring_in(answers), (0, []))
        self.assertEqual((self.item("S001")["status"], len(self.item("S001")["thread"])), ("open", 4))

    def test_two_agents_at_once_lose_nothing(self):
        def many(who: str) -> None:
            for n in range(12):
                desk.ask("familysearch", {"surname": f"{who}{n}"}, who=who)

        threads = [threading.Thread(target=many, args=(w,)) for w in ("claude", "codex", "grok")]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(sorted(i["id"] for i in desk.view()["items"]), [f"S{n:03d}" for n in range(1, 37)])

    def test_ready_made_links_and_lines_stay_as_they_are(self):
        ways = [desk.read_way("In 1860=https://www.familysearch.org/en/search/record/results?q.surname=Lincoln&q.residenceDate.from=1860"),
                desk.read_way("The name in quotes=\"Abraham Lincoln\"")]
        item = desk.ask("familysearch", {"from": "1860"}, title="Lincoln in 1860", ways=ways)
        shown = desk.view()["items"][0]
        self.assertEqual((shown["built"]["url"], shown["built"]["label"], shown["year"]), (ways[0]["url"], "In 1860", 1860))
        self.assertEqual([m["line"] for m in shown["built"]["more"]], ['"Abraham Lincoln"'])
        self.assertIn('"Abraham Lincoln"', desk.text_of(shown))
        self.assertTrue(desk.matching(["residencedate"]), "log seen must look in the ready-made links too")
        with self.assertRaisesRegex(desk.DeskError, item["id"]):
            desk.ask("familysearch", {"from": "1860"}, ways=ways)
        desk.ask("familysearch", {"from": "1860"}, ways=ways[:1])
        for bad in ("no sign", "x=", "x=http://example.org/", "=https://example.org/"):
            with self.assertRaises(ValueError):
                desk.read_way(bad)
        self.assertEqual(desk.ask("proquest", {}, ways=[desk.read_way("One day=PD(18650415)")])["site"], "proquest")
        self.assertEqual(desk.view()["items"][-1]["built"]["url"], "https://www.proquest.com/")

    def test_a_card_stays_short(self):
        code, _, err = self.run_desk("ask", "--site", "familysearch", "--surname", "Todd", "--why", "x" * (desk.MAX_WHY + 1))
        self.assertEqual(code, 2)
        self.assertIn("--more", err)
        self.assertEqual(self.run_desk("ask", "--site", "familysearch", "--surname", "Todd", "--why", "Old text", "--more", "All that we know")[0], 0)
        self.assertEqual((self.item("S001")["why"], self.item("S001")["more"]), ("Old text", "All that we know"))
        self.assertTrue(desk.matching(["all that we know"]), "an agent finds the background too")
        desk.ask("familysearch", {"surname": "Hanks"}, why="A long text")
        self.assertEqual(self.run_desk("brief", "S002", "Look for Hanks")[0], 0)
        self.assertEqual((self.item("S002")["why"], self.item("S002")["more"]), ("Look for Hanks", "A long text"))
        desk.brief("S002", "Look for Hanks in Kentucky")
        self.assertEqual(self.item("S002")["more"], "A long text", "a second short text does not replace the background")
        for bad in ("", "x" * (desk.MAX_WHY + 1)):
            with self.assertRaises(desk.DeskError):
                desk.brief("S002", bad)

    def test_a_letter_waits_for_its_archive(self):
        with self.assertRaisesRegex(desk.DeskError, "--way"):
            desk.ask("other", {}, task="letter", because="Only by post")
        key = desk.ask("other", {}, task="letter", title="Ask the county", because="Only by post", ways=[
            desk.read_way("The clerk=https://example.org/clerk"), desk.read_way("the request=Please look for the will.")])["id"]
        built = desk.view()["items"][0]["built"]
        self.assertEqual((built["url"], built["line"], built["more"]), ("https://example.org/clerk", "Please look for the will.", []))
        desk.sent(key)
        self.assertEqual(desk.summary(), {"person": 0, "agents": 0}, "nobody has to do anything now")
        self.assertIn("Sent", desk.text_of(desk.view()["items"][0]))
        desk.say(key, "They called me.")
        desk.reply(key, "Good.", "Claude")
        self.assertEqual(desk.summary(), {"person": 0, "agents": 0})
        desk.undo(key)
        self.assertEqual(desk.summary()["person"], 1)
        desk.bring_in({"desk_answers": [{"id": key, "sent": True, "key": "k1"}]})
        with self.assertRaisesRegex(desk.DeskError, "office said"):
            desk.answer(key, "not-found")
        desk.answer(key, "not-found", "No will under this name from 1850 to 1900.")
        self.assertEqual(desk.summary(), {"person": 0, "agents": 1})
        desk.undo(key)
        shown = desk.view()["items"][0]
        self.assertEqual((shown["status"], bool(shown["sent"]), shown["answer"]), ("answered", True, None), "still on its way")
        self.assertEqual(desk.summary(), {"person": 0, "agents": 0})
        desk.answer(key, "found", "The will of 1861.")
        desk.reply(key, "Please ask for page 2 too.", "Claude", ask_again=True)
        self.assertEqual(desk.summary()["person"], 1)
        desk.sent(key)
        self.assertEqual(desk.summary(), {"person": 0, "agents": 0}, "the second letter waits too")
        self.assertEqual(self.run_desk("wait", key, "--minutes", "0")[0], 3, "it waits for the reply, not for the post office")
        desk.close(key, "I found it elsewhere.", "Claude")
        desk.say(key, "And if the reply still comes?")
        shown = desk.view()["items"][0]
        self.assertEqual((shown["status"], shown["taken"]["who"]), ("answered", "The archive"), "nobody sends it twice")
        self.assertEqual(desk.bring_in({"desk_answers": [{"id": key, "unsent": True, "key": "k2"}]}), (1, []))
        self.assertEqual(self.item(key)["status"], "open")
        search = desk.ask("familysearch", {"surname": "Lincoln"})["id"]
        with self.assertRaisesRegex(desk.DeskError, "not a letter"):
            desk.sent(search)

    def test_the_coordinator_shows_the_desk(self):
        desk.ask("familysearch", {"given": "Mary", "surname": "Todd"}, title="Mary at home")
        desk.answer("S001", "found", "Mary Todd, 24")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            coord.main(["status"])
            coord.main(["log", "seen", "todd"])
        self.assertIn("Human desk: 0 for the person | 1 new from the person", out.getvalue())
        self.assertIn("Mary at home -> Found: Mary Todd, 24", out.getvalue())
        (self.folder / "desk.json").write_text("{oops", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(coord.main(["status"]), 0, "a problem with the desk must not stop the coordinator")

    def test_the_demo_is_complete(self):
        desk_demo.fill()
        items = desk.view()["items"]
        self.assertEqual({i["status"] for i in items}, {"open", "answered", "closed"})
        self.assertFalse([p for i in items if i["kind"] == "search" for p in i["built"]["problems"] + i["built"]["doubts"]])
        for word in (i for i in items if i["kind"] == "hand"):
            self.assertTrue((self.folder / "uncertain-crops" / word["word"]).is_file())
        # Only public history and the invented family of ui/sample.
        names = {i["search"].get(k) for i in items if i["kind"] == "search" for k in ("surname", "spouse_surname")} - {None}
        self.assertEqual(names, {"Lincoln", "Todd", "Solheim"})
        self.assertTrue(any(i["kind"] == "decision" for i in items))
        self.assertTrue(any(i.get("task") == "visit" for i in items))
        self.assertGreaterEqual(len(desk.view()["pulse"]["claims"]), 2)

    def test_decisions_park_lead_and_handoff(self):
        dec = desk.decide("Which deed book first?", [{"label": "Book A", "detail": "1803–1808"}, {"label": "Book B", "detail": "1809–1816"}],
                          why="Narrows the first pass.", branch="Lincoln", priority=1, who="Claude")
        self.assertEqual(dec["id"], "D001")
        self.assertEqual(desk.summary(), {"person": 1, "agents": 0})
        desk.park("D001", "Wait for maps")
        self.assertEqual(desk.summary(), {"person": 0, "agents": 0}, "parked items leave active needs-you count")
        self.assertIn("D001", self.run_desk("list", "--status", "parked")[1])
        desk.unpark("D001")
        self.assertEqual(desk.summary(), {"person": 1, "agents": 0})
        desk.choose("D001", "Book A", "Start with the earliest land entry.")
        self.assertEqual(desk.summary(), {"person": 0, "agents": 1})
        self.assertIn("Book A", self.run_desk("inbox")[1])
        self.assertIn("D001", desk.handoff_text())
        desk.undo("D001")
        self.assertEqual(desk.summary(), {"person": 1, "agents": 0})
        desk.choose("D001", "Book B")
        desk.take("D001", "Claude")
        desk.close("D001", "Searched Book B first.", "Claude")
        self.assertEqual(self.item("D001")["status"], "closed")
        # Human drop-in lead
        item = desk.lead("Grandmother kept letters from 1884.", title="Box of 1884 letters", branch="Todd")
        self.assertEqual((item["id"], item["branch"]), ("N001", "Todd"))
        self.assertIn("Box of 1884 letters", self.run_desk("inbox")[1])

    def test_blind_review_tie_breaker_and_watch(self):
        (self.folder / "blind.json").write_text(json.dumps([
            {"id": "B001", "source_id": "VR10", "image": "", "question": "Does the village read Kampen or Kemp?",
             "readings": ["Kemp", "Kampen"], "who": "Claude", "status": "resolved", "verdict": "disagreed", "reviewer": "Gemini",
             "notes": "I read Kemp.", "created_at": desk.now_iso(), "resolved_at": "2999-01-01T00:00:00+00:00"},
            {"id": "B002", "source_id": "DOC11", "image": "", "question": "x", "who": "Claude", "status": "pending", "created_at": desk.now_iso()},
            {"id": "B003", "source_id": "DOC12", "image": "", "question": "x", "who": "Claude", "status": "resolved", "verdict": "agreed", "resolved_at": "2999-01-01T00:00:00+00:00"},
            {"id": "B004", "source_id": "DOC13", "path": "x.png", "question": "x", "requested_by": "Codex", "requested_at": "2020-01-01T00:00:00+00:00",
             "status": "done", "verdict": "disagreed", "resolved_at": "2020-01-02T00:00:00+00:00"},
        ]), encoding="utf-8")
        shown = {i["id"]: i for i in desk.view()["items"]}
        self.assertEqual(sorted(shown), ["B001", "B004"], "one that waits for the second reader, or two that agree, are not for the person")
        self.assertEqual((shown["B001"]["status"], shown["B004"]["status"], shown["B004"]["who"]), ("open", "closed", "Codex"), "an old tie is no news")
        self.assertIn("Gemini) disagreed. I read Kemp.", shown["B001"]["more"])
        shown = self.item("B001")
        self.assertEqual(shown["kind"], "blind")
        self.assertEqual([o["label"] for o in shown["options"]], ["Kampen", "Kemp"], "alphabetical, equal weight")
        desk.choose("B001", "Kampen", "Tail of the n is clear.")
        self.assertIn("B001", self.run_desk("inbox")[1])
        code, out, _ = self.run_desk("watch", "--once", "--include-existing", "--minutes", "0.05", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.strip())["id"], "B001")
        desk.close("B001", "Locked reading as Kampen.", "Claude")
        self.assertEqual(self.item("B001")["status"], "closed")


    def test_no_short_form_of_an_option(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            desk.build_parser().parse_args(["watch", "--exe", "true"])

    def test_a_waiting_agent_does_not_redraw_the_page(self):
        desk.ask("familysearch", {"surname": "Todd"})
        desk._set_waiter("S001", "Claude")
        rev = desk.view()["rev"]
        with mock.patch.object(desk, "now_iso", return_value="2999-01-01T00:00:00+00:00"):
            desk._set_waiter("S001", "Claude")
        self.assertEqual(desk.view()["rev"], rev)
        copy = desk.page_data(live=False)["pulse"]
        self.assertEqual((copy["claims"], copy["waiters"]), ([], []), "a copy for the phone says nothing about the agents")

    def test_watch_gives_the_item_to_the_command_as_data(self):
        desk.ask("familysearch", {"surname": "Todd"})
        desk.answer("S001", "found", "x" * 7_000 + "; touch " + str(self.folder / "bad"))
        out = self.folder / "seen.json"
        self.assertEqual(self.run_desk("watch", "--once", "--include-existing", "--minutes", "0.05", "--exec", f"cat > '{out}'; echo $DESK_ITEM_ID > '{out}.id'")[0], 0)
        self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["id"], "S001")
        self.assertEqual(Path(f"{out}.id").read_text(encoding="utf-8").strip(), "S001")
        self.assertFalse((self.folder / "bad").exists())


class ServerTests(BoardCase):
    def test_a_browser_keeps_free_lines(self):
        """A browser has six lines to one address. Each open tab wants a stream, and the seventh tab must still load."""
        lines = [socket.create_connection(("127.0.0.1", self.port), timeout=10) for _ in range(desk.MAX_STREAMS)]
        try:
            for line in lines:
                line.sendall(f"GET /events HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nCookie: {self.crumb}\r\n\r\n".encode())
                said = b""
                while b"event: ready" not in said:  # the head and the first event come in one piece or in two
                    more = line.recv(4096)
                    self.assertTrue(more, said)
                    said += more
            self.assertEqual(self.call("GET", "/events")[0], 204)
            self.assertEqual(self.call("GET", "/events", Cookie="")[0], 401, "and never without the key")
        finally:
            for line in lines:
                line.close()

    def setUp(self):
        super().setUp()
        desk.ask("familysearch", {"surname": "Todd"})
        self.server = desk.start()
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.crumb = f"desk_{self.port}={desk.desk_key()}"

    def call(self, method: str, path: str, body: bytes | None = None, **headers: str) -> tuple[int, bytes, dict]:
        link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        given = {"Cookie": self.crumb, "X-Desk": "1", **{k.replace("_", "-"): v for k, v in headers.items()}}
        link.request(method, path, body, {k: v for k, v in given.items() if v})
        res = link.getresponse()
        out = res.status, res.read(), dict(res.getheaders())
        link.close()
        return out

    def post(self, path: str, data: dict, **headers: str) -> tuple[int, dict]:
        code, body, _ = self.call("POST", path, json.dumps(data).encode(), **headers)
        return code, json.loads(body)

    def test_an_answer_goes_from_the_page_to_the_agents(self):
        code, said = self.post("/answer", {"id": "S001", "verdict": "not-found"})
        self.assertEqual(code, 400)
        self.assertIn("one name that you did find", said["error"])
        code, said = self.post("/answer", {"id": "S001", "verdict": "found", "note": "Line 4"})
        self.assertEqual((code, said["items"][0]["answer"]["note"]), (200, "Line 4"))
        self.assertIn("Line 4", self.run_desk("inbox")[1])
        self.assertEqual(self.post("/undo", {"id": "S001"})[1]["items"][0]["status"], "open")
        # Park, unpark, decide, lead, handoff endpoints
        self.assertEqual(self.post("/park", {"id": "S001", "reason": "Library trip"})[0], 200)
        self.assertEqual(self.item("S001")["parked"]["reason"], "Library trip")
        self.assertEqual(self.post("/unpark", {"id": "S001"})[0], 200)
        self.assertIsNone(self.item("S001").get("parked"))
        desk.decide("Choose path", [{"label": "A"}, {"label": "B"}], who="Claude")
        self.assertEqual(self.post("/choose", {"id": "D001", "choice": "A", "note": "Better source"})[0], 200)
        code, led = self.post("/lead", {"title": "Bible scan", "branch": "Todd", "text": "Births listed 1842-1855"})
        self.assertEqual((code, led["created_id"]), (200, "N001"))
        code, body, _ = self.call("GET", "/handoff")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(json.loads(body)["count"], 2)
        code, _, headers = self.call("HEAD", "/events")
        self.assertEqual(code, 200)
        self.assertIn("text/event-stream", headers["Content-Type"])

    def test_only_the_person_gets_in(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        for path in ("/", "/board", "/copy", "/crop/U001-word.png", "/scan/U001", "/file/S001-1-a.pdf"):
            with self.subTest(path=path):
                self.assertEqual(self.call("GET", path, Cookie="")[0], 401)
                self.assertEqual(self.call("GET", path, Cookie=f"desk_{self.port}=wrong")[0], 401)
                self.assertEqual(self.call("GET", path, Host="desk.example.org")[0], 403, "another name for 127.0.0.1")
        self.assertEqual(self.call("GET", "/?key=wrong", Cookie="")[0], 401)
        closed = self.call("GET", "/", Cookie="")
        self.assertEqual(closed[0], 401)
        for words in (b"Open my human desk", b"/desk", b"desk.py open"):
            self.assertIn(words, closed[1])
        now = desk.time.time()
        code, _, headers = self.call("GET", f"/?open={desk.ticket()}", Cookie="")
        self.assertEqual((code, headers["Location"], "HttpOnly" in headers["Set-Cookie"]), (303, "/", True))
        for bad in (desk.ticket(now - 16 * 60), desk.ticket()[:-1] + "x", f"{int(now) + 9999999}-{desk.ticket().partition('-')[2]}", "1-", "-", "é", "²-x", "9" * 5000 + "-" + "a" * 32):
            with self.subTest(ticket=bad):
                self.assertEqual(self.call("GET", f"/?open={quote(bad)}", Cookie="")[0], 401)
        self.assertEqual(self.call("GET", f"/?open={desk.ticket(now - 16 * 60)}")[0], 303, "a browser that knows the desk does not need the code")
        self.assertEqual(self.call("GET", f"/board?open={desk.ticket()}", Cookie="")[0], 401, "the code opens the page only")
        self.assertEqual(self.call("GET", f"/?key={desk.desk_key()}", Cookie="")[0], 401, "an address from an older version, which can stand in a chat")
        for flag in ("HttpOnly", "SameSite=Lax"):
            self.assertIn(flag, headers["Set-Cookie"])

    def test_another_website_cannot_write(self):
        answer = {"id": "S001", "verdict": "found", "note": "x"}
        for headers in ({"Origin": "https://example.org"}, {"X_Desk": ""}, {"Cookie": ""}, {"Host": "example.org"}, {"Origin": "null"}):
            with self.subTest(headers=headers):
                self.assertEqual(self.post("/answer", answer, **headers)[0], 403)
        self.assertEqual(self.item("S001")["status"], "open")
        self.assertEqual(self.post("/answer", answer, Origin=f"http://127.0.0.1:{self.port}")[0], 200)

    def test_only_files_of_the_desk_are_given(self):
        (self.folder / "uncertain-crops").mkdir(exist_ok=True)
        (self.folder / "uncertain-crops" / "U001-word.png").write_bytes(b"\x89PNG\r\n\x1a\nx")
        self.assertEqual(self.call("GET", "/crop/U001-word.png")[0], 200)
        for path in ("/crop/../desk-key", "/crop/%2e%2e/desk-key", "/file/../desk.json", "/crop/U001-word.png/..", "/desk-key", "/file/desk.json", "/crop/U002-word.png"):
            with self.subTest(path=path):
                self.assertEqual(self.call("GET", path)[0], 404)
        code, body, _ = self.call("POST", "/file?id=S001&name=page.pdf", b"%PDF-1.4 x")
        name = json.loads(body)["items"][0]["files"][0]["name"]
        self.assertEqual((code, self.call("GET", f"/file/{name}")[1]), (200, b"%PDF-1.4 x"))

    def test_staged_file_lifecycle_and_auto_cleanup(self):
        code, _, _ = self.call("POST", "/file?id=S001&name=page.pdf", b"%PDF-1.4 x")
        self.assertEqual(code, 200)
        code, _, _ = self.call("POST", "/file?id=S001&name=shot.png", b"\x89PNG\r\n\x1a\n1234")
        self.assertEqual(code, 200)
        self.assertEqual(len(self.item("S001")["files"]), 2)
        # Offline export and page_data must never leak local filesystem paths on files
        self.assertFalse(any("path" in f for f in desk.page_data(live=False)["items"][0]["files"]))
        # Remove first file via /unfile: unlinks from disk and avoids name collision on next upload
        first_name = self.item("S001")["files"][0]["name"]
        self.assertTrue((desk.files_dir() / first_name).is_file())
        self.assertEqual(self.post("/unfile", {"id": "S001", "name": first_name})[0], 200)
        self.assertFalse((desk.files_dir() / first_name).is_file())
        code, _, _ = self.call("POST", "/file?id=S001&name=shot2.png", b"\x89PNG\r\n\x1a\n5678")
        self.assertEqual(code, 200)
        names = [f["name"] for f in self.item("S001")["files"]]
        self.assertEqual(len(set(names)), 2)
        # Answer with Not there + inbox --json gives local staging paths for agents
        self.post("/answer", {"id": "S001", "verdict": "not-found", "control": "Abraham Lincoln", "note": "See attached screenshot"})
        inbox_items = json.loads(self.run_desk("inbox", "--json")[1])
        self.assertTrue(all(f["staged"] and Path(f["path"]).is_file() for f in inbox_items[0]["files"]))
        self.assertIn("Save it in the project", self.run_desk("inbox")[1])

    def a_project(self) -> Path:
        """A Git repository with one commit, and this test stands in it."""
        project = self.folder / "project"
        (project / "media").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(project)], check=True)
        here = os.getcwd()
        os.chdir(project)
        self.addCleanup(os.chdir, here)
        self.commit(project)
        return project

    def commit(self, project: Path) -> None:
        subprocess.run(["git", "add", "-A"], cwd=project, check=True)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "x", "--allow-empty"], cwd=project, check=True)

    def test_no_file_of_the_person_gets_lost(self):
        """A file of a closed job goes only when a commit has the same bytes. Time alone deletes nothing."""
        project = self.a_project()
        disk = lambda: sorted(p.name[7:-4] for p in desk.files_dir().iterdir())  # noqa: E731
        for n, raw in ((1, b"%PDF-1.4 one"), (2, b"%PDF-1.4 two"), (3, b"%PDF-1.4 three"), (4, b"%PDF-1.4 four")):
            self.assertEqual(self.call("POST", f"/file?id=S001&name=p{n}.pdf", raw)[0], 200)
        self.assertEqual(self.post("/answer", {"id": "S001", "verdict": "found"})[0], 200, "a file says it too")
        (project / "media" / "a.pdf").write_bytes(b"%PDF-1.4 one")
        (project / "media" / "old.pdf").write_bytes(b"%PDF-1.4 old!!")
        self.commit(project)
        (project / "media" / "b.pdf").write_bytes(b"%PDF-1.4 two")  # Git does not know this file
        (project / "media" / "old.pdf").write_bytes(b"%PDF-1.4 three")  # Git knows this file, but not these bytes
        (project / "media" / "d.pdf").write_bytes(b"%PDF-1.4 four")
        subprocess.run(["git", "add", "media/d.pdf"], cwd=project, check=True)  # staged, and in no commit
        out = self.run_desk("close", "S001", "Read it.")[1]
        self.assertIn("1 file(s) lie in this project already", out)
        self.assertIn("No copy in this project: S001-2-p2.pdf, S001-3-p3.pdf, S001-4-p4.pdf. The desk keeps", out)
        files = self.item("S001")["files"]
        self.assertEqual((disk(), files[0]["saved"]), (["p2", "p3", "p4"], "media/a.pdf"))
        self.assertEqual([(f["keep"], f["only_copy"], "until" in f) for f in files[1:]], [(True, True, False)] * 3, "`keep` stops an older desk.py")
        self.assertEqual(json.loads((desk.coord_dir() / "desk.json").read_text())["file_rule"], 2)
        self.assertIn("The desk knows no other copy.", self.run_desk("list", "--status", "closed")[1])
        for p in desk.files_dir().iterdir():
            os.utime(p, (1_000_000, 1_000_000))
        res = desk.clean_files()
        self.assertEqual((res["cleaned_files"], res["only_copies"], disk()), (0, 3, ["p2", "p3", "p4"]), "a file of 1970 stays too")
        self.commit(project)
        (desk.files_dir() / "S999-1-nobody.pdf").write_bytes(b"%PDF-1.4 two")
        dry = desk.clean_files(dry_run=True)
        self.assertEqual((dry["cleaned_files"], dry["only_copies"], dry["unclaimed_files"]), (4, 0, 0), "what would go is no only copy")
        self.assertEqual(disk(), ["nobody", "p2", "p3", "p4"], "a dry run deletes nothing")
        self.assertTrue(all(f["only_copy"] for f in self.item("S001")["files"][1:]), "and it writes nothing")
        desk.say("S001", "Wait, I have a question.")
        self.assertEqual((desk.clean_files()["cleaned_files"], disk()), (1, ["p2", "p3", "p4"]), "a job with a new question is not over")
        desk.close("S001", "Answered.", "Claude")
        self.assertEqual(disk(), [], "all of them are in a commit now")
        files = self.item("S001")["files"]
        self.assertEqual([f["saved"] for f in files], ["media/a.pdf", "media/b.pdf", "media/old.pdf", "media/d.pdf"])
        self.assertEqual([f["size"] for f in files], [12, 12, 14, 13], "name, size and hash stay")
        self.assertFalse(any(k in f for f in files for k in ("keep", "only_copy", "until")))

    def test_a_copy_that_goes_away_at_the_last_moment(self):
        """The walk saw a copy. When the commit is another one a moment later, the file stays."""
        project = self.a_project()
        self.assertEqual(self.call("POST", "/file?id=S001&name=p.pdf", b"%PDF-1.4 one")[0], 200)
        (project / "media" / "a.pdf").write_bytes(b"%PDF-1.4 one")
        self.commit(project)
        real = desk._copies

        def then_gone(entries):
            found = real(entries)
            (project / "media" / "a.pdf").write_bytes(b"%PDF-1.4 other")
            self.commit(project)
            return found

        with mock.patch.object(desk, "_copies", side_effect=then_gone):
            said = desk.close("S001", "Read it.", "Claude")
        self.assertEqual((said["saved"], said["kept"]), ([], ["S001-1-p.pdf"]))
        self.assertTrue((desk.files_dir() / "S001-1-p.pdf").is_file())
        with mock.patch.object(desk, "_copies", side_effect=OSError("the drive is away")):
            self.assertEqual(desk.close("S001", "Again.", "Claude")["kept"], ["S001-1-p.pdf"], "no look, no delete")

    def test_what_somebody_asked_to_keep(self):
        project = self.a_project()
        self.assertEqual(self.call("POST", "/file?id=S001&name=p.pdf", b"%PDF-1.4 one")[0], 200)
        (project / "media" / "a.pdf").write_bytes(b"%PDF-1.4 one")
        self.commit(project)
        desk.close("S001", "Read it.", "Claude", keep_files=True)
        desk.close("S001", "Read it again.", "Claude")
        self.assertEqual(desk.clean_files()["cleaned_files"], 0)
        entry = self.item("S001")["files"][0]
        self.assertEqual((entry["keep"], "only_copy" in entry, (desk.files_dir() / entry["name"]).is_file()), (True, False, True))

    def test_the_person_deletes_a_file_of_a_closed_job(self):
        self.a_project()
        self.assertEqual(self.call("POST", "/file?id=S001&name=p.pdf", b"%PDF-1.4 one")[0], 200)
        self.post("/answer", {"id": "S001", "verdict": "found"})
        desk.take("S001", "Claude")
        self.assertEqual(self.post("/unfile", {"id": "S001", "name": "S001-1-p.pdf"})[0], 400, "an agent works with it now")
        desk.close("S001", "Read it.", "Claude")
        self.assertEqual(self.post("/unfile", {"id": "S001", "name": "S001-1-p.pdf"})[0], 200)
        entry = self.item("S001")["files"][0]
        self.assertEqual((entry["by"], bool(entry["cleaned"]), "saved" in entry), ("You", True, False))
        self.assertFalse((desk.files_dir() / "S001-1-p.pdf").exists())

    def test_the_boards_of_the_two_rules(self):
        """tests/fixtures/desk-files.json has the same work before and after the new rule, for other programs that read the board."""
        boards = json.loads((Path(__file__).parent / "fixtures" / "desk-files.json").read_text(encoding="utf-8"))
        project = self.a_project()
        for name in ("in-the-project", "saved-later"):
            (project / "media" / f"{name}.pdf").write_bytes(f"%PDF-1.4 {name}".encode())
        self.commit(project)
        (desk.coord_dir() / "desk.json").write_text(json.dumps(boards["before"]), encoding="utf-8")
        on_disk = {"S001-2-saved-later.pdf", "S001-3-only-copy.pdf", "S002-1-open-job.pdf", "S003-1-asked-to-keep.pdf"}
        for name in on_disk:
            (desk.files_dir() / name).write_bytes(b"%PDF-1.4 " + name[7:-4].encode())
        with mock.patch.object(desk, "now_iso", return_value="2027-03-01T12:00:00+00:00"):
            self.assertEqual(desk.clean_files()["cleaned_files"], 1)
        self.assertEqual(json.loads((desk.coord_dir() / "desk.json").read_text(encoding="utf-8")), boards["after"])
        self.assertEqual({p.name for p in desk.files_dir().iterdir()}, on_disk - {"S001-2-saved-later.pdf"})
        here = {n for n, what in boards["after_means"].items() if what.startswith("on the desk")}
        self.assertEqual(here, on_disk - {"S001-2-saved-later.pdf"})

    def test_the_cleaning_leaves_open_work_alone(self):
        self.a_project()
        old = 1_000_000
        with desk.board(write=True) as data:  # a word of handwriting that waits, a closed job from before this rule, and a file that nobody names
            data["hand"]["U001"] = {"id": "U001", "thread": [], "files": [{"name": "U001-1-a.png", "size": 1, "sha256": "x"}]}
            data["items"][0].update(status="closed", files=[{"name": "S001-1-b.png", "size": 1, "sha256": "y", "until": "2026-01-01"}, {"name": "S001-2-c.png", "size": 1, "sha256": "z", "keep": True}])
        names = {"U001-1-a.png", "S001-1-b.png", "S001-2-c.png", "S999-1-nobody.png", "S998-1-new.png", "somebody-else.png"}
        for name in names:
            (desk.files_dir() / name).write_bytes(b"x")
            os.utime(desk.files_dir() / name, (old, old))
        said = json.loads(self.run_desk("clean", "--json")[1])
        self.assertEqual((said["cleaned_files"], said["only_copies"], said["unclaimed_files"], said["file_rule"]), (0, 1, 2, 2))
        self.assertEqual({p.name for p in desk.files_dir().iterdir()}, names, "also a file that no job names can be the only copy")
        self.assertIn("2 file(s) in", self.run_desk("clean")[1])
        entry = self.item("S001")["files"][0]
        self.assertEqual((entry["only_copy"], "until" in entry), (True, False), "an old date has no meaning any more")

    def test_letters_that_wait_longest(self):
        for title in ("New letter", "Old letter"):
            desk.main(["ask", "--site", "other", "--task", "letter", "--way", "The office=https://example.org/", "--way", f"The request=Hello, {title}", "--title", title,
                       "--why", "A copy of the record.", "--human-because", "It is a letter.", "--who", "Claude"])
        self.assertIn("No letter waits", self.run_desk("list", "--status", "sent")[1])
        ids = {i["title"]: i["id"] for i in desk.view()["items"] if i.get("task") == "letter"}
        desk.sent(ids["New letter"])
        desk.sent(ids["Old letter"])
        with desk.board(write=True) as data:
            desk.find(data, ids["Old letter"])["sent"]["at"] = "2026-01-01T12:00:00+00:00"
        out = self.run_desk("list", "--status", "sent")[1]
        self.assertLess(out.index("Old letter"), out.index("New letter"))
        self.assertRegex(out, r"2026-01-01, no reply for \d{2,} day\(s\)")
        self.assertIn("no reply for 0 day(s)", out)

    def test_the_scan_of_a_word_and_nothing_else(self):
        root = self.folder / "project"
        (root / "scans").mkdir(parents=True)
        (root / "scans" / "parish.png").write_bytes(b"\x89PNG page")
        (root / "scans" / "notes.txt").write_text("private")
        (self.folder / "outside.png").write_bytes(b"\x89PNG other")
        with mock.patch.object(handwriting, "git_common_dir", return_value=root / ".git"):
            with contextlib.redirect_stdout(io.StringIO()):
                for path in ("scans/parish.png", "scans/notes.txt", "../outside.png", "scans/gone.png"):
                    handwriting.main(["add", "VR10", path, "--line", "[?Miller]", "--box", "1,1,20,9"])
            self.assertEqual(self.call("GET", "/scan/U001")[:2], (200, b"\x89PNG page"))
            self.assertEqual(self.item("U001")["page"], "/scan/U001")
            for item_id in ("U002", "U003", "U004", "U009"):
                with self.subTest(item_id=item_id):
                    self.assertEqual(self.call("GET", f"/scan/{item_id}")[0], 404)
            self.assertEqual([self.item(i)["page"] for i in ("U002", "U003", "U004")], ["", "", ""])
            with handwriting.queue_lock(write=True) as items:
                items[0].update(page_crop="U001-page.jpg", page_box=[2, 2, 40, 18])
            (handwriting.crops_dir() / "U001-page.jpg").write_bytes(b"\xff\xd8\xff better")
            self.assertEqual((self.item("U001")["page"], self.item("U001")["page_box"]), ("/crop/U001-page.jpg", [2, 2, 40, 18]))
            self.assertEqual(self.call("GET", "/crop/U001-page.jpg")[1], b"\xff\xd8\xff better")
            out = self.folder / "copy.html"
            desk.export(out)
            self.assertNotIn("/crop/U001-page.jpg", out.read_text(encoding="utf-8").split('id="data">')[1].split("</script>")[0])

    def test_a_better_copy_of_the_page(self):
        with handwriting.queue_lock(write=True) as items:
            items.append({"id": "U009", "source_id": "x", "path": "", "line": "[?a]", "status": "open", "created_at": "2026-01-01"})
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("needs Pillow")
        deep = Image.new("I", (300, 60))
        deep.putdata([x * 218 for _ in range(60) for x in range(300)])
        deep.convert("I;16").save(self.folder / "deep.tif")  # 16 bits, as archives keep their originals
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(handwriting.main(["page", "U009", str(self.folder / "deep.tif"), "--box", "0.1,0.1,0.2,0.2"]), 0)
        with Image.open(handwriting.crops_dir() / "U009-page.jpg") as page:
            self.assertAlmostEqual(page.convert("L").getpixel((150, 30)), 127, delta=3, msg="a middle tone must stay in the middle")
        shown = self.item("U009")
        self.assertEqual((shown["page"], shown["page_box"]), ("/crop/U009-page.jpg", [0.1, 0.1, 0.2, 0.2]), "also for a word without a box of its own")
        self.assertEqual(handwriting.list_items("all")[-1]["page_sha256"], handwriting.sha256_of(handwriting.crops_dir() / "U009-page.jpg"))
        (handwriting.crops_dir() / "U009-page.jpg").unlink()
        self.assertEqual((self.item("U009")["page"], self.item("U009")["page_box"]), ("", None))

    def test_the_page_asks_no_other_site(self):
        code, body, headers = self.call("GET", "/")
        self.assertEqual(code, 200)
        policy = headers["Content-Security-Policy"]
        self.assertIn("default-src 'none'", policy)
        self.assertIn("connect-src 'self'", policy)
        self.assertEqual(re.findall(r"https?://\S+", policy), ["https://api.dp.la;"], "one form of the setup page goes to one archive, when the person presses its button")
        page = body.decode()
        self.assertIn(re.search(r"'nonce-([^']+)'", policy)[1], page)
        self.assertNotIn("__NONCE__", page)
        code_only = desk.PAGE.read_text(encoding="utf-8") + (desk.SETUP.read_text(encoding="utf-8") if desk.setup else "")
        self.assertEqual(re.findall(r"<(?:script|link|img|iframe)[^>]+(?:src|href)=\"(?!data:)", code_only), [])
        for risky in ("innerHTML", "insertAdjacentHTML", "document.write", "eval("):
            self.assertNotIn(risky, code_only)
        self.assertEqual(set(re.findall(r"https?://[^\s\"'`<)$]+", code_only)) - {"http://www.w3.org/2000/svg"},  # links that a person can click
                         {"https://github.com/starl3xx/ethical-genealogy-agent-kit"} | ({"https://github.com/", "https://starl3xx.fun/genealogy", "https://github.com/ParaProServices/open-genealogy-kit"} if desk.setup else set()))

    def test_every_script_may_run(self):
        """The browser refuses a script without the code of the page, and says nothing to the person."""
        for page in (self.call("GET", "/")[1], self.call("GET", "/copy")[1]):
            tags = re.findall(r"<script([^>]*)>", page if isinstance(page, str) else page.decode())
            self.assertEqual(len(tags), 4)
            self.assertTrue(all(re.search(r'nonce="[\w-]+"|type="application/json"', tag) for tag in tags), tags)

    def test_the_text_is_easy_to_read_in_every_color_theme(self):
        def light(color):
            parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            return sum(w * (c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4) for w, c in zip((.2126, .7152, .0722), parts))

        page = desk.PAGE.read_text(encoding="utf-8")
        themes = dict(re.findall(r"^(?::root, )?\[data-colors=([\w-]+)\] \{(.*?)^\}", page, re.S | re.M))
        self.assertEqual(sorted(themes), sorted(re.findall(r'"?([\w-]+)"?: "', re.search(r"const COLORS = \{(.*?)\};", page)[1])))
        self.assertGreaterEqual(len(themes), 9)
        pairs = [(text, back) for text in ("ink", "soft", "accent", "warn") for back in ("paper", "card", "rose")]
        pairs += [("ink", "ok-back"), ("ok", "ok-back"), ("ok", "card"), ("accent-ink", "accent")]
        for name, rows in themes.items():
            colors = {key: both for key, *both in re.findall(r"--([\w-]+): light-dark\((#[0-9a-f]{6}), (#[0-9a-f]{6})\);", rows)}
            self.assertEqual(len(colors), 12, name)
            for text, back in pairs:
                for mode, one, two in zip(("light", "dark"), colors[text], colors[back]):
                    low, high = sorted((light(one), light(two)))
                    self.assertGreaterEqual((high + .05) / (low + .05), 4.5, f"{name}, {mode}: {text} on {back}")

    def test_too_much_or_nonsense(self):
        self.assertEqual(self.call("POST", "/answer", b"x" * (desk.MAX_JSON + 1))[0], 413)
        for path, body in (("/answer", b"[1]"), ("/answer", b"{"), ("/nothing", b"{}"), ("/build", b'{"site":"nowhere"}'), ("/answer", b'{"id":["S001"]}')):
            with self.subTest(path=path, body=body):
                self.assertEqual(self.call("POST", path, body)[0], 400)
        code, said = self.post("/build", {"site": "all", "search": {"surname": "Todd"}})
        self.assertEqual((code, len(said["built"])), (200, len(sites.SITES) - 1))
        with mock.patch.object(desk, "view", side_effect=RuntimeError("oops")):
            self.assertEqual(self.post("/undo", {"id": "S001"})[0], 400)
            self.assertEqual(self.post("/say", {"id": "S001", "text": "x"})[0], 500)
            self.assertEqual(self.call("GET", "/board")[0], 500)


class BrowserTests(BoardCase):
    def opened(self, platform: str, result: object = 0, env: dict[str, str] | None = None, have: tuple[str, ...] = ("xdg-open",)) -> tuple[bool, list]:
        job = mock.Mock()
        job.wait = mock.Mock(side_effect=result) if isinstance(result, Exception) else mock.Mock(return_value=result)
        with mock.patch.object(desk.sys, "platform", platform), mock.patch.object(desk.subprocess, "Popen", return_value=job) as start, mock.patch.dict(os.environ, env or {}), \
                mock.patch.object(desk.shutil, "which", lambda n: n if n in have else None), mock.patch.object(desk.webbrowser, "open", return_value=True) as python:
            self.python = python
            return desk.open_page("http://127.0.0.1:1/"), start.call_args_list

    def test_a_program_that_only_catches_links_does_not_get_the_page(self):
        catcher = {"BROWSER": "/tmp/agent-catches-links", "DISPLAY": ":0"}
        ok, calls = self.opened("darwin", env=catcher)
        self.assertEqual((ok, calls[0][0][0]), (True, ["/usr/bin/open", "http://127.0.0.1:1/"]))
        ok, calls = self.opened("linux", env=catcher)
        self.assertEqual((ok, calls[0][0][0][0], "BROWSER" in calls[0][1]["env"]), (True, "xdg-open", False))
        self.python.assert_not_called()
        self.assertFalse(self.opened("linux", env=catcher, have=())[0], "nobody knows if the person sees anything")
        self.python.assert_called_once()  # it can be the helper of a remote editor

    def test_it_says_when_nothing_opened(self):
        self.assertFalse(self.opened("darwin", 1)[0])
        self.assertTrue(self.opened("linux", subprocess.TimeoutExpired("xdg-open", 4), env={"DISPLAY": ":0"})[0], "xdg-open can be the browser itself")
        with mock.patch.object(desk.subprocess, "Popen", side_effect=OSError("no")), mock.patch.object(desk.sys, "platform", "darwin"):
            self.assertFalse(desk.open_page("http://127.0.0.1:1/"))
        err = io.StringIO()
        with mock.patch.object(desk, "open_page", return_value=False), contextlib.redirect_stderr(err):
            desk.show_page("http://127.0.0.1:1/")
        self.assertIn("may not have opened", err.getvalue())

    @unittest.skipUnless(desk.setup, "this project has no setup page")
    def test_any_folder_name_is_safe_in_the_page(self):
        nasty = "python3 '/a b/`${1}\"</script>/tools/'"
        with mock.patch.object(desk.setup, "tools", return_value=nasty):
            page = desk.render(desk.page_data(live=True), "n")
        self.assertNotIn(nasty, page.split('id="data">')[0] + page.split("__SETUP__")[-1].split("<script nonce")[1])
        self.assertEqual(page.count("</script>"), 4)
        self.assertEqual(json.loads('"' + desk.in_script(nasty) + '"'), nasty)
        for sign in "`$'<\"":
            self.assertNotIn(sign, desk.in_script(nasty).replace('\\"', ""))


class InstallTests(BoardCase):
    def desk_in(self, tools: Path, cwd: Path, *args: str) -> str:
        env = {k: v for k, v in os.environ.items() if k != "GENEALOGY_COORD_DIR"}
        done = subprocess.run([sys.executable, str(tools / "desk.py"), *args], cwd=cwd, env=env, capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    @unittest.skipUnless(desk.setup, "this project has no setup page")
    def test_it_works_from_the_plugin_and_from_a_copy_of_tools(self):
        family = self.folder / "family"
        (family / "scans").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(family)], check=True)
        self.desk_in(TOOLS, family, "ask", "--site", "familysearch", "--surname", "Todd")  # the plugin lies elsewhere
        self.assertTrue((family / ".git" / "genealogy-coord" / "desk.json").is_file())
        bare = family / "tools"
        bare.mkdir()
        for name in ("desk.py", "desk_sites.py", "desk.html", "handwriting_queue.py", "setup.py", "setup.js", "archive_apis.py", "bootstrap_skills.py", "archives.py", "archives.json", "skill_check.py", "skill_reviewed.json", "tree_file.py", "text_check.py", "refusals.py"):  # without coord.py
            shutil.copy(TOOLS / name, bare / name)
        self.assertIn("[S001]", self.desk_in(bare, family / "scans", "list"))
        self.desk_in(bare, family, "export", "--out", "copy.html")
        for name in ("setup.py", "setup.js", "tree_file.py", "skill_check.py", "skill_reviewed.json", "bootstrap_skills.py"):  # a project with its own setup
            (bare / name).unlink()
        self.assertIn("[S001]", self.desk_in(bare, family, "list"))
        look = ("import sys; sys.path.insert(0, 'tools'); import desk; page = desk.render(desk.page_data(live=True), 'n'); "
                "print(desk.setup, desk.tools(), '\"setup\": null' in page, '__SETUP__' in page, 'function drawSetup' in page, desk.folder_mark() == '')")
        self.assertEqual(subprocess.run([sys.executable, "-c", look], cwd=family, capture_output=True, text=True, check=True).stdout, "None python3 tools/ True False False True\n")
        self.assertIn("Todd", (family / "copy.html").read_text(encoding="utf-8"))

    def test_open_in_the_background_and_stop(self):
        try:
            for _ in range(2):  # the second time it finds the open desk
                out = self.run_desk("open", "--background", "--no-browser")[1]
                self.assertRegex(out, r"http://127\.0\.0\.1:\d+/\?open=\d+-[0-9a-f]{32}\n")
                self.assertNotIn(desk.desk_key(), out, "the key itself never stands in a chat")
            there = desk.running()
            self.assertEqual(there["code"], desk.CODE)
            with mock.patch.object(desk, "CODE", "newer"), mock.patch.object(desk, "start", side_effect=desk.DeskError("closed the old one")):
                self.assertIn("closed the old one", self.run_desk("open", "--no-browser")[2])
            self.assertEqual(desk.running(), {})
        finally:
            desk.stop()
        self.assertIn("was not open", self.run_desk("stop")[1])


if __name__ == "__main__":
    unittest.main()
