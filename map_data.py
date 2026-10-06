"""Presentation-only geographic snapshots, independent of the map widget."""
from functools import lru_cache

from pyproj import Transformer


PERSON_COLORS = {
    "engaged_sorter": "#15803d",
    "eager_sorter": "#d97706",
    "uninvolved": "#dc2626",
    "passive_knower": "#2563eb",
}


@lru_cache(maxsize=8)
def geographic_transformer(crs):
    return Transformer.from_crs(crs, "EPSG:4326", always_xy=True)


def xy_to_latlon(model, geometry):
    lon, lat = geographic_transformer(str(model.crs)).transform(geometry.x, geometry.y)
    return lat, lon


def is_travelling(person):
    """A journey remains, including outings made during a campus stay."""
    return person.route_index < len(person.route) - 1


def population_counts(model):
    active = [p for p in model.person_agents if p.campus_state not in ("pending", "left")]
    travelling = sum(is_travelling(p) for p in active)
    return {"active": len(active), "travelling": travelling,
            "at_destinations": len(active) - travelling}


def deck_population(snapshot):
    """Keep travellers individual; group stationary people at exact positions.

    No rounding, jitter, or changes to the model's geographic positions.
    """
    travelling, groups = [], {}
    for person in snapshot:
        if person["travelling"]:
            travelling.append(person)
            continue
        key = tuple(person["position"])
        group = groups.setdefault(key, {"position": person["position"], "count": 0,
                                        "types": {}})
        group["count"] += 1
        kind = person["agent_type"]
        group["types"][kind] = group["types"].get(kind, 0) + 1
    for group in groups.values():
        group["detail"] = f'{group["count"]} at destination\n' + "\n".join(
            f'{kind.replace("_", " ")}: {count}'
            for kind, count in sorted(group["types"].items()))
    return travelling, list(groups.values())


def agent_snapshot(model):
    """Return active people with stable IDs and longitude/latitude positions.

    All conversions are batched. This data can also feed a future deck.gl layer;
    it does not mutate agents or change simulation timing.
    """
    people = [p for p in model.person_agents if p.campus_state not in ("pending", "left")]
    if not people:
        return []
    longitude, latitude = geographic_transformer(str(model.crs)).transform(
        [p.geometry.x for p in people], [p.geometry.y for p in people]
    )
    return [
        {"id": p.unique_id, "position": [lon, lat], "agent_type": p.agent_type,
         "travelling": is_travelling(p)}
        for p, lon, lat in zip(people, longitude, latitude)
    ]


def agent_geojson(snapshot):
    """Adapt a snapshot to Canvas-rendered Leaflet circle features."""
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": person["id"],
                "geometry": {"type": "Point", "coordinates": person["position"]},
                "properties": {
                    "agent_type": person["agent_type"],
                    "style": {"fillColor": PERSON_COLORS.get(person["agent_type"], "#2563eb")},
                },
            }
            for person in snapshot
        ],
    }


def deck_motion_frame(model):
    """Consume visual traces once per displayed minute; UI rerenders reuse them."""
    model.record_map_motion = True
    cached = getattr(model, "_deck_motion_frame", None)
    if cached is not None and cached["minute"] == model.minute_of_day:
        return cached
    people = agent_snapshot(model)
    by_id = {p["id"]: p for p in people}
    transformer = geographic_transformer(str(model.crs))
    for agent in model.person_agents:
        trace = getattr(agent, "map_motion", None)
        if not trace:
            continue
        if agent.unique_id not in by_id and agent.campus_state == "left":
            lat, lon = xy_to_latlon(model, agent.geometry)
            person = {"id": agent.unique_id, "position": [lon, lat],
                      "agent_type": agent.agent_type, "travelling": False, "exited": True}
            people.append(person)
            by_id[agent.unique_id] = person
        person = by_id.get(agent.unique_id)
        if person is not None:
            longitude, latitude = transformer.transform(
                [point[0] for point in trace], [point[1] for point in trace])
            person["motion"] = [list(point) for point in zip(longitude, latitude)]
        trace.clear()
    frame = {"minute": model.minute_of_day, "people": people}
    model._deck_motion_frame = frame
    return frame
