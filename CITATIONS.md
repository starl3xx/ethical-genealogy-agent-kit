# Citations, Upstream Projects & Acknowledgments

This kit builds directly on open-source AI genealogy tools, established genealogical methodology, and public archival infrastructure. Every upstream source, author, and license is credited below.

---

## 1. Open-Source Genealogy Skill Repositories

When you run `python3 tools/bootstrap_skills.py`, upstream skills are fetched directly from their canonical repositories with their original `LICENSE` and `NOTICE` files preserved:

| Project | Author / Maintainer | License | What It Contributes |
| --- | --- | --- | --- |
| [`genealogy-agent-skills`](https://github.com/ItIsCuthNotCup/genealogy-agent-skills) | ItIsCuthNotCup | Apache-2.0 | 25+ evidence-first regional and forensic genealogy skills (US vital/census, Colonial America, Appalachian/Southern, Religious Minorities, Dutch/Flemish/Benelux + Delpher, Ulster-Scots, All-Ireland 32-county, UK, Celtic Britain, DACH, Commonwealth, Historic Newspapers, Ship Manifests, Name-Change Forensics, Adoptee/Foundling, Military/Pensions, Land/Probate/FAN, Cemetery Forensics, Paleography/Calendars, Historical Geopolitics, Oral History/Photo Dating, Surname Reverse-Engineering, DNA/Genetic Genealogy, GPS Citation Writer, Open Archives). |
| [`paper-trail`](https://github.com/nachoiacovino/skills/tree/main/skills/paper-trail) | Nacho Iacovino | MIT | Shared multi-agent research log (`seen`/`search`/`read`), positive-control requirement for negative searches, per-site turn-taking & circuit breakers, cross-provider blind handwriting verification, interview-first workflow, and GEDCOM foundation auditing. |
| [`genealogy-research`](https://github.com/sliday/genealogy-research) | Stas Kulesh | MIT | Genealogical Proof Standard (GPS) operating discipline, paleography anti-hallucination protocol, column-strip contact-sheet montages (`scan_montage.py`), evidence cropping, HTR search, and GEDCOM checking. |
| [`autoresearch-genealogy`](https://github.com/mattprusak/autoresearch-genealogy) | Matt Prusak | MIT | Regional archive checklists (US, Netherlands, Ireland, England & Wales, Scotland), verification checklists, archive manners, source hierarchy, and confidence tiers. |
| [`genealogy-skills`](https://github.com/ilya-yarats/genealogy-skills) | Illia Yarats | MIT | From a family interview to proposals with a source for each fact, and a review of the evidence for one identity, relationship or date. |
| [`ashkenazi-genealogy`](https://github.com/Mathias5/ashkenazi-genealogy) | The archive-first-genealogy contributors | MIT | Ashkenazi families: names across borders, records before 1835, Hebrew dates, and careful use of Holocaust sources. |
| [`open-genealogy-kit`](https://github.com/ParaProServices/open-genealogy-kit) | ParaProServices | MIT | The program behind [`tools/tree_file.py`](tools/tree_file.py): it reads GEDCOM 5.5.1 and 7.0, finds impossible dates and broken links, compares trees, and hides living people. Its archive list also showed us which sites refuse programs, and it gave us the idea to check photos for a GPS location. |

### Additional Open-Source Community Skills Worth Exploring

Referenced by the `paper-trail` community for specialized regions:
- Jewish genealogy: [`anihakutin/genealogy-research-skill`](https://github.com/anihakutin/genealogy-research-skill)
- Former USSR archives: [`kravtsovd/agentic-genealogy`](https://github.com/kravtsovd/agentic-genealogy)

---

## 2. Genealogical Standards & Methodology

- **Board for Certification of Genealogists (BCG)** — *Genealogy Standards* (2nd ed., rev. 2021) and the **Genealogical Proof Standard (GPS)**: reasonably exhaustive research, complete and accurate source citations, thorough analysis and correlation, resolution of conflicting evidence, and soundly written conclusions.
- **Elizabeth Shown Mills** — *Evidence Explained: Citing History Sources from Artifacts to Cyberspace* (4th ed.) and the **Evidence Analysis Process Map** (3×3 matrix separating Source [Original / Derivative / Authored] × Information [Primary / Secondary / Indeterminate] × Evidence [Direct / Indirect / Negative]) and **FAN Club** (Friends, Associates, Neighbors) methodology.

---

## 3. AI Genealogy Practitioners & Workflow Patterns

Several practical multi-agent engineering patterns documented in [`docs/ETHICAL_ARCHIVE_PLAYBOOK.md`](docs/ETHICAL_ARCHIVE_PLAYBOOK.md) and [`docs/MULTI_AGENT_WORKFLOW.md`](docs/MULTI_AGENT_WORKFLOW.md) are credited to practitioners in the AI-genealogy community:

- **Tracery methodology:** Five-stage ancestor workflow (`extend → enrich → exhaust → audit → distill`), three research tiers (free primary DBs → broad sweep/FAN → offline/paid orders), *"independence is argued, not counted"*, and spelling-variant retries before negative logging.
- **grod220:** Strict separation of literal transcription vs. translation/interpretation, preserving biological/adoptive/step edge fidelity, sweeping one contiguous archival band per session, local pre-filtering of register spreads before spending LLM tokens, and cross-provider blind verification.
- **Denyse Allen (`@denyse__allen`):** The **Making Log** practice — explicitly tracking what an AI or online tree suggested versus what a primary archival scan confirmed.
- **steveruizok:** Practical open-archive API patterns (NARA 1950 U.S. Census JSON & IIIF parameters, Find a Grave `locationId=` & `--fuzz` quirks), mandatory magic-byte verification on downloaded images, preferring direct archive APIs over general search engines, and salvage-resume recovery on worker timeouts.
- **Margarita Geleta (`@geletavc`):** Parish books as incomplete paper databases — composite identity, missing foreign keys across birth/marriage/death books, clerk-specific Latinizations, and the cascade that follows one misread field. Public thread: [tracing one Galician ancestor](https://x.com/geletavc/status/2137331843963707802).
- **Greg Baumann (`@glbaumann`):** Test the line before writing a family narrative; rate each parent link; invent nothing; end with what is known and what is not. The order of work in [`docs/NARRATIVE_HISTORY.md`](docs/NARRATIVE_HISTORY.md). Public prompt: [family-history book prompt](https://x.com/glbaumann/status/2135505141876797487).

- **flip-genealogy (Marc Lavallee, MIT):** One file for each of 265 archives, with a quoted reason and a control search. The register in [`tools/archives.json`](tools/archives.json) takes the access rules and the control searches of 114 of them, in their own words, from commit `140fde13` ([source](https://github.com/lavallee/flip-genealogy/tree/140fde139c7e2de7c70f1468a430cf06dd0e7f45/flipgen/data/archives)).
- **Poshuk:** the idea that an archive has a mode (a program, a person, or a letter), and that unread terms are no permission.
- **SkillSpector, SkillGuardrail and cc-audit:** the idea of a check of a skill's text before an agent obeys it. The rules in [`tools/skill_check.py`](tools/skill_check.py) are written from scratch for this field.
- **strom-research:** the idea of a hook that checks an agent's web requests. The guard is written from scratch.
- **Claims, people and runs** (all three tools are written from scratch): a claim with a quote that a program checks, and copies of one record that count once, after [bullshit-detector](https://github.com/SerhiiKorniienko/bullshit-detector), [archivist-harness](https://github.com/raydeoliveira/archivist-harness), Open-Genealogy and [ex-ussr-kinship-research](https://github.com/DenisSergeevitch/ex-ussr-kinship-research); a same-person score by rules with a band for a person, after [record-linkage-commercial](https://github.com/th00masml/record-linkage-commercial) and [drex-record-linkage](https://github.com/jhoh10/drex-record-linkage); limits, stop reasons and a hand-over that says what was not checked, after [kintrace](https://github.com/kdiachenko-labs/kintrace), strom-research and [done-is-a-claim](https://github.com/okgrit/done-is-a-claim).
- **Reading old handwriting** ([`tools/reading.py`](tools/reading.py), written from scratch): a test from your own records and a table where a wrong and certain reading costs most, after [genealogy-agent-bench](https://github.com/DenisGradov/genealogy-agent-bench) and [aktreader-research](https://github.com/jakegold1647/aktreader-research); a date between its neighbours, after [ofb-werkstatt](https://github.com/thobgg/ofb-werkstatt); protected words in a correction step, after the findings of [llms_post-ocr_correction](https://github.com/Shef-AIRE/llms_post-ocr_correction); a decision bound to the image, after [archive-faery](https://github.com/jazbob101-beep/archive-faery); a word on a IIIF image as a W3C annotation, after [apud](https://github.com/cadeos/apud). ofb-werkstatt, aktreader-research and [loghi-studio](https://github.com/stiensnet-beep/loghi-studio) each measured that two models share the same error.
- **[found](https://github.com/0xBreadguy/found) (MIT):** a rule for living people that a test can prove: 110 years, an unknown birth year means living, and a made-up person as a control for the scan. **[family-migration-story](https://github.com/f/family-migration-story):** no name of a person in a request that leaves the computer. [`tools/living.py`](tools/living.py) is written from scratch.
- **[prompt-injection-scanner](https://github.com/GodModeAI2025/prompt-injection-scanner) and [Open-Genealogy](https://github.com/DigitalArchivst/Open-Genealogy):** the idea to read one text in several forms, and a record that holds an order to the agent as a test case. **[nara-catalog-mcp](https://github.com/ianderso/nara-catalog-mcp):** a monthly count for a key. **Poshuk and [open-archive-mcp](https://github.com/Outsourced-Logic-2/open-archive-mcp):** a refusal has a name and is never “nothing found”. [`tools/text_check.py`](tools/text_check.py) and [`tools/refusals.py`](tools/refusals.py) are written from scratch.

---

## 4. Public Archives, Open Data Portals & APIs

- **Library of Congress & LC Labs:**
  - Open Data Packages (`https://data.labs.loc.gov/packages/`)
  - Sanborn Maps AWS Open Data Registry (`arn:aws:s3:::loc-sanborn-maps`, `us-west-2`, managed by `LC-Labs@loc.gov`)
  - Official LoC SRU MARC21 Catalog (`https://lx2.loc.gov/sru/lcdb`), Linked Data Service (`https://id.loc.gov/`), and IIIF Image Service (`https://tile.loc.gov/image-services/iiif/`)
  - [`LibraryOfCongress/data-exploration`](https://github.com/LibraryOfCongress/data-exploration) — especially **Issue `#88`** (where community contributor `@bhesketh` confirmed in October 2026 that LoC issues official Cloudflare `User-Agent` allowlist exceptions via `https://ask.loc.gov/dataservices`).
- **Harvard `AmericanStories`:** [`dell-research-harvard/AmericanStories`](https://huggingface.co/datasets/dell-research-harvard/AmericanStories) (CC-BY-4.0) — ~20 million layout-parsed *Chronicling America* public-domain newspaper pages (1770–1964).
- **Digital Public Library of America (DPLA):** [`api.dp.la`](https://pro.dp.la/developers) — free API v2 aggregating Library of Congress and U.S. state/regional cultural-heritage collections.
- **Internet Archive (`archive.org`):** Public metadata API, `collection:library_of_congress` (166,479+ items), digitized U.S. Census microfilm reels, county histories, and full-text inside-book OCR (`inside.php`).
- **National Archives and Records Administration (NARA):** 1950 U.S. Census JSON/IIIF API (`1950census.archives.gov`) and NARA Catalog v3 API (`catalog.archives.gov`).
- **National Archives of Ireland:** Live JSON APIs for the 1901, 1911 (`api-census.nationalarchives.ie`), and 1926 (`c26-api.nationalarchives.ie`) Censuses of Ireland.
- **OpenArchieven.nl & Koninklijke Bibliotheek (KB) Delpher:** Open Dutch/Belgian civil & church registers (`api.openarch.nl`) and historic Dutch newspapers 1618–1995 (`jsru.kb.nl`).
- **State Archives Referenced in the Playbook:** Pennsylvania State Archives (open death indices PDFs), Library of Virginia (Chancery Records Index), State Historical Society of Missouri, Ohio Memory, and Vermont Digital Newspaper Project (UVM).
- **Galicia finding aids:** [PGSA, history of Polish church records](https://pgsa.org/history-of-polish-church-records/); [AGAD Warsaw, guide for genealogists](https://agad.gov.pl/wp-content/uploads/2021/02/GuideEN.pdf); [TsDIAL Lviv](https://tsdial.archives.gov.ua/) register catalogs; [Routes to Roots](https://www.rtrfoundation.org/search.php) town-by-town survival lists; [Gesher Galicia](https://www.geshergalicia.org/) Jewish Galicia research.
- **Natural Earth 5.1.2** ([naturalearthdata.com](https://www.naturalearthdata.com/), public domain): coastlines, lakes, borders, states and U.S. counties for [`ui/maps/`](https://github.com/starl3xx/ethical-genealogy-agent-kit/blob/main/ui/maps).
- **1860 census page with the household of Abraham Lincoln**, [published by the U.S. National Archives](https://www.archives.gov/research/census/presidents/lincoln) (public domain): the three handwritten words in the demo of the [human desk](tools/desk.py).
- **How each archive reads a search:** the help pages and guides that [`tools/desk_sites.py`](tools/desk_sites.py) names for each archive. `python3 tools/desk.py sites --json` lists them.
- **How the links of newspaper sites are built:** we learned many forms from the public code of [`tajchert/genealogy-research`](https://github.com/tajchert/genealogy-research) (MIT), [`Tiberriver256/kinloom`](https://github.com/Tiberriver256/kinloom) (MIT), [`richardwooding/kin`](https://github.com/richardwooding/kin) (MIT), [Gallicagram](https://github.com/regicid/docker_gallicagram), the [GLAM Workbench](https://glam-workbench.net/) of Tim Sherratt, and [ezPAARSE](https://github.com/ezpaarse-project/ezpaarse-platforms). The builders are our own. The region codes of Geneteka come from the first one.
- **National Park Service** ([Lincoln Home](https://www.nps.gov/liho/), [Ford's Theatre](https://www.nps.gov/foth/)): dates and stops for the example journeys of Abraham Lincoln in [`ui/sample/lincoln.json`](https://github.com/starl3xx/ethical-genealogy-agent-kit/blob/main/ui/sample/lincoln.json).
- **Library of Congress, Geography and Map Division**: [Colton's new railroad & county map of the United States and the Canadas](https://hdl.loc.gov/loc.gmd/g3701p.rr000410) (1860) and the [New sectional map of the State of Illinois](https://hdl.loc.gov/loc.gmd/g4101f.fi000229) (1851), both in the public domain, for [`ui/overlays/`](https://github.com/starl3xx/ethical-genealogy-agent-kit/blob/main/ui/overlays). The coordinates of the towns that place them on the globe come from Wikipedia.

---

## 5. Archival Document Restoration Tools (Optional Local Dependencies)

[`skills/archival-document-restore/`](skills/archival-document-restore/SKILL.md) documents strictly local, non-destructive workflows built atop open-source imaging software:
- **OCRmyPDF** (`ocrmypdf`) & **Tesseract OCR** (`tesseract`) for invisible searchable text layers on archival newspaper PDFs.
- **OpenCV / Pillow / ImageMagick** for deterministic, zero-AI optical cleanup of handwritten manuscripts and microfilm clippings.
- **SwinIR** and **Real-ESRGAN** (local weights only, strictly limited to photographs/paintings — never applied to handwriting, dates, or printed text).
