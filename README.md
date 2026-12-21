# Smart Train Seat Vacancy Finder

A web application that helps passengers find seats that are **vacant for their whole journey**, not just
somewhere on the train.

Example: a passenger travels from Gwalior (GWL) to Bhopal (BPL). One seat may be free from Gwalior to
Jhansi only, another from Bina to Bhopal only, and a third for the entire trip. Showing "3 seats vacant"
is not helpful. This project checks every seat against the train's ordered route and shows which seats are
vacant, partly vacant or occupied **for the stretch the passenger actually travels**.

Built with Python and Django as a full-stack portfolio project (B.Tech CSE).

## Important notice

- This project is **not connected to** Indian Railways, IRCTC, CRIS or any railway authority.
- It **does not sell tickets and does not take payments**. The "Book on official site" page only links to the
  IRCTC website and the RailOne app.
- **Seat data is SAMPLE data** (created by scripts, not real). Real, live seat availability is not
  publicly available through an official open API, and this project does not scrape railway websites or
  bypass any protection. Every seat page shows a label: SAMPLE, LIVE, OUTDATED or NO DATA.
- Train timetables come from an **unofficial dataset** and may be out of date. Always confirm on an
  official platform before travelling.

## Features

| Feature | Status |
|---|---|
| Train search by source, destination, date and class, with station suggestions and a swap button | Done. The date is used for seat data only; running days of a train are not checked yet |
| Train information: number, name, times, duration | Done. Intermediate stations and a list of available classes are not shown yet |
| Coach-wise seat vacancy: coaches, seat numbers, berth types | Done |
| Segment-wise vacancy: vacant, partial or occupied for the requested stretch, with the exact stations | Done (the core feature) |
| Visual coach layout with colours (green vacant, yellow partial, red occupied, grey unknown) and click for details | Done as a seat grid per coach, not a true bay-by-bay drawing |
| Filters (coach, berth, completely vacant, partly vacant) and sorting (departure time, duration) | Done |
| User accounts: register, log in, log out, saved searches, favourite trains | Done |
| Admin dashboard: stations, trains, routes, coaches, seats, bookings, data sources, vacancy CSV import | Done |
| Data labels SAMPLE, LIVE, OUTDATED | Done. No live provider is connected, only a placeholder |
| Link to official booking platforms | Done (links only) |

## Screenshots

| Search results | Coach layout |
|---|---|
| ![Search results](docs/screenshots/search-results.png) | ![Coach layout](docs/screenshots/coach-layout.png) |

| Dashboard | Admin vacancy import |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Admin import](docs/screenshots/admin-import.png) |

## How the vacancy algorithm works

Every station on a train's route has a position number: GWL = 0, Jhansi (VGLJ) = 1, Bina (BINA) = 2,
Bhopal (BPL) = 3. A journey is a stretch of **legs** between neighbouring stations. A booking from
position `a` to position `b` occupies the legs where `a <= leg < b`. A seat is free again at the station
where the previous passenger leaves, so a booking that only touches the journey at one station does not block it.

| Seat | Bookings | GWL to BPL | BINA to BPL |
|---|---|---|---|
| S2-23 | GWL to BINA | partial | vacant |
| S3-41 | none | vacant | vacant |
| S4-34 | GWL to VGLJ, VGLJ to BINA | partial | vacant |
| S5-10 | GWL to BPL | occupied | occupied |
| S5-11 | no data | unknown | unknown |

Rules the code follows (all covered by tests):

1. Missing data is **unknown**, never vacant.
2. Broken records (backward stops, text instead of numbers) make the seat unknown.
3. A seat with several bookings is checked leg by leg against all of them.
4. LIVE data older than six hours is treated as unknown and labelled OUTDATED.

The code is in `trains/services.py` (`check_seat`, `build_report`).

## Architecture

```mermaid
flowchart TB
    user(["Visitor or admin<br/>(web browser)"]) -->|HTTPS| mw

    subgraph django["Django application"]
        mw["Middleware<br/>gzip, security headers, CSRF, sessions"] --> urls["urls.py"]
        urls --> views["views.py<br/>search, seats, book, accounts"]
        views --> tpl["Templates<br/>Bootstrap, CSS, JavaScript"]
        views --> svc["services.py<br/>seat-vacancy algorithm"]
        adm["Django admin<br/>with vacancy CSV import"] --> prov
        cmds["Management commands<br/>import_train, import_stations,<br/>import_vacancy, generate_coaches,<br/>seed_sample, seed_demo_bookings"] --> prov
        prov["providers.py<br/>CsvProvider and a LiveProvider placeholder"]
    end

    views --> db[("Database<br/>SQLite now, PostgreSQL later")]
    svc --> db
    prov --> db
    adm --> db
    cmds --> db

    files[/"Files: timetable CSV, stations.json, vacancy CSV"/] --> cmds
    files --> adm
    live[/"Authorised live data provider<br/>(not connected yet)"/] -.-> prov
    user -.->|"link only, no payment on this site"| official["IRCTC website / RailOne app"]
```

More detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (request flow) and
[docs/DATABASE.md](docs/DATABASE.md) (tables and relationships).

## Technology

| Part | Choice |
|---|---|
| Backend | Python, Django 5.2 |
| Frontend | HTML5, CSS3, JavaScript, Bootstrap 5.3 (no React) |
| Database | SQLite in development, PostgreSQL planned for production |
| Tools | VS Code, Git and GitHub |

## Quick start (Windows PowerShell)

You need Python 3.12 or newer and Git.

```powershell
git clone https://github.comcaniketbharti0202-sketch/smart-train-finder.git
cd smart-train-finder
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

Create the settings file `.env` (it holds your secret key and is never committed):

```powershell
python -c "from django.core.management.utils import get_random_secret_key as g; print('DEBUG=True'); print('SECRET_KEY=' + chr(39) + g() + chr(39))" | Out-File -Encoding ascii .env
```

Set up the database, add sample data and start the site:

```powershell
python manage.py migrate
python manage.py createsuperuser
python manage.py seed_sample
python manage.py runserver
```

Open http://127.0.0.1:8000/ and search GWL to BPL for today's date. The admin is at
http://127.0.0.1:8000/admin/. On macOS or Linux, activate with `source venv/bin/activate` and write
the `.env` file with the same Python command, redirecting the output with `>` instead of `Out-File`.

## Loading more data

Timetable and station files are not stored in the repository. Put them in a `data/` folder (git ignores it).

```powershell
# 1. Timetables: one CSV per train (columns date, train_no, train_name, train_type, seq,
#    station_code, halts_here, sch_arrival, sch_arrival_date, sch_departure)
python manage.py import_train "data\*.csv" --since 2026-08-01

# 2. Real station names (from the DataMeet railways project)
Invoke-WebRequest "https://raw.githubusercontent.com/datameet/railways/master/stations.json" -OutFile data\stations.json
python manage.py import_stations data\stations.json

# 3. Coaches and seats for a train (standard layouts, not the real composition)
python manage.py generate_coaches 01028 --sleeper S1 S2 S3 --ac3 B1 B2 --ac2 A1

# 4. Synthetic bookings for the next 7 days, labelled SAMPLE
python manage.py seed_demo_bookings 01028 --days 7
```

To load your own vacancy data, use the admin page **Data sources, Import vacancy CSV**, or
`python manage.py import_vacancy file.csv --source "Demo data"`. An example file is in
`trains/fixtures/sample_vacancy.csv`.

| Command | What it does |
|---|---|
| `seed_sample` | Small demo train "Sample Express" (GWL to BPL) with six seats, for the next 7 days. Safe to run again |
| `import_train` | Imports the latest run of each train from its CSV. Skips old, empty and unclear files. Safe to repeat |
| `import_stations` | Replaces station codes with real names, only for stations already in the database |
| `generate_coaches` | Creates coaches and seats from a standard layout (Sleeper and 3AC 72 berths, 2AC 54, 1AC 24) |
| `seed_demo_bookings` | Creates random but repeatable bookings, always marked SAMPLE |
| `import_vacancy` | Imports a vacancy CSV. A seat is imported only if all its rows are valid |

## Testing

```powershell
python manage.py test trains      # 174 tests
coverage run manage.py test trains
coverage report                   # 99% of statements
```

Details, the manual checklist and the limits of the testing are in [TESTING.md](TESTING.md).

## Security

- Secrets come from environment variables (`.env`). Debug is off unless switched on.
- Production settings use https, secure cookies and HSTS, and pass Django's `check --deploy`.
- Content-Security-Policy and other browser protections; CSRF protection on every form.
- Login is slowed down after five wrong passwords.
- No passenger personal data is stored anywhere.
- External links are fixed in the code, so the site cannot be used to send visitors elsewhere.

## Project structure

```
smart-train-finder/
  config/                 settings, root URLs
  trains/
    models.py             database models
    views.py, urls.py     pages and addresses
    services.py           the vacancy algorithm and seat report
    providers.py          CSV provider, live-provider placeholder, importer
    layouts.py            standard coach layouts
    booking.py            the fixed official links
    middleware.py, auth_views.py, forms.py, admin.py
    management/commands/  import and seed commands
    templates/, static/   pages, CSS and JavaScript
    fixtures/             station names added by hand, sample vacancy file
    test_*.py             the automated tests
  docs/                   architecture, database, screenshots
  phase1/                 the first static HTML/CSS/JavaScript prototype
  TESTING.md  README.md  LICENSE  requirements.txt  requirements-dev.txt
```

## Known limitations and ideas

- Live seat data is not connected. The code has a clearly marked place for an **authorised** provider.
- Running days of a train are not checked, and intermediate stops are not shown yet.
- Coach layouts are standard templates, not each train's real composition.
- The seat view is a grid per coach, not a bay-by-bay picture of the coach.
- Tests run on SQLite. They must be repeated on PostgreSQL before deployment.
- Next steps: deploy to a cloud host with PostgreSQL, show intermediate stops and running days, a
  bay-shaped coach drawing, and automated browser tests.

## Data sources and credits

| Data | Source | Note |
|---|---|---|
| Timetables | A public Kaggle dataset of Indian Railways stop-level data | Unofficial. Check the dataset's own licence before reuse. The files are not included here |
| Station names | [DataMeet railways](https://github.com/datameet/railways), file `stations.json` | Published as CC0. From 2016, so newer stations are added by hand in `trains/fixtures/station_names_manual.csv` |
| Seat and booking data | Created by the scripts in this project | Synthetic |

Libraries: Django (BSD licence), Bootstrap (MIT licence). Names such as IRCTC, RailOne and Indian
Railways belong to their owners and are used only to describe where tickets can be bought.

## Licence

MIT. See [LICENSE](LICENSE).
