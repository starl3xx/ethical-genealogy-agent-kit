#!/usr/bin/env python3
"""Setup: where the family lived, the skills for it, the free archive keys, and the rules (stdlib Python 3.10+).

For the person, on one page in the browser (the same page as the human desk):
  python3 tools/setup.py open                     (--step keys: at the keys)

For an agent, which can do all of it except the keys:
  python3 tools/setup.py areas                    the places and subjects to choose from
  python3 tools/setup.py choose us nl news        choose them
  python3 tools/setup.py skills                   put the skills for them in this folder
  python3 tools/setup.py rules                    write AGENTS.md, if this folder has none (--add: add them to yours)
  python3 tools/setup.py guard on|off             stop web requests to archives for people only (guard.py; --for codex|hermes|gemini)
  python3 tools/setup.py status                   what works now, and what is missing (never a key)
  python3 tools/setup.py check nara               ask one archive if it accepts the saved key

A key never goes into a chat, a command or Git. The person pastes it on the page, or types it after
`python3 tools/setup.py key nara` in their own terminal. It is kept in `.env`, which only they can read.
The choices are in `setup.json` in the shared coordinator folder. That file holds no key and no address.
"""
from __future__ import annotations

import argparse
import contextlib
import functools
import getpass
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Iterator

sys.path.insert(0, str(Path(__file__).resolve().parent))
import archive_apis  # noqa: E402
import bootstrap_skills as bootstrap  # noqa: E402
import tree_file  # noqa: E402
from handwriting_queue import coord_dir, now_iso  # noqa: E402

try:
    import fcntl
except ImportError:
    fcntl = None  # type: ignore[assignment]

KIT = Path(__file__).resolve().parents[1]


class SetupError(ValueError):
    """A sentence that the person or the agent can act on."""


# ---------------------------------------------------------------------------
# Places and subjects, and the skills for them
# ---------------------------------------------------------------------------
# The skills come from the projects that bootstrap_skills.py pins to one commit.
SKILLS: dict[str, tuple[str, str]] = {
    "family-interview-to-tree": ("From an interview to a tree", "Turns what a relative said into proposals, each with its source."),
    "genealogy-evidence-review": ("Is this the same person?", "Weighs the records for one question, and says what is still open."),
    "ashkenazi-genealogy": ("Ashkenazi names and records", "Names that changed at each border, and records before 1835."),
    "paper-trail": ("Paper trail", "Asks you first, then keeps a log of every search."),
    "genealogy-research": ("Proof and old handwriting", "How sure is a link between two people? And no guessed words."),
    "archive-checklists": ("Checklists by country", "Which records to look at, and in which order."),
    "evidence-citation-and-gps-proof-writer": ("Sources and proof", "Writes citations and checks a family file for errors."),
    "open-archives-and-books": ("Open archives and books", "Fourteen free archives that need no key."),
    "us-vital-census-bridge": ("U.S. census and vital records", "The 1950 census, and certificates that states publish."),
    "colonial-american-and-us-state-records": ("Colonial America and the states", "What each colony and state kept, from 1607."),
    "appalachian-melungeon-scots-borderer-and-southern-us-genealogy": ("Appalachia and the South", "What is left where the courthouse burned."),
    "african-american-and-african-diaspora-genealogy": ("African American families", "How to get past the census of 1870."),
    "indigenous-native-american-and-first-nations-genealogy": ("Native nations", "Rolls, allotments and schools, with respect for each nation."),
    "canadian-australian-nz-commonwealth-genealogy": ("Canada, Australia and New Zealand", "Newspapers, wills and people who came by ship."),
    "quebecois-acadian-cajun-and-metis-francophone-americas-genealogy": ("French North America", "Quebec, Acadia, Louisiana and the Métis."),
    "latin-american-caribbean-and-hispanic-genealogy": ("Latin America", "Two surnames, church books and civil records."),
    "brazilian-mexican-and-andean-indigenous-mestizo-genealogy": ("Mexico, the Andes and Brazil", "Records of the colonies and of Indigenous towns."),
    "caribbean-west-indian-and-creole-genealogy": ("The Caribbean", "Each island, by the country that ruled it."),
    "uk-england-wales-scotland-genealogy": ("England, Wales and Scotland", "How to read the indexes of births, marriages and deaths."),
    "scottish-highland-gaelic-welsh-cornish-and-manx-celtic-genealogy": ("Highlands, Wales, Cornwall and Man", "Names that change with each generation."),
    "irish-catholic-and-all-ireland-32-county-genealogy": ("Ireland, all 32 counties", "Catholic registers, townlands and what survived 1922."),
    "ulster-scots-genealogy": ("Ulster Scots", "Wills, deeds and gravestones of the north."),
    "dutch-flemish-benelux-genealogy": ("Netherlands, Belgium and Luxembourg", "Church books, newspapers and names from the father."),
    "french-belgian-francophone-genealogy": ("France", "Departments, parish books and the list of deaths."),
    "german-austrian-swiss-dach-genealogy": ("Germany, Austria and Switzerland", "Old scripts, village books and towns that moved."),
    "nordic-scandinavian-genealogy": ("Sweden, Norway, Denmark and Iceland", "Censuses, farm names and lists of emigrants."),
    "finnish-sami-baltic-finnic-and-arctic-indigenous-genealogy": ("Finland, Sápmi and the Arctic", "Church books, Karelia and Greenland."),
    "italian-state-archives-genealogy": ("Italy", "Which village does a surname come from?"),
    "iberian-spanish-portuguese-genealogy": ("Spain and Portugal", "Also the Azores, Madeira and the Canary Islands."),
    "greek-balkan-and-mediterranean-genealogy": ("Greece, the Balkans and Malta", "Also Cyprus and Asia Minor."),
    "polish-ukrainian-czech-central-european-genealogy": ("Poland, Czechia and Slovakia", "Three empires, and the books that each one kept."),
    "hungarian-romanian-moldovan-and-carpathian-genealogy": ("Hungary, Romania and Moldova", "Also Transylvania and the Danube Swabians."),
    "russian-ukrainian-belarusian-and-baltic-genealogy": ("Russia, Ukraine, Belarus and the Baltics", "Revision lists and church books."),
    "ashkenazi-pale-galicia-litvak-jewish-genealogy": ("Ashkenazi families", "The Pale of Settlement, Galicia, Lithuania and Poland."),
    "sephardic-maghrebi-mizrahi-jewish-genealogy": ("Sephardic and Mizrahi families", "Other names, other records, other roads."),
    "persian-azerbaijani-caucasus-jewish-genealogy": ("Jewish families of Persia and the Caucasus", "From Baku to Shiraz."),
    "jewish-holocaust-and-diaspora-genealogy": ("Holocaust and diaspora", "Finding people, and what happened to them."),
    "romani-sinti-and-irish-traveller-genealogy": ("Roma, Sinti and Travellers", "Without the prejudice of the old records."),
    "arab-levantine-egyptian-gulf-and-maghreb-genealogy": ("Arab countries", "From Lebanon and Egypt to Morocco."),
    "armenian-assyrian-and-caucasus-peoples-genealogy": ("Armenians, Assyrians and the Caucasus", "Records from before and after 1915."),
    "middle-eastern-armenian-romani-and-post-soviet-genealogy": ("Displaced families", "People without papers, and families that borders split."),
    "turkish-kurdish-persian-afghan-and-central-asian-genealogy": ("Turkey, Iran and Central Asia", "Ottoman registers and names before surnames."),
    "sub-saharan-african-and-horn-of-africa-genealogy": ("Africa south of the Sahara", "Family lines that people tell, and written records."),
    "indian-south-asian-genealogy": ("India, Pakistan and Bangladesh", "Also the people who went to Fiji, Suriname and Trinidad."),
    "south-asian-subgroups-sikh-pakistani-bangladeshi-nepali-srilankan-genealogy": ("Punjab, Nepal and Sri Lanka", "Sikh families, and villages that moved in 1947."),
    "chinese-taiwanese-and-overseas-huaqiao-genealogy": ("China and Taiwan", "Clan books, and Chinese families in other countries."),
    "japanese-okinawan-and-korean-genealogy": ("Japan and Korea", "Family registers, also for adopted Koreans."),
    "thai-lineage-genealogy": ("Thailand", "House registers, and surnames since 1913."),
    "vietnamese-filipino-indonesian-and-se-asian-genealogy": ("Southeast Asia", "Vietnam, the Philippines, Indonesia, Laos and Cambodia."),
    "pacific-islander-polynesian-micronesian-melanesian-genealogy": ("Pacific Islands", "Land courts, titles and old newspapers in Hawaiian."),
    "historic-newspaper-ocr-and-obituary-mining": ("Old newspapers", "Finds a name also where the computer read it wrong."),
    "migration-ship-manifests-and-border-crossings": ("Ships and borders", "Passenger lists, and what the marks on them mean."),
    "immigrant-name-change-forensics": ("Changed names", "When did the name change, and where?"),
    "surname-reverse-engineering": ("Spellings of a surname", "All the ways in which a clerk may have written it."),
    "military-service-and-pension-forensics": ("War service", "Service papers, pensions and burned files."),
    "land-probate-and-fan-club-archaeology": ("Land, wills and neighbors", "The people around a person lead to that person."),
    "cemetery-headstone-and-burial-forensics": ("Graves", "Signs on stones, and birth dates from an age."),
    "paleography-calendar-and-historical-currency": ("Old dates, words and money", "Two calendars, and causes of death that have other names now."),
    "historical-geopolitics-and-place-name-resolver": ("Places that changed", "Which country and county was this town in, in that year?"),
    "oral-history-heirloom-and-photo-dating": ("Photos and stories", "How old is this photo? What to ask a grandparent."),
    "dna-genetic-genealogy-methodology": ("DNA matches", "What a shared number can mean, and what it cannot."),
    "adoptee-foundling-orphan-train-and-unknown-parentage-genealogy": ("Adoption and unknown parents", "Orphan trains, homes and closed files."),
    "slavery-indenture-convict-and-forced-labor-genealogy": ("Slavery and forced labor", "Eight systems, and the records that name people."),
    "family-reunification-and-tracing-bridge": ("Families that were separated", "Where to ask about relatives lost in war or flight."),
    "amish-mennonite-quaker-huguenot-and-religious-minorities-genealogy": ("Quakers, Mennonites and Huguenots", "Meeting books and church letters."),
}
ALWAYS = ["paper-trail", "genealogy-research", "archive-checklists", "evidence-citation-and-gps-proof-writer", "open-archives-and-books"]
NOT_CUTH = {"paper-trail": "paper-trail", "genealogy-research": "genealogy-research", "archive-checklists": "autoresearch-genealogy",
            "family-interview-to-tree": "interview-and-evidence", "genealogy-evidence-review": "interview-and-evidence", "ashkenazi-genealogy": "ashkenazi-method"}

_US, _UK = "us-vital-census-bridge", "uk-england-wales-scotland-genealogy"
# key: (label, group, skills)
AREAS: dict[str, tuple[str, str, list[str]]] = {
    "us": ("United States", "North America", [_US, "colonial-american-and-us-state-records"]),
    "south": ("Appalachia and the South", "North America", [_US, "appalachian-melungeon-scots-borderer-and-southern-us-genealogy"]),
    "nyc": ("New York City", "North America", [_US, "colonial-american-and-us-state-records"]),
    "black": ("African American", "North America", [_US, "african-american-and-african-diaspora-genealogy"]),
    "native": ("Native nations", "North America", ["indigenous-native-american-and-first-nations-genealogy"]),
    "ca": ("Canada", "North America", ["canadian-australian-nz-commonwealth-genealogy"]),
    "qc": ("French Canada and Louisiana", "North America", ["quebecois-acadian-cajun-and-metis-francophone-americas-genealogy"]),
    "latin": ("Mexico, Central and South America", "Latin America", ["latin-american-caribbean-and-hispanic-genealogy", "brazilian-mexican-and-andean-indigenous-mestizo-genealogy"]),
    "carib": ("Caribbean", "Latin America", ["caribbean-west-indian-and-creole-genealogy"]),
    "uk": ("England and Wales", "Europe", [_UK]),
    "scot": ("Scotland", "Europe", [_UK, "scottish-highland-gaelic-welsh-cornish-and-manx-celtic-genealogy"]),
    "ie": ("Ireland", "Europe", ["irish-catholic-and-all-ireland-32-county-genealogy", "ulster-scots-genealogy"]),
    "nl": ("Netherlands and Belgium", "Europe", ["dutch-flemish-benelux-genealogy"]),
    "fr": ("France", "Europe", ["french-belgian-francophone-genealogy"]),
    "de": ("Germany, Austria, Switzerland", "Europe", ["german-austrian-swiss-dach-genealogy"]),
    "nordic": ("Sweden, Norway, Denmark, Iceland", "Europe", ["nordic-scandinavian-genealogy"]),
    "fi": ("Finland and Sápmi", "Europe", ["finnish-sami-baltic-finnic-and-arctic-indigenous-genealogy", "nordic-scandinavian-genealogy"]),
    "it": ("Italy", "Europe", ["italian-state-archives-genealogy"]),
    "es": ("Spain and Portugal", "Europe", ["iberian-spanish-portuguese-genealogy"]),
    "gr": ("Greece, the Balkans, Malta", "Europe", ["greek-balkan-and-mediterranean-genealogy"]),
    "pl": ("Poland, Czechia, Slovakia", "Europe", ["polish-ukrainian-czech-central-european-genealogy"]),
    "hu": ("Hungary, Romania, Moldova", "Europe", ["hungarian-romanian-moldovan-and-carpathian-genealogy"]),
    "ru": ("Russia, Ukraine, the Baltics", "Europe", ["russian-ukrainian-belarusian-and-baltic-genealogy"]),
    "ashkenazi": ("Ashkenazi Jewish", "Peoples in many countries", ["ashkenazi-pale-galicia-litvak-jewish-genealogy", "ashkenazi-genealogy", "jewish-holocaust-and-diaspora-genealogy"]),
    "sephardic": ("Sephardic and Mizrahi Jewish", "Peoples in many countries", ["sephardic-maghrebi-mizrahi-jewish-genealogy", "persian-azerbaijani-caucasus-jewish-genealogy", "jewish-holocaust-and-diaspora-genealogy"]),
    "roma": ("Roma, Sinti and Travellers", "Peoples in many countries", ["romani-sinti-and-irish-traveller-genealogy"]),
    "arab": ("Arab countries", "Middle East and Africa", ["arab-levantine-egyptian-gulf-and-maghreb-genealogy"]),
    "arm": ("Armenia and the Caucasus", "Middle East and Africa", ["armenian-assyrian-and-caucasus-peoples-genealogy", "middle-eastern-armenian-romani-and-post-soviet-genealogy"]),
    "tr": ("Turkey, Iran, Central Asia", "Middle East and Africa", ["turkish-kurdish-persian-afghan-and-central-asian-genealogy"]),
    "africa": ("Africa south of the Sahara", "Middle East and Africa", ["sub-saharan-african-and-horn-of-africa-genealogy"]),
    "in": ("India, Pakistan, Sri Lanka, Nepal", "Asia and the Pacific", ["indian-south-asian-genealogy", "south-asian-subgroups-sikh-pakistani-bangladeshi-nepali-srilankan-genealogy"]),
    "cn": ("China and Taiwan", "Asia and the Pacific", ["chinese-taiwanese-and-overseas-huaqiao-genealogy"]),
    "jp": ("Japan and Korea", "Asia and the Pacific", ["japanese-okinawan-and-korean-genealogy"]),
    "th": ("Thailand", "Asia and the Pacific", ["thai-lineage-genealogy"]),
    "sea": ("Vietnam, Philippines, Indonesia", "Asia and the Pacific", ["vietnamese-filipino-indonesian-and-se-asian-genealogy"]),
    "anz": ("Australia and New Zealand", "Asia and the Pacific", ["canadian-australian-nz-commonwealth-genealogy"]),
    "pacific": ("Pacific Islands", "Asia and the Pacific", ["pacific-islander-polynesian-micronesian-melanesian-genealogy"]),
    "news": ("Old newspapers", "Subjects", ["historic-newspaper-ocr-and-obituary-mining"]),
    "ships": ("Ships and changed names", "Subjects", ["migration-ship-manifests-and-border-crossings", "immigrant-name-change-forensics", "surname-reverse-engineering"]),
    "war": ("War service", "Subjects", ["military-service-and-pension-forensics"]),
    "land": ("Land, wills and neighbors", "Subjects", ["land-probate-and-fan-club-archaeology"]),
    "graves": ("Graves", "Subjects", ["cemetery-headstone-and-burial-forensics"]),
    "script": ("Old handwriting and dates", "Subjects", ["paleography-calendar-and-historical-currency"]),
    "borders": ("Places that changed country", "Subjects", ["historical-geopolitics-and-place-name-resolver"]),
    "photos": ("Photos and family stories", "Subjects", ["oral-history-heirloom-and-photo-dating", "family-interview-to-tree"]),
    "proof": ("Is this the same person?", "Subjects", ["genealogy-evidence-review"]),
    "dna": ("DNA matches", "Subjects", ["dna-genetic-genealogy-methodology"]),
    "adopted": ("Adoption and unknown parents", "Subjects", ["adoptee-foundling-orphan-train-and-unknown-parentage-genealogy"]),
    "slavery": ("Slavery and forced labor", "Subjects", ["slavery-indenture-convict-and-forced-labor-genealogy"]),
    "lost": ("Relatives lost in war or flight", "Subjects", ["family-reunification-and-tracing-bridge"]),
    "faith": ("Quakers, Mennonites, Huguenots", "Subjects", ["amish-mennonite-quaker-huguenot-and-religious-minorities-genealogy"]),
}
_AMERICA = ["us", "south", "nyc", "black", "native"]
_EUROPE = [k for k, (_, group, _s) in AREAS.items() if group == "Europe"] + ["ashkenazi", "sephardic", "roma"]

# What works before the first key. (name, what it holds, areas or [] for all, a sentence to try it with)
DOORS: list[tuple[str, str, list[str], str]] = [
    ("Fire insurance maps", "50,600 Sanborn maps of American towns, house by house.", _AMERICA + ["land"],
     "Find the Sanborn fire insurance maps of Springfield, Illinois, and tell me which years there are."),
    ("Old American newspapers", "The text of Chronicling America, 1770 to 1964, from Harvard’s AmericanStories.", _AMERICA + ["news"],
     "Look for Mary Todd Lincoln in the AmericanStories newspapers of July 1882."),
    ("The 1950 census", "Every page, from the National Archives.", _AMERICA,
     "Find the 1950 census pages of Springfield, Illinois, for the surname that I give you."),
    ("Dutch and Belgian records", "Open Archives: births, marriages, deaths and church books.", ["nl"],
     "Look in Open Archives for a marriage in Leiden in 1850, and show me what the record says."),
    ("Dutch newspapers", "Delpher, from the Royal Library, 1618 to 1995.", ["nl", "news"],
     "Look in Delpher for a family notice from Haarlem in 1890."),
    ("British and Irish notices", "The Gazette: estates, debts and officers since 1665.", ["uk", "scot", "ie", "land", "war"],
     "Look in The Gazette for notices about an estate in Whitby around 1900."),
    ("Norwegian censuses", "Digitalarkivet: censuses of 1801 to 1920 and church books.", ["nordic", "fi"],
     "Find a farm in Voss in the Norwegian census of 1865."),
    ("New Zealand newspapers", "Papers Past, through DigitalNZ.", ["anz", "ca", "news"],
     "Look in Papers Past for a ship that came to Lyttelton in 1875."),
    ("Family books", "The catalog of the Library of Congress.", [],
     "Which family histories about the Todd family does the Library of Congress have?"),
    ("Old books, every page", "County histories and directories in the Internet Archive.", [],
     "Find a county history of Sangamon County, Illinois, that I can search inside."),
]

# ---------------------------------------------------------------------------
# The free keys. The facts about each form were read on the archive's own page.
# ---------------------------------------------------------------------------
# {first} {last} {name} {email} {use}: the page fills these in. They stay in the person's browser.
KEYS: dict[str, dict[str, Any]] = {
    "dpla": {
        "env": "DPLA_API_KEY", "name": "Digital Public Library of America", "short": "DPLA", "areas": _AMERICA + ["news", "land", "photos"],
        "gives": "Libraries, museums and archives in every U.S. state, with one search.", "time": "1 minute", "how": "post",
        "url": "https://api.dp.la/v2/api_key/", "button": "Ask for the key",
        "after": "A page with one line of text opens. DPLA sends the key to your email. Look in the spam folder too.",
        "looks": "32 letters and numbers", "shape": r"[0-9a-fA-F]{32}", "home": "https://pro.dp.la/developers",
    },
    "nara": {
        "env": "NARA_API_KEY", "name": "U.S. National Archives", "short": "National Archives", "areas": _AMERICA + ["war", "ships", "land"],
        "gives": "War pensions, immigration files, draft cards and censuses. 10,000 searches a month.", "time": "2 minutes, then you wait for an answer", "how": "mail",
        "to": "Catalog_API@nara.gov", "subject": "Request for a Catalog API key (read-only)",
        "body": "Hello,\n\nPlease send me a read-only API key for the National Archives Catalog.\n\nI use it for this: {use}.\nMy email address: {email}\n\nI have read the terms for the Catalog API. My tool stays under the limit of 10,000 queries a month.\n\nThank you,\n{name}",
        "after": "A person at the National Archives answers. A key that nobody uses for 12 months is switched off.",
        "looks": "", "shape": "", "home": "https://www.archives.gov/research/catalog/help/api",
    },
    "loc": {
        "env": "LOC_USER_AGENT", "name": "Library of Congress website", "short": "Library of Congress", "areas": _AMERICA + ["news"],
        "gives": "Newspaper pages and photos straight from www.loc.gov. Most of the Library works without this.", "time": "2 minutes, then you wait for an answer", "how": "mail",
        "to": "compdataservices@ask.loc.gov", "subject": "Request for a loc.gov JSON API User-Agent exception (non-commercial research)",
        "body": "Hello Computational Data Services team,\n\nI use the www.loc.gov JSON API (?fo=json, with Chronicling America) for this: {use}. My requests now receive HTTP 403 (cf-mitigated: challenge).\n\nCould you please give me a User-Agent value that your site accepts?\nMy tool makes at most 1 request in 5 seconds, and stops for an hour after any HTTP 403 or 429.\n\nMy email address: {email}\n\nThank you,\n{name}",
        "after": "Send it once, and wait. The Library answers with a line such as “you@example.com a1b2c3”. Paste the whole line. The web form said on 28 December 2026 that it is temporarily unavailable.",
        "other": ["Is the web form open again?", "https://ask.loc.gov/dataservices"],
        "looks": "your email address, a space, and a code", "shape": r"\S+@\S+\s+\S+", "home": "https://www.loc.gov/apis/json-and-yaml/working-within-limits/",
    },
    "govinfo": {
        "env": "GOVINFO_API_KEY", "alt": "DATA_GOV_API_KEY", "name": "Laws and papers of Congress", "short": "GovInfo", "areas": _AMERICA + ["war", "land"],
        "gives": "Congress gave pensions and land to single people, by name. Reports back to 1817.", "time": "1 minute", "how": "form",
        "url": "https://api.data.gov/signup/", "button": "Open the form",
        "fields": [["First Name", "{first}"], ["Last Name", "{last}"], ["Email", "{email}"], ["How will you use the APIs?", "{use}"]],
        "after": "The key comes at once, on the page or by email.",
        "looks": "40 letters and numbers", "shape": r"[A-Za-z0-9]{40}", "home": "https://api.data.gov/docs/",
    },
    "nypl": {
        "env": "NYPL_API_TOKEN", "name": "New York Public Library", "short": "New York Public Library", "areas": ["nyc"],
        "gives": "Directories, property maps and photos of New York and Brooklyn.", "time": "3 minutes", "how": "form",
        "url": "https://api.repo.nypl.org/sign_up", "button": "Open the form",
        "fields": [["Username", "", "Choose one"], ["Password", "", "Choose a new one, and keep it in your password manager"], ["Email", "{email}"],
                   ["Application Name", "Family history research"], ["Application Description", "{use}"]],
        "after": "Read the terms and tick the box. When you have signed in, the site shows your token.",
        "looks": "", "shape": "", "home": "https://api.repo.nypl.org/",
    },
    "europeana": {
        "env": "EUROPEANA_API_KEY", "name": "Europeana", "short": "Europeana", "areas": _EUROPE + ["news", "photos", "war"],
        "gives": "Photos, letters, newspapers and maps from archives and museums all over Europe.", "time": "3 minutes", "how": "form",
        "url": "https://www.europeana.eu/en/account/api-keys", "button": "Open the key page",
        "fields": [["Email", "{email}"]], "other": ["Make a free account first", "https://www.europeana.eu/"],
        "after": "Sign in with your account. Then ask for a key on the key page.",
        "looks": "", "shape": "", "home": "https://apis.europeana.eu/",
    },
    "hf": {
        "env": "HF_TOKEN", "name": "Hugging Face", "short": "Hugging Face", "areas": [],
        "gives": "No new archive. The old American newspapers only download faster.", "time": "3 minutes", "how": "form",
        "url": "https://huggingface.co/settings/tokens", "button": "Open the token page",
        "fields": [["Token type", "Read"], ["Token name", "Family history"]],
        "after": "Make a free account, or sign in. Choose the type “Read”, which can change nothing.",
        "looks": "hf_ and then letters and numbers", "shape": r"hf_\w{20,}", "home": "https://huggingface.co/docs/hub/security-tokens",
    },
}
PROBES: dict[str, tuple[str, Callable[[str], dict[str, str]]]] = {
    "dpla": ("https://api.dp.la/v2/items?q=census&page_size=1", lambda v: {"Authorization": v}),
    "nara": ("https://catalog.archives.gov/api/v2/records/search?q=census&limit=1", lambda v: {"X-Api-Key": v}),
    "loc": ("https://www.loc.gov/item/sanborn08131_011/?fo=json", lambda v: {"User-Agent": v}),
    "govinfo": ("https://api.govinfo.gov/collections", lambda v: {"X-Api-Key": v}),
    "nypl": ("https://api.repo.nypl.org/api/v2/items/search?q=Brooklyn&per_page=1", lambda v: {"Authorization": f'Token token="{v}"'}),
    "europeana": ("https://api.europeana.eu/record/v2/search.json?query=Amsterdam&rows=1&wskey={key}", lambda _: {}),
    "hf": ("https://huggingface.co/api/whoami-v2", lambda v: {"Authorization": f"Bearer {v}"}),
}


# ---------------------------------------------------------------------------
# This folder
# ---------------------------------------------------------------------------
def demo() -> bool:
    """The demo desk: nothing that a person does there may reach their own folder."""
    return bool(os.environ.get("DESK_DEMO"))


def not_in_demo() -> None:
    if demo():
        raise SetupError("This is the demo, so nothing is saved. Open your own page with: python3 tools/setup.py open")


def git(*args: str, cwd: Path) -> tuple[int, str]:
    try:
        done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
    except OSError:
        return 127, ""
    return done.returncode, done.stdout.strip()


def root() -> Path:
    """The folder of the family research: the top of this Git worktree, or the current folder."""
    return coord_dir() if demo() else top_of(Path.cwd())


@functools.lru_cache(maxsize=8)
def top_of(here: Path) -> Path:
    code, top = git("rev-parse", "--show-toplevel", cwd=here)
    return Path(top) if code == 0 and top else here


def tools(base: Path | None = None) -> str:
    """How to call the kit from the top of the family's folder, or from another folder: `python3 tools/`, the way to
    a kit beside it, or the way to the plugin. A name of a tool comes directly after it, also after a quotation mark."""
    here, top = KIT / "tools", root()
    base = base or top
    if demo() or here == base / "tools":
        return "python3 tools/"
    way = ""
    with contextlib.suppress(ValueError):  # Windows: another drive has no relative way
        way = Path(os.path.relpath(here, base)).as_posix()
    if not (top in here.parents or re.fullmatch(r"\.\./[^/]+/tools", way)):  # not in the folder and not beside it
        way = here.as_posix()
        with contextlib.suppress(ValueError):
            way = "~/" + here.relative_to(Path.home()).as_posix()
    if re.fullmatch(r"[\w./~:+-]+", way):
        return f"python3 {way}/"
    return "python3 PATH-TO-THE-KIT/tools/" if os.name == "nt" else f"python3 {shlex.quote(here.as_posix() + '/')}"


@contextlib.contextmanager
def choices(write: bool = False) -> Iterator[dict[str, Any]]:
    folder = coord_dir()
    path = folder / "setup.json"
    with open(folder / "setup.lock", "a+", encoding="utf-8") as lock:
        if fcntl is not None:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX if write else fcntl.LOCK_SH)
        try:
            data: Any = {}
            if path.is_file():
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                except ValueError:
                    data = None
                if not isinstance(data, dict):
                    raise SetupError(f"{path.name} is damaged. Repair it or move it away, then try again.")
            for key, empty in (("areas", []), ("asked", {}), ("tried", {})):
                if not isinstance(data.get(key), type(empty)):
                    data[key] = empty
            data["areas"] = [a for a in data["areas"] if a in AREAS]
            yield data
            if write:
                tmp = path.with_suffix(".json.tmp")
                tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
                tmp.replace(path)
        finally:
            if fcntl is not None:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def area_of(word: str) -> str:
    """An agent may write `nl`, `Netherlands` or `old newspapers`."""
    said = word.strip().lower()
    if said in AREAS:
        return said
    fits = [k for k, (label, _, _) in AREAS.items() if len(said) > 2 and said in label.lower()]
    if len(fits) == 1:
        return fits[0]
    raise SetupError(f"{word!r} is {'more than one place: ' + ', '.join(fits) if fits else 'not on the list'}. See: python3 tools/setup.py areas")


def choose(areas: list[str]) -> list[str]:
    keys = [area_of(str(a)) for a in areas]
    with choices(write=True) as data:
        data["areas"] = [k for k in AREAS if k in keys]
        return data["areas"]


# ---------------------------------------------------------------------------
# Skills
# ---------------------------------------------------------------------------
def wanted(areas: list[str]) -> list[str]:
    return list(dict.fromkeys(ALWAYS + [s for a in areas for s in AREAS[a][2]])) if areas else []


def outdated() -> set[str]:
    """Skills from an older version of the kit, which pinned another commit or had other rules. A person can also choose the newest
    version (`sync --latest`), and that one stays."""
    try:
        record = json.loads((root() / ".agents" / "skills" / ".upstream-manifest.json").read_text(encoding="utf-8"))["skills"]
        return {n for n, r in record.items() if n in SKILLS and r.get("pinned", True) and (
            r.get("commit") != bootstrap.UPSTREAM_SOURCES[NOT_CUTH.get(n, "cuth")]["commit"] or r.get("rules") != bootstrap.rules_mark(n))}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return set()


def installed(names: list[str]) -> set[str]:
    here = root()
    homes = [here / ".agents" / "skills", here / ".claude" / "skills"] + ([] if demo() else [Path.home() / ".claude" / "skills"])
    return {name for name in names if any((home / name / "SKILL.md").is_file() for home in homes)} - outdated()


def skill_link(name: str) -> str:
    source = bootstrap.UPSTREAM_SOURCES[NOT_CUTH.get(name, "cuth")]
    inside = {"multi-dir": "/" + name, "subpath": "/" + source.get("subpath", ""), "listed": "/" + source.get("skills", {}).get(name, "")}.get(source["layout"], "")
    return f"https://github.com/{source['repo']}/tree/{source['commit']}{inside}"


JOB: dict[str, Any] = {"running": False, "done": 0, "of": 0, "now": "", "problems": []}


def install(names: list[str], say: Callable[[str], None] = lambda _: None, dry_run: bool = False) -> list[str]:
    """Put the pinned skills in this folder with bootstrap_skills.py. Returns what went wrong."""
    not_in_demo()
    tool, target, problems = str(KIT / "tools" / "bootstrap_skills.py"), str(root()), []
    # A plugin brings the kit's own skills itself, and a copy of only tools/ does not have them.
    runs = [["install-local"]] if (KIT / "skills").is_dir() and "plugins" not in KIT.parts and not is_plugin() else []
    for source, info in bootstrap.UPSTREAM_SOURCES.items():
        mine = [n for n in names if NOT_CUTH.get(n, "cuth") == source]
        if mine:
            runs.append(["sync", "--source", source] + ([x for n in mine for x in ("--skill", n)] if info["layout"] in ("multi-dir", "listed") else []))
    for run in runs:
        command = [sys.executable, "-u", tool, *run, "--target", target, *(["--dry-run"] if dry_run else [])]
        with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8") as job:
            last = ""
            for line in job.stdout or []:
                last = line.strip() or last
                say(last)
                if last.startswith("REFUSED") or last.startswith("Cannot"):
                    problems.append(last)
        if job.returncode and not problems:
            problems.append(last or "The installer stopped.")
    return problems


def install_job(names: list[str]) -> None:
    """The same, while the page shows how far it is."""
    def say(line: str) -> None:
        if found := re.match(r"\[(?:UPDATE|OK) *\] \S+/(\S+)", line):
            JOB.update(done=JOB["done"] + 1, now=SKILLS.get(found[1], ("",))[0])

    try:
        JOB["problems"] = install(names, say)
    except Exception as err:  # the page must not wait for ever
        JOB["problems"] = [str(err)]
    finally:
        JOB["running"] = False


def start_install() -> None:
    not_in_demo()
    with choices() as data:
        names = wanted(data["areas"])
    there = installed(names)
    names = [n for n in names if n not in there]
    if JOB["running"] or not names:
        return
    JOB.update(running=True, done=0, of=len(names), now="", problems=[])
    threading.Thread(target=install_job, args=(names,), daemon=True).start()


# ---------------------------------------------------------------------------
# Keys: in .env, never on a screen, in a log or in Git
# ---------------------------------------------------------------------------
def config() -> dict[str, str]:
    if demo():
        return archive_apis.parse_dotenv_file(coord_dir() / ".env")
    found = archive_apis.load_config()
    if os.environ.get("HF_TOKEN"):
        found["HF_TOKEN"] = os.environ["HF_TOKEN"]
    return found


def names_of(key: str) -> list[str]:
    return [n for n in (KEYS[key]["env"], KEYS[key].get("alt")) if n]


def value_of(key: str, found: dict[str, str] | None = None) -> str:
    found = config() if found is None else found
    return next((found[n].strip() for n in names_of(key) if found.get(n, "").strip()), "")


def env_file(names: list[str]) -> Path:
    """Where to save: next to all worktrees, unless a nearer .env already has this key. The nearer one wins when a tool reads it."""
    if os.environ.get("ARCHIVE_ENV_FILE"):
        return Path(os.environ["ARCHIVE_ENV_FILE"]).expanduser().resolve()
    here = Path.cwd().resolve()
    for folder in [here, *here.parents][:6]:
        if any(n in archive_apis.parse_dotenv_file(folder / ".env") for n in names):
            return (folder / ".env").resolve()
    return ((archive_apis.find_git_common_root(here) or here) / ".env").resolve()


def hide_from_git(path: Path) -> None:
    """Git must never take the file with the keys."""
    if git("rev-parse", "--is-inside-work-tree", cwd=path.parent)[1] != "true":
        return
    if git("ls-files", "--error-unmatch", path.name, cwd=path.parent)[0] == 0:
        raise SetupError("Git already keeps your .env file, so a key in it could become public. Ask your agent to run “git rm --cached .env” first.")
    if git("check-ignore", "-q", path.name, cwd=path.parent)[0] != 0:
        common = archive_apis.find_git_common_dir(path.parent)
        if common:
            exclude = common / "info" / "exclude"
            exclude.parent.mkdir(exist_ok=True)
            with open(exclude, "a", encoding="utf-8") as fh:
                fh.write("\n# Archive keys (added by tools/setup.py)\n.env\n")
        if git("check-ignore", "-q", path.name, cwd=path.parent)[0] != 0:
            raise SetupError("Git would take your .env file. Add a line with “.env” to .gitignore, then try again.")


def clean_key(key: str, raw: Any) -> str:
    value = str(raw or "").strip()
    value = re.sub(rf"^(?:export\s+)?(?:{'|'.join(names_of(key))})\s*=\s*", "", value).strip()
    if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1].strip()
    if not value:
        raise SetupError("Paste the key first.")
    if len(value) > 400 or re.search(r"[\x00-\x1f\x7f]", value) or ('"' in value and "'" in value) or "://" in value:
        raise SetupError("This does not look like a key. Copy only the key, without the text around it.")
    if key != "loc" and re.search(r"\s", value):
        raise SetupError("A key has no spaces. Copy only the key.")
    return value


def save_key(key: str, raw: Any) -> str:
    """Save one key. Returns a doubt about its shape, or nothing."""
    not_in_demo()
    if key not in KEYS:
        raise SetupError(f"There is no key with the name {key!r}. Choose one of: {', '.join(KEYS)}")
    spec, value = KEYS[key], clean_key(key, raw)
    # Of two possible names, take the one that is there already: the first one wins when a tool reads them.
    name = next((n for n in names_of(key) if config().get(n)), spec["env"])
    path = env_file([name])
    hide_from_git(path)
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else ["# Archive keys. Never commit this file or paste it in a chat."]
    mark = '"' if '"' not in value else "'"
    old = [i for i, line in enumerate(lines) if re.match(rf"\s*(?:export\s+)?{name}\s*=", line)]
    if old:
        lines[old[-1]] = f"{name}={mark}{value}{mark}"
    else:
        lines.append(f"{name}={mark}{value}{mark}")
    fd, tmp = tempfile.mkstemp(prefix=".env.", dir=path.parent)  # only this person can read it
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    with choices(write=True) as data:
        data["asked"].pop(key, None)
        data["tried"].pop(key, None)
    if os.environ.get(name) and os.environ[name].strip() != value:
        return f"The key is saved, but your terminal has another {name}, and that one wins. Remove it from your shell profile."
    if spec["shape"] and not re.fullmatch(spec["shape"], value):
        return f"The key is saved, but it usually is {spec['looks']}. This one has {len(value)} characters. Did you copy all of it?"
    return ""


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_: Any) -> None:  # a key goes to the archive's own address and nowhere else
        return None


OPEN = urllib.request.build_opener(_Stay).open
LAST_TRY: dict[str, float] = {}


def mark_of(value: str) -> str:
    """Tells if a result belongs to this key. Nobody can get the key back from these ten signs."""
    return hashlib.sha256(b"archive key " + value.encode()).hexdigest()[:10]


def site_turn(verb: str, host: str, *more: str) -> None:
    """Tell the shared locks of coord.py, which every agent respects, what a site answered."""
    tool = KIT / "tools" / "coord.py"
    if tool.is_file():
        subprocess.run([sys.executable, str(tool), "turn", verb, host, *more],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)


def ask_archive(key: str, value: str, name: str) -> tuple[bool | None, str, int]:
    """One small request: does it work, the words for the person, and the HTTP status."""
    url, headers = PROBES[key]
    request = urllib.request.Request(url.replace("{key}", urllib.parse.quote(value, safe="")),
                                     headers={"User-Agent": archive_apis.DEFAULT_UA, "Accept": "application/json", **headers(value)})
    refused = f"{name} did not accept this key. Is it complete? A new key can need a few minutes."
    try:
        with OPEN(request, timeout=25) as answer:
            # Some archives send a refusal as their own web page, with a status that looks fine.
            if "error from cloudfront" in (answer.headers.get("x-cache") or "").lower():
                return False, refused, 200
            json.loads(answer.read(8_000_000))
        return True, f"{name} accepts your key.", 200
    except urllib.error.HTTPError as err:
        err.close()
        if err.code in (401, 403):
            return False, refused, err.code
        if err.code == 429:
            return None, f"{name} had too many requests from here. The key is saved. Try it again in an hour.", 429
        return None, f"{name} did not answer as it should (HTTP {err.code}). The key is saved. Try it later.", err.code
    except ValueError:
        return None, f"{name} answered with something else than data. The key is saved, but it may be wrong. Try it later.", 200
    except OSError:  # never show the reason: it can hold the request
        return None, f"{name} could not be reached. The key is saved. Try it later.", 0


def check(key: str) -> tuple[bool | None, str]:
    """Ask the archive once. True: the key works. False: refused. None: no answer about the key."""
    not_in_demo()
    if key not in KEYS:
        raise SetupError(f"There is no key with the name {key!r}. Choose one of: {', '.join(KEYS)}")
    value, name, host = value_of(key), KEYS[key]["short"], urllib.parse.urlsplit(PROBES[key][0]).hostname or ""
    if not value:
        raise SetupError(f"There is no key for {name} yet.")
    if time.monotonic() - LAST_TRY.get(key, -60.0) < 5:
        raise SetupError("Wait a few seconds before you try again.")
    with choices() as data:
        tried_before = (data["tried"].get(key) or {}).get("mark") == mark_of(value)
    paused = archive_apis.coord_host_lock_reason(host)
    if paused and tried_before:  # a new key gets one try, also while the site has a pause
        raise SetupError(f"{name} refused requests from here not long ago, so your agents and this page leave it alone for an hour. "
                         f"If it stays closed after that, ask your agent to run “python3 tools/coord.py turn clear {host}”.")
    LAST_TRY[key] = time.monotonic()
    works, words, status = ask_archive(key, value, name)
    with choices(write=True) as data:
        data["tried"][key] = {"works": works, "at": now_iso(), "mark": mark_of(value)}
    if status in (403, 429):
        site_turn("refused", host, "--why", f"HTTP {status} when a person tried the key")
    elif works:  # the door that the kit closed after a refusal opens again
        for site in ("www.loc.gov", "loc.gov") if key == "loc" else (host,) if paused else ():
            site_turn("clear", site)
    return works, words


def asked(key: str, yes: bool) -> None:
    not_in_demo()
    if key not in KEYS:
        raise SetupError(f"There is no key with the name {key!r}.")
    with choices(write=True) as data:
        if yes:
            data["asked"][key] = now_iso()
        else:
            data["asked"].pop(key, None)


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------
TEMPLATE = "AGENTS.template.md"


def rules_state() -> str:
    """kit: in place. unread: Claude does not read them. own: a file without the kit's rules. none: no file."""
    path, claude = root() / "AGENTS.md", root() / "CLAUDE.md"
    if demo() or not path.is_file():
        return "none"
    if "desk.py" not in path.read_text(encoding="utf-8", errors="replace"):
        return "own"
    return "unread" if claude.is_file() and "AGENTS.md" not in claude.read_text(encoding="utf-8", errors="replace") else "kit"


RULES_START, RULES_END = "<!-- Ethical Genealogy Agent Kit: start -->", "<!-- Ethical Genealogy Agent Kit: end -->"


def with_kit_rules(old: str, where: str = "") -> str:
    """The rules of the kit at the end of a file that has its own text. A second time replaces only the kit's part."""
    template = next((f for f in (KIT / TEMPLATE, root() / TEMPLATE) if f.is_file()), None)
    if not template:
        raise SetupError(f"The file with the rules is not here. Get {TEMPLATE} from https://github.com/starl3xx/ethical-genealogy-agent-kit, put it in this folder, and try again.")
    text = template.read_text(encoding="utf-8").split("\n---\n", 1)[-1].strip()
    way = where or ("genealogy-kit" if shutil.which("genealogy-kit") else tools() + "kit.py")
    block = (f"{RULES_START}\n## Family history research\n\nThese rules apply when you research family history. They come from the "
             f"[Ethical Genealogy Agent Kit](https://github.com/starl3xx/ethical-genealogy-agent-kit). Where a rule names `python3 tools/NAME.py`, "
             f"run `{way} NAME` instead, with `tree` for tree_file, `apis` for archive_apis, `loc` for loc_bridge and `skills` for bootstrap_skills.\n\n"
             + re.sub(r"^## ", "### ", text, flags=re.M) + f"\n{RULES_END}\n")
    found = re.search(re.escape(RULES_START) + r".*?" + re.escape(RULES_END) + r"\n?", old, re.S)
    if found:
        return old[:found.start()] + block + old[found.end():]
    return (old.rstrip("\n") + "\n\n" if old.strip() else "") + block


def write_rules(add: bool = False) -> str:
    """AGENTS.md from the kit's template, and a CLAUDE.md that reads it. Nothing that is there gets lost."""
    not_in_demo()
    state, claude = rules_state(), root() / "CLAUDE.md"
    if add and state != "none":
        path = root() / "AGENTS.md"
        old = path.read_text(encoding="utf-8")
        if state != "own" and RULES_START not in old:
            raise SetupError("AGENTS.md has the rules of the kit already.")
        path.write_text(with_kit_rules(old), encoding="utf-8")
        return "Added the rules of the kit at the end of AGENTS.md. Your own text stays."
    if state == "unread":
        old = claude.read_text(encoding="utf-8")
        claude.write_text("\n".join([old.rstrip("\n"), "", "@AGENTS.md", ""]), encoding="utf-8")
        return "Added the line @AGENTS.md at the end of CLAUDE.md, so that Claude reads the rules."
    if state != "none":
        raise SetupError(f"This folder has an AGENTS.md already, and this command does not change it. Ask your agent to add the rules of {TEMPLATE} to it.")
    template = next((f for f in (KIT / TEMPLATE, root() / TEMPLATE) if f.is_file()), None)
    if not template:  # a copy of only the tools
        raise SetupError(f"The file with the rules is not here. Get {TEMPLATE} from https://github.com/starl3xx/ethical-genealogy-agent-kit, put it in this folder, and try again.")
    text = template.read_text(encoding="utf-8").split("\n---\n", 1)[-1].strip()
    where = tools().removeprefix("python3 ")
    lookup = f"use `{where}...`" if where.startswith("../") else "use `genealogy-kit NAME` (see the kit's docs/ANY_AGENT.md), or the tools of the kit’s plugin (in Claude Code: `${CLAUDE_PLUGIN_ROOT}/tools/...`)"
    intro = ("# Rules for this family archive\n\nThey come from the [Ethical Genealogy Agent Kit](https://github.com/starl3xx/ethical-genealogy-agent-kit). "
             f"Change what you want.\n\nWhere a rule names `tools/...` and this folder has no `tools/`, {lookup}.\n\n")
    (root() / "AGENTS.md").write_text(intro + text + "\n", encoding="utf-8")
    if claude.exists():
        return "Wrote AGENTS.md." + ("" if rules_state() == "kit" else " Claude reads CLAUDE.md, and yours does not name AGENTS.md. Run this command again to add the line.")
    claude.write_text("@AGENTS.md\n", encoding="utf-8")
    return "Wrote AGENTS.md and CLAUDE.md."


# ---------------------------------------------------------------------------
# The guard: a hook of Claude Code that runs guard.py before each web request
# ---------------------------------------------------------------------------
HOOK_FOR = "WebFetch|WebSearch|Bash|mcp__.*"  # WebSearch: the guard keeps the names of living people out of a search


def is_plugin() -> bool:
    """The plugin for Claude Code brings the hook itself."""
    if (KIT / "hooks" / "hooks.json").is_file() and (KIT / ".claude-plugin" / "plugin.json").is_file():  # the edition from Claude's directory
        return True
    return (KIT / ".claude-plugin" / "hooks.json").is_file() and "plugins" in KIT.parts and "cache" in KIT.parts


def hook_place() -> tuple[Path, str]:
    """The settings file and the command. A way that only this computer knows goes into the file that Git does not get."""
    way, top = (KIT / "tools" / "guard.py").as_posix(), root()
    if top in (KIT, *KIT.parents):
        file, way = "settings.json", "$CLAUDE_PROJECT_DIR/" + (KIT / "tools" / "guard.py").relative_to(top).as_posix()
    else:
        file = "settings.local.json"
        with contextlib.suppress(ValueError):
            way = "$HOME/" + (KIT / "tools" / "guard.py").relative_to(Path.home()).as_posix()
    # A command for a file that is gone must say yes: Claude Code reads the error of Python (2) as a no to every tool.
    return top / ".claude" / file, f'f="{way}"; [ ! -f "$f" ] || python3 "$f"'


def _settings(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        found = None
    if not isinstance(found, dict) or not isinstance(found.get("hooks", {}), dict):
        raise SetupError(f"Cannot read .claude/{path.name}. Repair it, then try again.")
    return found


def _without_guard(settings: dict[str, Any]) -> dict[str, Any]:
    groups = [{**g, "hooks": [h for h in g.get("hooks", []) if "tools/guard.py" not in str(h.get("command", ""))]}
              for g in settings.get("hooks", {}).get("PreToolUse", [])]
    hooks = {**settings.get("hooks", {}), "PreToolUse": [g for g in groups if g["hooks"]]}
    return {**settings, "hooks": {k: v for k, v in hooks.items() if v}}


def guard_state() -> str:
    """on, or off."""
    if demo():
        return "off"
    flag = coord_dir() / "guard.json"
    with contextlib.suppress(OSError, ValueError):
        if json.loads(flag.read_text(encoding="utf-8")).get("on") is False:
            return "off"
    if is_plugin():
        return "on"
    texts = [f.read_text(encoding="utf-8", errors="replace") for f in (root() / ".claude" / n for n in ("settings.json", "settings.local.json")) if f.is_file()]
    return "on" if any("tools/guard.py" in t for t in texts) else "off"


def keep_out_of_git(rel: str) -> str:
    """This file names a folder of your computer, so Git must not take it. A warning if that did not work."""
    if git("rev-parse", "--is-inside-work-tree", cwd=root())[0] != 0:
        return ""
    if git("ls-files", "--error-unmatch", rel, cwd=root())[0] == 0:
        return f" But Git has {rel} already, and that file names a folder of your computer. Take it out of Git: git rm --cached {rel}"
    if git("check-ignore", "-q", rel, cwd=root())[0] == 1:
        code, said = git("rev-parse", "--git-path", "info/exclude", cwd=root())
        exclude = root() / said.strip()
        try:
            if code:
                raise OSError
            exclude.parent.mkdir(exist_ok=True)
            with exclude.open("a", encoding="utf-8") as fh:
                fh.write(f"\n{rel}\n")
        except OSError:
            return f" But do not put {rel} in Git: it names a folder of your computer."
    return ""


def set_guard(on: bool) -> str:
    not_in_demo()
    warning = ""
    place, command = hook_place()
    if not is_plugin():
        for name in ("settings.json", "settings.local.json"):  # also an old way in the other file
            path = root() / ".claude" / name
            old = _settings(path)
            new = _without_guard(old)
            if on and path == place:
                new.setdefault("hooks", {}).setdefault("PreToolUse", []).append(
                    {"matcher": HOOK_FOR, "hooks": [{"type": "command", "command": command, "timeout": 10}]})
            if not new.get("hooks"):
                new.pop("hooks", None)
            if new != old:
                path.parent.mkdir(exist_ok=True)
                path.write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if on and place.name == "settings.local.json":
            warning = keep_out_of_git(".claude/settings.local.json")
    (coord_dir() / "guard.json").write_text(json.dumps({"on": on}) + "\n", encoding="utf-8")
    return "The guard is on. It works in new sessions of Claude Code." + warning if on else "The guard is off."


def other_guard(agent: str, switch: str) -> str:
    """The same guard for Codex, Hermes and Gemini CLI. Only Codex gets a file in this folder."""
    not_in_demo()
    guard = (KIT / "tools" / "guard.py").as_posix()
    if agent == "codex":
        path = root() / ".codex" / "hooks.json"
        try:
            old = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
            if not isinstance(old, dict) or not isinstance(old.get("hooks", {}), dict):
                raise ValueError
        except ValueError:
            raise SetupError("Cannot read .codex/hooks.json. Repair it, then try again.") from None
        new = _without_guard(old)
        if switch == "status":
            return "The guard for Codex is " + ("on." if "tools/guard.py" in json.dumps(old) else "off.")
        if switch == "on":
            command = f'f={shlex.quote(guard)}; [ ! -f "$f" ] || python3 "$f"'
            new.setdefault("hooks", {}).setdefault("PreToolUse", []).append(
                {"matcher": "Bash|mcp__.*", "hooks": [{"type": "command", "command": command, "timeout": 10}]})
        if not new.get("hooks"):
            new.pop("hooks", None)
        if new != old:
            path.parent.mkdir(exist_ok=True)
            path.write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if switch == "off":  # guard.json counts for every agent, so it stays: Claude Code keeps its guard
            return ("Removed the guard from .codex/hooks.json. If the kit is a plugin of Codex, the plugin brings the guard too: "
                    f"`{tools()}setup.py guard off` switches it off for every agent in this folder.")
        (coord_dir() / "guard.json").write_text(json.dumps({"on": True}) + "\n", encoding="utf-8")
        return ("The guard for Codex is on. Trust this folder in Codex, and trust the hook when Codex asks. "
                "It cannot see the web search of Codex itself, because that runs at OpenAI: the rules in AGENTS.md count there." + keep_out_of_git(".codex/hooks.json"))
    where = "~/.hermes/config.yaml" if agent == "hermes" else ".gemini/settings.json"
    if switch != "on":
        return f"The kit does not read or change the settings of {agent}. The guard is on if {where} has an entry with tools/guard.py. To switch it off, remove that entry."
    (coord_dir() / "guard.json").write_text(json.dumps({"on": True}) + "\n", encoding="utf-8")
    if agent == "hermes":
        command = json.dumps(f"python3 {shlex.quote(guard)}")
        return ("Add this to ~/.hermes/config.yaml, and accept the hook when Hermes asks:\n\nhooks:\n  pre_tool_call:\n"
                f'    - matcher: "terminal|web_extract|web_search|browser_.*|execute_code|mcp_.*"\n      command: {command}\n      timeout: 10')
    entry = {"hooks": {"BeforeTool": [{"matcher": "run_shell_command|web_fetch|google_web_search|mcp_.*",
                                       "hooks": [{"type": "command", "name": "genealogy-guard", "command": f"python3 {shlex.quote(guard)}", "timeout": 10000}]}]}}
    return "Add this to .gemini/settings.json in this folder:\n\n" + json.dumps(entry, indent=2)


# ---------------------------------------------------------------------------
# What the page and the agents see. No key, no email address, and no path but the one to the kit's own tools.
# ---------------------------------------------------------------------------
def key_state(key: str, data: dict[str, Any], value: str) -> dict[str, Any]:
    if value:
        tried = data["tried"].get(key) or {}
        if tried.get("mark", "") != mark_of(value) and not demo():  # somebody changed the key in the file
            tried = {}
        return {"state": {True: "works", False: "refused"}.get(tried.get("works"), "saved"), "at": tried.get("at", "")}
    return {"state": "asked", "at": data["asked"][key]} if key in data["asked"] else {"state": "none", "at": ""}


def view() -> dict[str, Any]:
    found = config()
    with choices() as data:
        now: dict[str, Any] = {"areas": data["areas"], "keys": {k: key_state(k, data, value_of(k, found)) for k in KEYS}}
    names = wanted(now["areas"])
    there = installed(names)
    now.update(skills=[[n, n in there] for n in names], rules=rules_state(), guard=guard_state(), tree="none" if demo() else tree_file.state(root()), demo=demo(), job=dict(JOB))
    now["agents"] = status_text(now)
    return now


def low_on_space() -> bool:
    """Only for a short notice on the page. The demo never looks at this computer."""
    try:
        import disk_hygiene
        return not demo() and disk_hygiene.free_space(root())["low"]
    except (ImportError, OSError):
        return False


def storage() -> dict[str, Any]:
    """What takes space, from disk_hygiene.py, which deletes nothing."""
    if demo():
        import desk_demo
        return desk_demo.STORAGE
    try:
        import disk_hygiene
    except ImportError as err:
        raise SetupError("This copy of the kit has no tools/disk_hygiene.py.") from err
    return disk_hygiene.audit(root())


def page_view() -> dict[str, Any]:
    """The same for the page, which also shows the name of the folder. A problem here must not close the desk."""
    try:
        now = {**view(), "folder": "" if demo() else root().name, "problem": "", "low": low_on_space()}
    except (ValueError, OSError) as err:
        now = {"areas": [], "keys": {k: {"state": "none", "at": ""} for k in KEYS}, "skills": [], "rules": "none", "guard": "off", "tree": "none", "demo": demo(),
               "job": dict(JOB), "agents": str(err), "folder": "", "problem": str(err), "low": False}
    return {**now, "rev": hashlib.sha256(json.dumps(now, sort_keys=True).encode()).hexdigest()[:12]}


def status_text(now: dict[str, Any], base: Path | None = None) -> str:
    """The same words for the terminal, the agent and the page."""
    missing = [n for n, there in now["skills"] if not there]
    words = {"works": "works", "saved": "saved, not tried yet", "refused": "saved, but the archive refused it", "none": "no key"}
    lines = ["Places and subjects: " + (", ".join(AREAS[a][0] for a in now["areas"]) or "not chosen yet (python3 tools/setup.py areas)")]
    if now["skills"]:
        lines.append(f"Skills: {len(now['skills']) - len(missing)} of {len(now['skills'])} in place." + (f" To add or update the other {len(missing)}: python3 tools/setup.py skills" if missing else ""))
    lines.append("Rules: " + {"kit": "AGENTS.md has the rules of the kit.", "own": "AGENTS.md is there, without the rules of the kit.",
                              "unread": "AGENTS.md has them, but CLAUDE.md does not name it, so Claude does not read them (python3 tools/setup.py rules).",
                              "none": "no AGENTS.md yet (python3 tools/setup.py rules)."}[now["rules"]])
    lines.append("Guard for Claude Code: " + ("on. It stops web requests to archives that are for people only." if now["guard"] == "on" else "off (python3 tools/setup.py guard on)."))
    lines.append("Family tree file (GEDCOM): " + {"ready": "ready. python3 tools/tree_file.py check FILE.ged", "old": "there, but the kit has another version now (python3 tools/tree_file.py install).",
                                                   "none": "no program yet (python3 tools/tree_file.py install).", "python": f"needs Python {tree_file.VERSION} or newer."}[now["tree"]])
    lines.append("Without a key: " + "; ".join(name.lower() if name.startswith(("Old", "Family", "Fire", "The 1950")) else name for name, _, _, _ in doors_for(now["areas"])) + ".")
    lines += [f"{KEYS[k]['short']} ({KEYS[k]['env']}): " + (f"asked for on {v['at'][:10]}, no key yet" if v["state"] == "asked" else words[v["state"]])
              for k, v in now["keys"].items() if v["state"] != "none" or not now["areas"] or set(KEYS[k]["areas"]) & set(now["areas"])]
    lines.append("For people only: FamilySearch and many other archives. Put those searches on the human desk (python3 tools/desk.py ask).")
    lines.append("Never ask for a key in the chat. The person enters it on the setup page (python3 tools/setup.py open --step keys).")
    return "\n".join(lines).replace("python3 tools/", tools(base))


def doors_for(areas: list[str]) -> list[tuple[str, str, list[str], str]]:
    return [d for d in DOORS if not d[2] or not areas or set(d[2]) & set(areas)]


def facts() -> dict[str, Any]:
    """What does not change while the page is open."""
    sources = {k: {"repo": v["repo"], "license": v["license"]} for k, v in bootstrap.UPSTREAM_SOURCES.items()}
    return {
        "places": [[k, label, group] for k, (label, group, _) in AREAS.items()],
        "skills": {n: {"title": title, "text": text, "link": skill_link(n), "always": n in ALWAYS,
                       "for": [k for k, (_, _, skills) in AREAS.items() if n in skills], "note": bootstrap.SKILL_NOTES.get(n, "")}
                   for n, (title, text) in SKILLS.items()},
        "doors": [{"name": a, "text": b, "areas": c, "try": d} for a, b, c, d in DOORS],
        "keys": [{"id": k, **{f: v[f] for f in ("env", "name", "short", "areas", "gives", "time", "how", "after", "looks", "home")},
                  **{f: v[f] for f in ("url", "button", "fields", "to", "subject", "body", "other") if f in v}} for k, v in KEYS.items()],
        "sources": list(sources.values()),
    }


def act(path: str, body: dict[str, Any]) -> dict[str, Any]:
    """What the page asks for. The answer never holds a key."""
    out: dict[str, Any] = {}
    if path == "/setup/choose":
        areas = body.get("areas")
        choose(areas if isinstance(areas, list) else [])
    elif path == "/setup/skills":
        start_install()
    elif path == "/setup/rules":
        write_rules()
    elif path == "/setup/guard":
        out["words"] = set_guard(body.get("on") is True)
    elif path == "/setup/tree":
        not_in_demo()
        tree_file.install(root())
    elif path == "/setup/key":
        out["doubt"] = save_key(str(body.get("id") or ""), body.get("value"))
    elif path == "/setup/check":
        works, words = check(str(body.get("id") or ""))
        out.update(works=works, words=words)
    elif path == "/setup/asked":
        asked(str(body.get("id") or ""), body.get("yes") is True)
    else:
        raise SetupError("This is not a request that the page knows.")
    return {**out, "setup": page_view()}


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------
def cmd_areas() -> int:
    last = ""
    for key, (label, group, _) in AREAS.items():
        if group != last:
            print(f"{'' if not last else chr(10)}{group}")
            last = group
        print(f"  {key:<11}{label}")
    print(f"\nChoose with: {tools(Path.cwd())}setup.py choose us nl news")
    return 0


def cmd_skills(args: argparse.Namespace) -> int:
    with choices() as data:
        areas = list(AREAS) if args.all else data["areas"]
    if not areas:
        raise SetupError("Choose the places first: python3 tools/setup.py choose us nl news")
    problems = install(wanted(areas), print, args.dry_run)
    if problems:
        print("\nThis did not work:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 1
    print("\nDone. An agent that is open now may need a new session to see new skills.")
    return 0


def cmd_key(args: argparse.Namespace) -> int:
    if args.name not in KEYS:
        raise SetupError(f"There is no key with the name {args.name!r}. Choose one of: {', '.join(KEYS)}")
    if not sys.stdin.isatty():
        raise SetupError("Only a person may type a key, in their own terminal. Open the page instead: python3 tools/setup.py open")
    doubt = save_key(args.name, getpass.getpass(f"{KEYS[args.name]['env']} (it stays hidden): "))
    print(doubt or "Saved in .env. Only you can read that file.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("open", help="open the setup page in the browser")
    a.add_argument("--step", choices=["places", "skills", "open", "keys", "rules", "start"], default="", help="go to this part of the page")
    a.add_argument("--port", type=int, default=0)
    a.add_argument("--no-browser", action="store_true", help="only print the address")
    a.add_argument("--background", action="store_true", help="keep the page open, and give the terminal back (for agents)")
    sub.add_parser("areas", help="the places and subjects to choose from")
    a = sub.add_parser("choose", help="choose the places and subjects of this family")
    a.add_argument("areas", nargs="+", metavar="AREA")
    a = sub.add_parser("skills", help="put the skills for them in this folder")
    a.add_argument("--dry-run", action="store_true", help="only show what would change")
    a.add_argument("--all", action="store_true", help="every place and subject")
    a = sub.add_parser("rules", help="write AGENTS.md, if this folder has none")
    a.add_argument("--add", action="store_true", help="add the rules at the end of an AGENTS.md that is there")
    a = sub.add_parser("guard", help="stop web requests to archives that are for people only")
    a.add_argument("switch", choices=["on", "off", "status"])
    a.add_argument("--for", dest="agent", choices=["claude", "codex", "hermes", "gemini"], default="claude", help="the agent that gets the guard")
    a = sub.add_parser("status", help="what works now, and what is missing")
    a.add_argument("--json", action="store_true")
    a = sub.add_parser("check", help="ask an archive if it accepts the saved key")
    a.add_argument("name", choices=list(KEYS))
    a = sub.add_parser("key", help="type a key yourself, in your own terminal")
    a.add_argument("name", choices=list(KEYS))
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "open":
            import desk

            return desk.serve(args.port, not args.no_browser, args.background, page="setup" + (f"/{args.step}" if args.step else ""))
        if args.cmd == "areas":
            return cmd_areas()
        if args.cmd == "choose":
            choose([a for word in args.areas for a in word.split(",") if a.strip()])
            print(status_text(view(), Path.cwd()))
        elif args.cmd == "skills":
            return cmd_skills(args)
        elif args.cmd == "rules":
            print(write_rules(args.add))
        elif args.cmd == "guard" and args.agent != "claude":
            print(other_guard(args.agent, args.switch))
        elif args.cmd == "guard":
            print(f"The guard is {guard_state()}." if args.switch == "status" else set_guard(args.switch == "on"))
        elif args.cmd == "status":
            now = view()
            print(json.dumps({k: now[k] for k in ("areas", "skills", "keys", "rules", "guard", "tree")}, indent=2) if args.json else status_text(now, Path.cwd()))
        elif args.cmd == "check":
            works, words = check(args.name)
            print(words)
            return 0 if works else 1
        else:
            return cmd_key(args)
        return 0
    except (ValueError, OSError) as err:
        print(f"ERROR: {err}".replace("python3 tools/", tools(Path.cwd())), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
