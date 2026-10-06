"""Optional deck.gl renderer. The default app does not import this module."""
from pathlib import Path
import anywidget
import traitlets
import solara
from map_data import deck_motion_frame, PERSON_COLORS, xy_to_latlon


class DeckMapWidget(anywidget.AnyWidget):
    _esm = Path(__file__).with_name('deck_map.js')
    height = traitlets.Unicode('427px').tag(sync=True)
    selected_station = traitlets.Dict().tag(sync=True)
    frame = traitlets.Dict().tag(sync=True)
    animation_ms = traitlets.Int(600).tag(sync=True)
    playing = traitlets.Bool(False).tag(sync=True)
    locations = traitlets.List().tag(sync=True)
    stations = traitlets.List().tag(sync=True)
    buildings = traitlets.Dict().tag(sync=True)
    paths = traitlets.Dict().tag(sync=True)
    bounds = traitlets.List().tag(sync=True)
    tile_url = traitlets.Unicode().tag(sync=True)
    attribution = traitlets.Unicode().tag(sync=True)


def rgb(color):
    return [int(color[i:i+2], 16) for i in (1, 3, 5)]


@solara.component
def DeckAgentMap(model, height='427px', on_station=None):
    # Import shared dashboard state lazily to avoid a circular import.
    import app
    app.refresh_counter.get()
    motion = deck_motion_frame(model)
    frame = dict(motion, epoch=app.model_epoch.value, people=[
        dict(p, color=rgb(PERSON_COLORS.get(p['agent_type'], '#2563eb')))
        for p in motion['people']])
    counts = {}
    for record in model.disposal_records:
        count, correct = counts.get(record.station_id, (0, 0))
        counts[record.station_id] = (count+1, correct+int(record.correctly_sorted))
    locations = []
    for row in model.model_locations_gdf.itertuples():
        lat, lon = xy_to_latlon(model, row.geometry)
        node = model.location_nodes[row.location_id]
        access_lat, access_lon = xy_to_latlon(model, model.walking_graph.nodes[node]['geometry'])
        locations.append({'position': [lon, lat], 'access_position': [access_lon, access_lat],
                          'location_id': row.location_id,
                          'detail': f'{row.label or row.location_id}\n{row.type.replace("_", " ").title()} · Floor {row.floor}'})
    stations = []
    for station in model.station_map.values():
        lat, lon = xy_to_latlon(model, station.geometry)
        count, correct = counts.get(station.station_id, (0, 0))
        color = '#6b7280' if not count else '#15803d' if correct/count >= .75 else '#d97706' if correct/count >= .5 else '#dc2626'
        fill = sum(b.fill_level for b in station.bins)
        capacity = sum(b.capacity for b in station.bins)
        accuracy = f'{100*correct/count:.1f}%' if count else '— (no disposals yet)'
        streams = ', '.join(sorted({b.category + (' (disabled)' if b.category == 'compost' and not station.compost_enabled else '') for b in station.bins}))
        detail = (f'{station.label or station.station_id}\n'
                  f'Correct / disposed: {correct}/{count} · {accuracy}\n'
                  f'Waste streams: {streams}\n'
                  f'Smart feedback: {"Yes" if station.smart else "No"} · Screen: {"Yes" if station.screen else "No"}\n'
                  f'Fill: {fill:.1f}/{capacity:.0f} L')
        stations.append({'position' : [lon, lat], 'color': rgb(color),
                         'label': station.station_id,
                         'detail': detail})
    DeckMapWidget.element(
        height=height, on_selected_station=(lambda event: on_station(event["id"]) if event and on_station else None),
        frame=frame, animation_ms=round(app.step_delay.value * 1000),
        playing=app.playing.value, locations=locations, stations=stations, buildings=app.BUILDING_GEOJSON,
        paths=app.WALKING_PATHS_GEOJSON, bounds=app.WALKING_BOUNDS,
        tile_url=app.BASEMAP_URL, attribution=app.BASEMAP_ATTRIBUTION,
        layout={'width': '100%', 'height': height},
    ).key('deck-map')
