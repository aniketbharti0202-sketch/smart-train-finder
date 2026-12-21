# Architecture

A picture of how the pieces fit together. GitHub draws the diagrams below from text. Ready-made
images are in this folder too: `architecture.png`, `request-flow.png`.

## 1. Components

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

| Part | Job |
|---|---|
| Browser | HTML, CSS (Bootstrap) and a little JavaScript: station suggestions, swap button, seat details, seat filters |
| Middleware | Compresses pages, adds security headers, checks CSRF tokens, keeps login sessions |
| `views.py` | One function per page: search, seats, book, register, dashboard, saved searches, favourites |
| `services.py` | The seat-vacancy algorithm and the seat report for one train |
| `providers.py` | Turns a data source (a CSV file today, an authorised live provider later) into seat records, checks them, and stores them |
| Management commands | Load timetables, station names, vacancy data, coach layouts and demo data from the command line |
| Django admin | Manage all data; includes a page to upload a vacancy CSV |
| Database | SQLite while developing, PostgreSQL in production |
| Official platforms | The site only **links** to IRCTC and RailOne. It takes no payment and sells no tickets |

Static timetable data and live seat data are kept apart on purpose. A timetable changes rarely.
Seat data changes by the minute, so every seat report says where its data came from
(SAMPLE, LIVE) or that it is OUTDATED or missing (NO DATA).

## 2. What happens when someone looks at seats

```mermaid
sequenceDiagram
    actor V as Visitor
    participant B as Browser
    participant D as Django view
    participant S as build_report
    participant DB as Database
    V->>B: Search GWL to BPL, date, class
    B->>D: GET /?source=GWL&destination=BPL
    D->>DB: find trains that stop at both stations in order
    D-->>B: list of trains, sorted
    V->>B: View seats
    B->>D: GET /train/01028/
    D->>S: build_report(train, date, from, to, class)
    S->>DB: stops, journey, seats, seat data, bookings
    S->>S: check_seat() for every seat (interval overlap)
    S-->>D: seats with status, plus label SAMPLE, LIVE or OUTDATED
    D-->>B: HTML page (compressed) with coloured seats
    V->>B: Click a seat
    B-->>V: details shown from the page itself (no new request)
```

Key points:

- The database is asked for the seat data of a whole train in a handful of queries. The number of
  queries does not grow with the number of seats (a test guards this).
- A seat with no data is shown as **unknown**, never as vacant.
- Clicking a seat needs no new request: the details are already in the page.

## 3. Why these choices

| Choice | Reason |
|---|---|
| Django with server-rendered pages | One language for the whole site, built-in admin, login, forms and security |
| No React | Not needed for this size, and the brief asked to avoid extra technology |
| A provider layer | Live data can be added later without touching the algorithm or the pages |
| `Reservation` stores stops, not station names | Overlaps are decided with the order of stops on the train's own route |
| Seat records and bookings are separate | "We have data for this seat" and "this seat is booked" are different facts |
