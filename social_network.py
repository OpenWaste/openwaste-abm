"""Bounded campus acquaintance network; ranges are provisional assumptions."""
import networkx as nx


def build_social_network(people, rng, config):
    graph = nx.Graph()
    remaining = {}
    for person in people:
        low, high = config['acquaintance_ranges'][person.daily_schedule.role]
        target = min(rng.randint(low, high), max(0, len(people)-1))
        graph.add_node(person.unique_id, agent_ref=person, target_degree=target)
        remaining[person.unique_id] = target

    def connect(a, b):
        if a != b and remaining[a] and remaining[b] and not graph.has_edge(a, b):
            graph.add_edge(a, b)
            remaining[a] -= 1
            remaining[b] -= 1

    # Only a few immediate predecessors: bounded work even at busy entrances.
    entrances = {}
    for person in sorted(people, key=lambda p: (p.daily_schedule.arrival_minute, p.unique_id)):
        schedule = person.daily_schedule
        previous = entrances.setdefault(schedule.arrival_node, [])
        for other in previous[-config['arrival_neighbor_count']:]:
            if schedule.arrival_minute-other.daily_schedule.arrival_minute <= config['arrival_window_minutes']:
                if rng.random() < config['arrival_acquaintance_probability']:
                    connect(person.unique_id, other.unique_id)
        previous.append(person)

    # Randomly match remaining degree slots. Reject self/duplicate ties; a
    # bounded number of retries may leave small shortfalls, never excess ties.
    for _ in range(8):
        slots = [node for node, count in remaining.items() for _ in range(count)]
        if len(slots) < 2:
            break
        rng.shuffle(slots)
        for a, b in zip(slots[::2], slots[1::2]):
            connect(a, b)
    return graph
