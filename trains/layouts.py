"""
Standard berth layouts used to generate seats for a coach.

These are TEMPLATES. The real composition of a train (how many coaches, which
type, how many berths) varies by train and by day, so check it and edit seats
in the admin if needed.

Berth codes: LB lower, MB middle, UB upper, SL side lower, SU side upper.
(The berth code "SL" is a different thing from the class code "SL" = Sleeper.)
"""

# (berth types in one bay, number of bays)
BAYS = {
    "SL": (["LB", "MB", "UB", "LB", "MB", "UB", "SL", "SU"], 9),   # 72 berths
    "3A": (["LB", "MB", "UB", "LB", "MB", "UB", "SL", "SU"], 9),   # 72 berths
    "2A": (["LB", "UB", "LB", "UB", "SL", "SU"], 9),               # 54 berths
    "1A": (["LB", "UB"], 12),                                      # 24 berths, simplified
}


def berths_for(travel_class):
    """Berth type of seat 1, 2, 3 ... of a coach of this class."""
    pattern, bays = BAYS[travel_class]
    return pattern * bays
