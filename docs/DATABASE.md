# Database schema

Tables are Django models in `trains/models.py`. `USER` is Django's built-in user table.

```mermaid
erDiagram
    USER ||--o{ SAVEDSEARCH : saves
    USER ||--o{ FAVOURITETRAIN : marks
    STATION ||--o{ TRAINSTOP : "visited as"
    TRAIN ||--o{ TRAINSTOP : "has route"
    TRAIN ||--o{ COACH : has
    COACH ||--o{ SEAT : contains
    TRAIN ||--o{ JOURNEY : "runs as"
    JOURNEY ||--o{ SEATOCCUPANCY : "has data for"
    SEAT ||--o{ SEATOCCUPANCY : "known in"
    DATASOURCE ||--o{ SEATOCCUPANCY : "provided by"
    JOURNEY ||--o{ RESERVATION : holds
    SEAT ||--o{ RESERVATION : "booked as"
    TRAINSTOP ||--o{ RESERVATION : "boards at"
    TRAINSTOP ||--o{ RESERVATION : "leaves at"
    STATION ||--o{ SAVEDSEARCH : "from and to"
    TRAIN ||--o{ FAVOURITETRAIN : "favourited as"

    STATION {
        string code UK
        string name
    }
    TRAIN {
        string number UK
        string name
        date timetable_date
    }
    TRAINSTOP {
        int order
        time arrival
        time departure
        int day
    }
    COACH {
        string number
        string travel_class
    }
    SEAT {
        int number
        string berth
    }
    JOURNEY {
        date date
    }
    DATASOURCE {
        string name
        string kind
    }
    SEATOCCUPANCY {
        datetime updated_at
    }
    SAVEDSEARCH {
        string travel_class
        datetime created_at
    }
    FAVOURITETRAIN {
        datetime created_at
    }
```

## Relationships and rules

| Model | What it is | Links | Rules |
|---|---|---|---|
| `Station` | A railway station | Used by many stops and saved searches | `code` is unique (for example GWL) |
| `Train` | A train | Has many stops, coaches, journeys | `number` is unique. `timetable_date` is the date of the timetable that was imported |
| `TrainStop` | One stop on a train's route | Belongs to a train and a station | `order` is the position on the route (0, 1, 2 ...). A train cannot have two stops with the same order, or the same station twice. `day` is 1, 2, 3 ... for trains that run past midnight. A station that has stops cannot be deleted |
| `Coach` | A coach of a train | Belongs to a train, has many seats | `travel_class` is SL, 3A, 2A or 1A. Coach number is unique within a train |
| `Seat` | A berth in a coach | Belongs to a coach | `berth` is LB, MB, UB, SL (side lower) or SU (side upper). Seat number is unique within a coach |
| `Journey` | One run of a train on one date | Belongs to a train | `date` is the day the train leaves its **first** station. One journey per train and date |
| `DataSource` | Where seat data came from | Used by seat records | `kind` is SAMPLE or LIVE. Cannot be deleted while in use |
| `SeatOccupancy` | "We have data for this seat on this journey", and when it was updated | Journey, seat, data source | One per journey and seat. **No record means the seat is unknown**, never vacant |
| `Reservation` | One booked stretch of a seat | Journey, seat, boarding stop, leaving stop | Stops must belong to the journey's train. Boarding must come before leaving. It must not overlap another booking of the same seat and journey. A stop with bookings cannot be deleted on its own, but deleting the whole train removes everything |
| `SavedSearch` | A search a user saved | User, from station, to station | One per user, stations and class. At most 20 per user |
| `FavouriteTrain` | A train a user marked | User, train | One per user and train |

## How the pieces answer "is this seat vacant?"

1. Find the passenger's boarding and leaving stops on the train's route. Their `order` numbers are
   the start and end of the journey.
2. Load the seat's `Reservation` rows for that journey. Each one covers the stretch from its boarding
   stop's `order` to its leaving stop's `order`.
3. A seat is vacant for the whole journey if no reservation overlaps the passenger's stretch.
   It is partial if some do, and occupied if the whole stretch is covered.
4. No `SeatOccupancy` row for that seat and journey means unknown.

## Privacy

No table stores a passenger's name, phone number, e-mail, age, gender, address or PNR.
A booking records only a seat and the stretch it is booked for. Tests check that no such fields exist.
