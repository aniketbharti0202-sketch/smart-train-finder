# Testing Documentation

Project: Smart Train Seat Vacancy Finder (Django 5.2, SQLite in development)

This document explains how the project is tested, what the tests cover, what was measured, and what is **not** covered. Numbers below were measured in December 2026. Re-run the commands after any change and update them.

## 1. Summary

| Item | Result |
|---|---|
| Automated tests | 174, all passing |
| Statement coverage | 99% (878 statements, 13 not measured, see section 6) |
| Test database | SQLite (the production database, PostgreSQL, still has to be tested, see section 8) |
| Seat data used in tests | Synthetic (SAMPLE). No real passenger data exists anywhere in the project |

## 2. How to run

```powershell
# from the project folder, with the virtual environment active
python manage.py test trains            # run everything (about 45 seconds)
python manage.py test trains.test_services   # run one file
python manage.py test trains.test_services.JourneyTests.test_gwl_to_bpl_only_s3_41_is_vacant   # one test
```

Coverage report:

```powershell
pip install coverage
coverage run manage.py test trains
coverage report          # table in the terminal, with the missing line numbers
coverage html            # detailed report: open htmlcov\index.html in a browser
```

Dependency vulnerability scan:

```powershell
pip install pip-audit
pip-audit
```

Production settings check (use a separate terminal, and remove the variables afterwards):

```powershell
$env:DEBUG = "False"
$env:ALLOWED_HOSTS = "example.com"
$env:SECRET_KEY = python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"
python manage.py check --deploy
Remove-Item Env:DEBUG, Env:ALLOWED_HOSTS, Env:SECRET_KEY
```

## 3. What is tested, file by file

| Test file | Tests | What it proves |
|---|---|---|
| `test_services.py` | 16 | The seat-vacancy algorithm: overlap rules, boundaries, merging of ranges, unknown and broken data |
| `test_vacancy.py` | 16 | Vacancy reports built from the database: statuses per seat, labels (SAMPLE, LIVE, OUTDATED, NO DATA), seat page and its coloured buttons and filters |
| `test_providers.py` | 27 | CSV vacancy import: validation, replacement of old bookings, rejection of bad rows, the admin import page, permissions |
| `test_imports.py` | 19 | Timetable import (`import_train`): latest run only, halts only, day numbers, re-import safety, stale trains, bad files, station names |
| `test_layouts.py` | 19 | Coach layouts (berth counts and order), coach generator, synthetic demo bookings |
| `test_integrity.py` | 21 | Data rules: invalid or overlapping bookings are refused, database uniqueness, delete rules, readable model names |
| `test_accounts.py` | 20 | Sorting, registration, login, logout, saved searches, favourites, access control |
| `test_security.py` | 19 | Security headers, login throttling, CSRF, GET-only protection, production settings check |
| `test_booking.py` | 9 | The "Book on official site" page: fixed links, escaping, no injected links |
| `test_performance.py` | 8 | Query counts stay constant as data grows, admin pages stay fast, compression, CSRF token masking |
| **Total** | **174** | |

## 4. The core algorithm: test cases

Route used in the examples: Gwalior (0), Jhansi (1), Bina (2), Bhopal (3). A booking `(from, to)` blocks the legs where `from <= leg < to`. A booking that ends where the journey starts, or starts where it ends, does **not** block it.

| Seat | Bookings | GWL to BPL | BINA to BPL | VGLJ to BPL |
|---|---|---|---|---|
| S2-23 | GWL to BINA | partial | vacant | partial |
| S2-24 | GWL to VGLJ | partial | vacant | vacant |
| S3-41 | none | vacant | vacant | vacant |
| S4-34 | GWL to VGLJ, VGLJ to BINA | partial | vacant | partial |
| S5-10 | GWL to BPL | occupied | occupied | occupied |
| S5-11 | no data | unknown | unknown | unknown |

Edge cases covered by tests:

- Boundary: a booking that only touches the journey at a station does not block it.
- A booking larger than the journey blocks it completely.
- Two bookings on one seat; adjacent bookings merge into one occupied range; two separate gaps are reported separately.
- Missing data (`None`) gives "unknown", never "vacant".
- Broken records (backward, equal stops, text instead of numbers, wrong shape) give "unknown".
- A journey whose start is not before its end is rejected with an error.

LIVE data older than 6 hours is treated as unknown and the page is labelled OUTDATED. SAMPLE data is always labelled SAMPLE.

## 5. Data integrity and security checks

Integrity (`test_integrity.py`, `test_providers.py`):

- A booking must belong to the journey's train, board before it alights, and must not overlap another booking on the same seat.
- The database refuses duplicate stations, trains, stops, coaches, seats, journeys, seat records, saved searches and favourites, even if the Python checks are skipped.
- A station or data source that is in use cannot be deleted. A stop with bookings cannot be deleted on its own. Deleting a whole train removes everything that belongs to it.
- Importing a vacancy file accepts a seat only if **all** of its rows are valid. A rejected seat keeps its old data.
- Re-importing a timetable never destroys bookings: if the route is unchanged only the times are refreshed, and if the route changed while bookings exist, the train is skipped with a message.
- No model stores a passenger name, phone, e-mail, age, gender, address or PNR.

Security (`test_security.py` and settings):

- Content-Security-Policy, X-Frame-Options, X-Content-Type-Options and Permissions-Policy headers on public pages. No inline scripts exist (the policy would block them).
- After 5 wrong passwords for one username from one address, login is blocked for 15 minutes. Strange usernames (empty, 5,000 characters, other scripts) do not crash it.
- Every state-changing page refuses GET requests; forms without a CSRF token are refused; staff-only pages refuse normal users.
- The "next" address of forms can never send a user to another website. The booking links are fixed in code and cannot be changed through the address.
- Production settings pass `manage.py check --deploy` with no issues, and the site refuses to start without a SECRET_KEY.
- Uploads (admin vacancy import): staff only, 2 MB limit, UTF-8 text only.

Dependency scan (`pip-audit`): result on ______ (date): ______________________

## 6. Performance measurements

Measured on a development laptop with SQLite and a test database of 6,180 seats, 41,063 seat records and 94,806 bookings (six trains with 414 to 1,152 seats each, 7 days of data). These are not load-test numbers; they show how the pages behave with one user.

| Measurement | Result |
|---|---|
| Seat page (720 seats), database queries | 6 for visitors, 8 for logged-in users, the same for 1 or 10 coaches |
| Seat page, time on the server | about 110 to 180 ms |
| Seat page size | 453 KB plain, 16 KB compressed (97% smaller) |
| Admin list pages, 100 rows | 5 to 7 queries each |
| Admin "add booking" page | 8,915 queries and 5 seconds with dropdowns; 3 queries and 15 ms with ID boxes (`raw_id_fields`) |
| Demo data for one 1,152-seat train, 7 days | about 19 seconds |

The tests in `test_performance.py` count queries instead of measuring time, because timing tests fail on slow machines. Two deliberate bugs (an admin dropdown and a missing `select_related`) were inserted to check that these tests really fail when performance gets worse.

Note: Django's admin already joins related rows for list pages, so an explicit `list_select_related` was not needed and was removed.

## 7. Manual test checklist

Run through this after every deployment. Write the date and tick each line.

| # | Test | Expected | Date | Pass |
|---|---|---|---|---|
| 1 | Home page opens on a phone-sized window | No sideways scrolling | | |
| 2 | Search GWL to BPL with an empty form | Browser asks to fill the fields | | |
| 3 | Search with the same station twice | Red "must be different" message | | |
| 4 | Swap button | Stations exchange | | |
| 5 | Search a route with no train | "No direct train found" | | |
| 6 | Sort by duration, then by departure | Order changes correctly | | |
| 7 | View seats | Coaches, coloured seats, SAMPLE badge | | |
| 8 | Click a partial seat | Vacant and occupied stations shown | | |
| 9 | Filters: completely vacant, coach, berth, reset | Seat count changes; reset restores all | | |
| 10 | Date with no data | NO DATA label, seats unknown | | |
| 11 | Register, log out, log in | Works; dashboard opens | | |
| 12 | Wrong password 5 times | Login blocked message | | |
| 13 | Save a search, save a train, remove them | Dashboard updates | | |
| 14 | "Book on official site" | Warning shown; the three official links open in new tabs | | |
| 15 | Admin: import `sample_vacancy.csv` | "5 seats imported", one problem reported | | |
| 16 | Admin: open "Add reservation" | Opens quickly (no giant dropdown) | | |
| 17 | Browser developer tools, Network tab | `Content-Encoding: gzip`, CSP header on public pages | | |
| 18 | `/admin/` while logged out | Redirected to login | | |

## 8. Known limitations (not covered)

- **PostgreSQL**: all tests run on SQLite. Run the full suite again on PostgreSQL before going live.
- **`config/settings.py`** shows 74% coverage because the production branch runs in a separate process (`check --deploy`) that the coverage tool does not follow. The behaviour is tested, but not measured.
- **No automated browser tests**: the JavaScript (swap, validation, seat click, filters) was checked by hand in a real browser, with no policy violations, but there are no committed browser tests.
- **No load or stress testing.** Numbers in section 6 are for a single user.
- **Login throttling** uses a per-process cache. With several server processes the limit is per process. The admin login page is not throttled.
- **Bootstrap is loaded from a CDN** without an integrity hash.
- **Live data** is not implemented. The live provider is a placeholder, so LIVE and OUTDATED labels are tested only with simulated records.
- **Real railway data**: timetables come from an unofficial dataset, station names come from a 2016 dataset plus a few manual entries, and coach layouts are standard templates, not the real composition of a train.
- **Import speed**: importing vacancy data takes about 2 ms per seat. It is fine for demos, but a large national import would need batching.
