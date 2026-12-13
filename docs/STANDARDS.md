# Standards and conventions

This page lists only the standards and conventions the repository **actually follows**, with where
each one is applied and a file to check. Two kinds of entries are kept apart:

- **Stated** — the repository itself declares or documents the standard or convention.
- **Observed** — the repository does not name the standard, but its files were checked against it
  for this page (method given). These entries are marked **[CONFIRM: Altuğ]**, so you can decide
  whether to claim them as standards the project follows.

External pages were checked on 2026-12-13. The OMG and ISO pages refuse automated requests
(HTTP 403), so their URLs are given as the official references but their text was not read.

| # | Standard / convention | Kind | Where it is applied | Evidence |
|---|---|---|---|---|
| 1 | **UML 2.5** (OMG Unified Modeling Language; current revision 2.5.1, <https://www.omg.org/spec/UML/2.5.1/About-UML>) | Stated | Component, sequence, deployment and activity diagrams | [`docs/uml/`](uml/) (`*.puml` sources, `*.svg` rendered with PlantUML 1.2026.10, <https://plantuml.com/>) |
| 2 | **Requirement statements and verification methods in the style of ISO/IEC/IEEE 29148** (<https://www.iso.org/standard/72089.html>) | Observed — **[CONFIRM: Altuğ]** | Numbered FR/NFR "shall" statements, each with a source and a verification method (Test, Demonstration, Analysis, Inspection), plus a traceability matrix. The document does not name ISO/IEC/IEEE 29148 and does not claim conformance. | [`docs/REQUIREMENTS.md`](REQUIREMENTS.md) "Verification methods", §1, §2, §4; checked automatically by `tests/test_traceability.py` |
| 3 | **SHA-256** (FIPS 180-4, <https://csrc.nist.gov/pubs/fips/180-4/upd1/final>) | Stated (SHA-256 is named; FIPS 180-4 is not) | Replay manifests (`files[].sha256`), frozen job lists, model hashes, reference manifests | `replay/CONTRACT.md` `manifest.json`; `rl/results/real_plan_study/phase_c/jobs.json` and `rl/results/real_plan_study/v3_exploratory/jobs_v3.json` (REQ FR-13); `rl/cloud/reference/MANIFEST.json`; `rl/models/final/README.md`. Computed with Python `hashlib.sha256` (e.g. `replay/record_episode.py` `sha256_file`); the Python docs list SHA256 among "the FIPS secure hash algorithms" (<https://docs.python.org/3/library/hashlib.html>) |
| 4 | **JSON Schema, draft 2020-12** (<https://json-schema.org/draft/2020-12>) | Stated | Normative definition of every replay file | All 8 files in `replay/schema/` declare `"$schema": "https://json-schema.org/draft/2020-12/schema"`; `replay/CONTRACT.md`: "JSON Schemas in `replay/schema/` are the normative definition" |
| 5 | **JSON** (RFC 8259, <https://www.rfc-editor.org/rfc/rfc8259>) | Observed — **[CONFIRM: Altuğ]** | `manifest.json`, `metrics.json`, `replay/network/*.json`, frozen job lists | Written with Python's `json` module (e.g. `replay/record_episode.py` `json.dumps`). The Python docs specify the format by RFC 7159, which RFC 8259 obsoletes (<https://docs.python.org/3/library/json.html>; RFC 8259 header "Obsoletes: 7159") |
| 6 | **CSV** (RFC 4180, <https://www.rfc-editor.org/rfc/rfc4180>) | Observed — **[CONFIRM: Altuğ]** | `vehicles.csv.gz`, `signals.csv.gz`, `events.csv`; per-episode result CSVs | Written with Python's `csv.writer` default dialect (`replay/record_episode.py` `_write_vehicles`, `_write_signals`, `_write_events`): a header row, comma separator, CRLF line ends (checked in `replay/demo/normal_1x_RL/vehicles.csv.gz`). The Python docs note that CSV was in use before RFC 4180 described it and that implementations differ (<https://docs.python.org/3/library/csv.html>) |
| 7 | **gzip file format** (RFC 1952, <https://www.rfc-editor.org/rfc/rfc1952>) | Observed — **[CONFIRM: Altuğ]** | `vehicles.csv.gz`, `signals.csv.gz` in every replay; `sumo/v2s/osm.net.xml.gz` | Written with Python `gzip.open` (`replay/record_episode.py`); the files start with the gzip magic bytes `1f 8b 08` (checked in `replay/demo/normal_1x_RL/vehicles.csv.gz`) |
| 8 | **UTF-8** (RFC 3629, <https://www.rfc-editor.org/rfc/rfc3629>) | Stated | Text I/O of the golden run, the replay exporters and the tests, regardless of the OS locale | `SETUP.md` §4 "Windows: non-UTF-8 locale"; REQ NFR-06; e.g. `replay/record_episode.py` opens files with `encoding="utf-8"` |
| 9 | **Byte-exact storage of hashed files** (Git `-text` attribute, LF) | Stated (project convention) | Replays, frozen study files, hashed inputs | `.gitattributes`; REQ NFR-05; `tests/test_portability.py` |
| 10 | **BibTeX** | Stated (file format) | Literature references | `thesis/literature/references.bib` (entries `@inproceedings`, `@article`, `@misc`) |
| 11 | **Pre-registration** (practice described in `nosek2018preregistration`) | Stated (project method) | Real-plan study and earlier protocols, committed before runs | `rl/results/real_plan_study/PREREGISTRATION.md` header; `rl/configs/PROTOCOL_*.md`; see D-12 in [`DESIGN_DECISIONS.md`](DESIGN_DECISIONS.md) |
| 12 | **ITE clearance interval** for the 3 s all-red, `r = (W + L) / v` | Stated (project uses the formula) | All-red length of every transition | `rl/configs/PROTOCOL_ALLRED.md` (Step 0); `PREREGISTRATION.md` §2 (yellow 3 s "project ITE value"). The ITE publication itself is not in `references.bib`: **[CONFIRM: Altuğ]** which ITE document to cite |
| 13 | **UTM map projection** (zone 36N), applied by SUMO netconvert | Stated | Network coordinates and the SUMO → Unity mapping | `replay/CONTRACT.md` "Coordinate system" |
| 14 | **Requirement IDs `FR-nn` / `NFR-nn`** and pytest markers `@pytest.mark.req(...)` | Stated (project convention) | Requirements and tests | `docs/REQUIREMENTS.md`; `tests/test_traceability.py` |
| 15 | **Data provenance fields** (`value`, `source`, `retrieved`, `verified`) and the **PROVISIONAL** label | Stated (project convention) | Every real-world value | `CLAUDE.md` "Data provenance rule"; REQ NFR-10 |

## Not listed

The following are **not** listed because the repository shows no evidence that they are followed:
a coding style standard (for example PEP 8; there is no linter configuration), semantic versioning
(contract versions `1.0`/`1.1` are described in `replay/CONTRACT.md` "Changelog", but SemVer is not
named), and any security, accessibility or quality-management standard.
