def check_seat(booked_segments, route, start, end):
    positions = {station: i for i, station in enumerate(route)}

    for booked_from, booked_to in booked_segments:
        a = positions[booked_from]
        b = positions[booked_to]

        if max(start, a) < min(end, b):
            return False

    return True