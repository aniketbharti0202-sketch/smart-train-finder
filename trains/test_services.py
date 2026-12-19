from django.test import SimpleTestCase

from trains.services import SeatResult, check_seat, merge_legs

# Route orders: GWL=0, VGLJ=1, BINA=2, BPL=3
GWL, VGLJ, BINA, BPL = 0, 1, 2, 3

SEATS = {
    "S2-23": [(GWL, BINA)],
    "S2-24": [(GWL, VGLJ)],
    "S3-41": [],
    "S4-34": [(GWL, VGLJ), (VGLJ, BINA)],
    "S5-10": [(GWL, BPL)],
    "S5-11": None,
}


def statuses(start, end):
    return {name: check_seat(bookings, start, end).status
            for name, bookings in SEATS.items()}


class JourneyTests(SimpleTestCase):
    def test_gwl_to_bpl_only_s3_41_is_vacant(self):
        self.assertEqual(statuses(GWL, BPL), {
            "S2-23": "partial", "S2-24": "partial", "S3-41": "vacant",
            "S4-34": "partial", "S5-10": "occupied", "S5-11": "unknown"})

    def test_bina_to_bpl_four_seats_are_vacant(self):
        self.assertEqual(statuses(BINA, BPL), {
            "S2-23": "vacant", "S2-24": "vacant", "S3-41": "vacant",
            "S4-34": "vacant", "S5-10": "occupied", "S5-11": "unknown"})

    def test_vgl_to_bpl(self):
        self.assertEqual(statuses(VGLJ, BPL), {
            "S2-23": "partial", "S2-24": "vacant", "S3-41": "vacant",
            "S4-34": "partial", "S5-10": "occupied", "S5-11": "unknown"})

    def test_gwl_to_vgl(self):
        self.assertEqual(statuses(GWL, VGLJ), {
            "S2-23": "occupied", "S2-24": "occupied", "S3-41": "vacant",
            "S4-34": "occupied", "S5-10": "occupied", "S5-11": "unknown"})


class BoundaryTests(SimpleTestCase):
    def test_booking_that_starts_where_journey_ends_does_not_block(self):
        self.assertEqual(check_seat([(BINA, BPL)], GWL, BINA).status, "vacant")

    def test_booking_that_ends_where_journey_starts_does_not_block(self):
        self.assertEqual(check_seat([(GWL, BINA)], BINA, BPL).status, "vacant")

    def test_one_leg_overlap_blocks(self):
        self.assertEqual(check_seat([(VGLJ, BINA)], GWL, BPL).status, "partial")

    def test_booking_larger_than_journey_blocks_everything(self):
        self.assertEqual(check_seat([(GWL, BPL)], VGLJ, BINA).status, "occupied")


class DetailTests(SimpleTestCase):
    def test_partial_seat_reports_both_ranges(self):
        result = check_seat([(GWL, BINA)], GWL, BPL)
        self.assertEqual(result, SeatResult("partial", [(BINA, BPL)], [(GWL, BINA)]))

    def test_adjacent_bookings_merge_into_one_occupied_range(self):
        result = check_seat(SEATS["S4-34"], GWL, BPL)
        self.assertEqual(result.occupied, [(GWL, BINA)])
        self.assertEqual(result.vacant, [(BINA, BPL)])

    def test_two_separate_gaps(self):
        result = check_seat([(VGLJ, BINA)], GWL, BPL)
        self.assertEqual(result.vacant, [(GWL, VGLJ), (BINA, BPL)])

    def test_merge_legs(self):
        self.assertEqual(merge_legs([0, 1, 3]), [(0, 2), (3, 4)])


class SafetyTests(SimpleTestCase):
    def test_missing_data_is_unknown_not_vacant(self):
        self.assertEqual(check_seat(None, GWL, BPL).status, "unknown")

    def test_broken_reservation_is_unknown(self):
        for bad in ([(BINA, VGLJ)], [(1, 1)], [("a", "b")], [(1,)], [None]):
            self.assertEqual(check_seat(bad, GWL, BPL).status, "unknown")

    def test_empty_journey_is_rejected(self):
        with self.assertRaises(ValueError):
            check_seat([], BINA, BINA)

    def test_backward_journey_is_rejected(self):
        with self.assertRaises(ValueError):
            check_seat([], BPL, GWL)
