"""Small, replaceable one-day schedule for campus visitors.

Times are minutes after midnight. Location IDs identify visits; walking nodes
are their provisional access points on the pedestrian network.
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
    arrival_location_id: str | None = None
    destination_location_id: str | None = None


def sample_schedule(random, role, entrances, destinations, location_nodes=None):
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
    node_for = (lambda location: location_nodes[location]) if location_nodes is not None else (lambda node: node)
    candidates = [destination for destination in destinations
                  if node_for(destination) != node_for(entrance)]
    # Co-located locations still represent valid visits with no walking required.
    destination = random.choice(candidates or list(destinations))
    return DailySchedule(
        role, arrival, min(arrival + duration, 21 * 60),
        node_for(entrance), node_for(destination),
        entrance if location_nodes is not None else None,
        destination if location_nodes is not None else None,
    )
