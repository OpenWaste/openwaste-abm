"""Small, replaceable one-day schedule for campus visitors.

Times are minutes after midnight. Walking nodes stand in for entrances and
rooms until the model has mapped campus locations.
"""

from dataclasses import dataclass


DAY_MINUTES = 24 * 60


@dataclass(frozen=True)
class DailySchedule:
    role: str
    arrival_minute: int
    departure_minute: int
    arrival_node: tuple
    destination_node: tuple


def sample_schedule(random, role, entrances, destinations):
    """Draw a provisional class/work visit; departure starts the exit trip."""
    if role == "student":
        arrival = random.choice((8, 9, 10, 13, 14, 15)) * 60
        duration = random.randint(120, 300)
    elif role == "staff":
        arrival = random.choice((8, 9)) * 60
        duration = random.randint(420, 540)
    elif role == "faculty":
        arrival = random.choice((8, 9, 10, 11, 13, 14)) * 60
        duration = random.randint(180, 480)
    else:
        raise ValueError(f"Unknown campus role: {role}")

    arrival += random.randint(-15, 15)
    entrance = random.choice(entrances)
    destination = random.choice([node for node in destinations if node != entrance])
    return DailySchedule(role, arrival, min(arrival + duration, 21 * 60), entrance, destination)
