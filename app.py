from pathlib import Path
from html import escape
import json
import asyncio
import os
from urllib.parse import quote

import ipyleaflet
import ipyvuetify
import reacton.ipywidgets as widgets
import solara
from matplotlib.figure import Figure
from shapely.geometry import shape

from model import GeoSIR, PersonAgent
from map_data import agent_snapshot, agent_geojson, xy_to_latlon
from local_config import carto_api_key
from waste import CATEGORIES, RULE_MESSAGES


# ----------------------------
# Reactive model parameters
# ----------------------------

pop_size = solara.reactive(80)
waste_rate = solara.reactive(0.12)
disposal_radius = solara.reactive(8)
walking_speed = solara.reactive(1.3)
random_seed = solara.reactive(42)
smart_bins = solara.reactive(False)
screens = solara.reactive(False)
ambassador_mode = solara.reactive("off")
cleaner_count = solara.reactive(1)
cleaning_interval = solara.reactive(30)
compost_enabled = solara.reactive(True)

playing = solara.reactive(False)
step_delay = solara.reactive(0.6)
steps_per_update = solara.reactive(1)
refresh_counter = solara.reactive(0)
model_epoch = solara.reactive(0)


def make_model():
    return GeoSIR(
        pop_size=pop_size.value,
        seed=random_seed.value,
        walking_speed_m_s=walking_speed.value,
        smart_bins=smart_bins.value,
        screens=screens.value,
        ambassador_mode=ambassador_mode.value,
        cleaner_count=cleaner_count.value,
        cleaning_interval_minutes=cleaning_interval.value,
        compost_enabled=compost_enabled.value,
        waste_rate_kg_per_hour=waste_rate.value,
        disposal_radius_m=disposal_radius.value,
    )


model_state = solara.reactive(make_model())


# ----------------------------
# Mapping helpers
# ----------------------------

def station_icon_url(color):
    """A compact trash-can symbol with a colour-coded background."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="22" height="22" '
        'viewBox="0 0 22 22">'
        f'<rect x="1" y="1" width="20" height="20" rx="5" fill="{color}" '
        'stroke="white" stroke-width="1.5"/>'
        '<path d="M7 8h8l-.5 9h-7L7 8zm-1-2h10M9 5h4" '
        'fill="none" stroke="white" stroke-width="1.5" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
        '</svg>'
    )
    return "data:image/svg+xml," + quote(svg, safe="")


STATION_ICON_URLS = {
    color: station_icon_url(color)
    for color in ("#6b7280", "#15803d", "#d97706", "#dc2626")
}


def building_label_icon_url(code):
    """A compact SVG label without Leaflet's default DivIcon background."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="36" height="24" '
        'viewBox="0 0 36 24">'
        '<rect x="1" y="1" width="34" height="22" rx="4" '
        'fill="white" fill-opacity="0.9" stroke="#555" stroke-width="1"/>'
        '<text x="18" y="16" text-anchor="middle" fill="#222" '
        'font-family="sans-serif" font-size="13" font-weight="700">'
        f'{escape(code)}'
        '</text></svg>'
    )
    return "data:image/svg+xml," + quote(svg, safe="")


_geojson_path = Path(__file__).with_name("export.geojson")
with _geojson_path.open("r", encoding="utf-8") as f:
    BUILDING_GEOJSON = json.load(f)

BUILDING_LABELS = []
for feature in BUILDING_GEOJSON["features"]:
    properties = feature.get("properties", {})
    full_name = properties.get("name", "Building")
    building_code = full_name.split(" - ", 1)[0]
    label_point = shape(feature["geometry"]).representative_point()
    BUILDING_LABELS.append(
        {
            "code": building_code,
            "name": full_name,
            "location": (label_point.y, label_point.x),
            "icon_url": building_label_icon_url(building_code),
        }
    )

_walking_geojson_path = Path(__file__).with_name("walking_paths_sep28.geojson")
with _walking_geojson_path.open("r", encoding="utf-8") as f:
    WALKING_PATHS_GEOJSON = json.load(f)

# Frame the path network rather than the wider campus; keep this initial view
# constant during updates so playback never resets a user's pan/zoom.
_path_bounds = [shape(feature["geometry"]).bounds for feature in WALKING_PATHS_GEOJSON["features"]]
WALKING_CENTER = (
    (min(b[1] for b in _path_bounds) + max(b[3] for b in _path_bounds)) / 2,
    (min(b[0] for b in _path_bounds) + max(b[2] for b in _path_bounds)) / 2,
)

WALKING_BOUNDS = [
    [min(b[1] for b in _path_bounds) - 0.00004, min(b[0] for b in _path_bounds) - 0.00004],
    [max(b[3] for b in _path_bounds) + 0.00004, max(b[2] for b in _path_bounds) + 0.00004],
]

_carto_key = carto_api_key()
if _carto_key:
    BASEMAP_URL = (
        "https://basemaps.cartocdn.com/rastertiles/light_nolabels/"
        "{z}/{x}/{y}.png?key=" + quote(_carto_key, safe="")
    )
    BASEMAP_ATTRIBUTION = (
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> '
        '&copy; <a href="https://carto.com/attributions">CARTO</a>'
    )
else:
    BASEMAP_URL = ipyleaflet.basemaps.OpenStreetMap.Mapnik["url"]
    BASEMAP_ATTRIBUTION = ipyleaflet.basemaps.OpenStreetMap.Mapnik.get(
        "attribution", "OpenStreetMap contributors"
    )


# ----------------------------
# Simulation controls
# ----------------------------

def refresh():
    refresh_counter.value += 1


def reset_model():
    if playing.value:
        return
    playing.value = False
    model_state.value = make_model()
    model_epoch.value += 1
    refresh()


def step_model():
    if playing.value:
        return
    model = model_state.value
    if getattr(model, "running", True):
        model.step()
    refresh()


def run_steps(n):
    if playing.value:
        return
    playing.value = False
    model = model_state.value
    for _ in range(n):
        if not getattr(model, "running", True):
            break
        model.step()
    refresh()


def toggle_play():
    if playing.value or getattr(model_state.value, "running", True):
        playing.value = not playing.value


@solara.component
def PlayLoop():
    is_playing = playing.value
    delay = step_delay.value
    batch_size = steps_per_update.value

    def run(cancel_event):
        if not is_playing:
            return

        while playing.value and not cancel_event.is_set():
            # Advance every simulated minute, but draw the map once per batch.
            for _ in range(batch_size):
                if not playing.value or cancel_event.is_set():
                    break
                model = model_state.value
                if not getattr(model, "running", True):
                    playing.value = False
                    break
                model.step()
                if not getattr(model, "running", True):
                    playing.value = False
                    break
            refresh()
            if playing.value and not cancel_event.is_set():
                cancel_event.wait(max(0.05, float(delay)))

    solara.use_thread(
        run,
        intrusive_cancel=False,
        dependencies=[is_playing, delay, batch_size],
    )


# ----------------------------
# Direct Solara/ipyleaflet map
# ----------------------------

@solara.component
def AgentMap(model):
    center, set_center = solara.use_state(WALKING_CENTER)
    zoom, set_zoom = solara.use_state(19.5)
    # Rerun this component when agent positions/state change.
    refresh_counter.get()
    epoch = model_epoch.value

    layers = [
        ipyleaflet.TileLayer.element(
            url=BASEMAP_URL,
            attribution=BASEMAP_ATTRIBUTION,
            max_native_zoom=19,
            max_zoom=22,
        ),
        ipyleaflet.GeoJSON.element(
            data=BUILDING_GEOJSON,
            style={
                "color": "#666666",
                "weight": 2,
                "fillColor": "#999999",
                "fillOpacity": 0.08,
            },
        ),
        ipyleaflet.GeoJSON.element(
            data=WALKING_PATHS_GEOJSON,
            style={
                "color": "#3f51b5",
                "weight": 4,
                "opacity": 0.8,
            },
        ),
    ]

    # Permanent building-code labels. Add these before the operational markers
    # so waste stations and people remain visually prominent.
    for building in BUILDING_LABELS:
        layers.append(
            ipyleaflet.Marker.element(
                location=building["location"],
                icon=ipyleaflet.Icon.element(
                    icon_url=building["icon_url"],
                    icon_size=[36, 24],
                    icon_anchor=[18, 12],
                ),
                title=building["name"],
                alt=building["name"],
                draggable=False,
            )
        )

    # Station icon colour shows sorting accuracy; the tooltip shows fullness.
    for station in model.station_map.values():
        records = [r for r in model.disposal_records if r.station_id == station.station_id]
        accuracy = sum(r.correctly_sorted for r in records) / len(records) if records else None
        color = "#6b7280" if accuracy is None else ("#15803d" if accuracy >= 0.75 else "#d97706" if accuracy >= 0.5 else "#dc2626")
        fill_l = sum(b.fill_level for b in station.bins)
        capacity_l = sum(b.capacity for b in station.bins)
        fill_fraction = fill_l / capacity_l
        station_name = station.label or f"Waste station {station.station_id}"
        layers.append(
            ipyleaflet.Marker.element(
                location=xy_to_latlon(model, station.geometry),
                icon=ipyleaflet.Icon.element(
                    icon_url=STATION_ICON_URLS[color],
                    icon_size=[22, 22],
                    icon_anchor=[11, 11],
                ),
                title=(
                    f"{station.station_id} — {station_name}: "
                    f"{fill_l:.1f}/{capacity_l:.0f} L "
                    f"({fill_fraction:.1%} full, {len(records)} disposals)"
                ),
                alt=f"Waste station {station.station_id}: {station_name}",
                draggable=False,
            ).key(f"station-{epoch}-{station.station_id}")
        )

    # One Python widget carries all people. point_style selects Leaflet circle
    # markers, which use the map's shared Canvas renderer rather than DOM icons.
    layers.append(
        ipyleaflet.GeoJSON.element(
            data=agent_geojson(agent_snapshot(model)),
            point_style={
                "radius": 3,
                "color": "white",
                "weight": 0.6,
                "fillOpacity": 0.85,
                "interactive": False,
            },
            name="People",
        ).key(f"people-{epoch}")
    )

    with solara.Column(
        style={
            "width": "100%",
            "height": "437px",
            "min-width": "0",
            "overflow": "hidden",
            "isolation": "isolate",
        }
    ):
        map_element = ipyleaflet.Map.element(
            center=center,
            on_center=set_center,
            zoom=zoom,
            on_zoom=set_zoom,
            max_zoom=22,
            zoom_snap=0.25,
            scroll_wheel_zoom=False,
            prefer_canvas=True,
            layers=layers,
            layout={"height": "350px", "width": "100%"},
        )

    def frame_paths():
        # Only on mount: preserve the user's view on every simulation refresh.
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return  # Static/headless component rendering has no browser bounds.
        widget = solara.get_widget(map_element)
        task = asyncio.ensure_future(widget._fit_bounds(WALKING_BOUNDS))
        return task.cancel

    solara.use_effect(frame_paths, [])


# ----------------------------
# Status and charts
# ----------------------------

@solara.component
def StatusPanel(model):
    refresh_counter.get()

    minute = model.minute_of_day
    clock = f"{(minute // 60) % 24:02d}:{minute % 60:02d}"
    day = minute // (24 * 60) + 1
    on_campus = sum(p.campus_state in ("arriving", "staying", "leaving") for p in model.person_agents)
    disposed = len(model.disposal_records)
    correctly_sorted = sum(record.correctly_sorted for record in model.disposal_records)
    generated = len(model.generated_items)
    fill_l = sum(bin_agent.fill_level for bin_agent in model.all_bins)
    running = getattr(model, "running", True)
    correct_summary = (
        f"{correctly_sorted / disposed:.0%} ({correctly_sorted}/{disposed})"
        if disposed else "— (0/0)"
    )

    # Fixed-height status area prevents the map below from shifting vertically
    # while this component re-renders on every simulation step.
    with solara.Row(
        style={
            "height": "28px",
            "min-height": "28px",
            "max-height": "28px",
            "align-items": "center",
            "overflow": "hidden",
            "white-space": "nowrap",
            "margin-top": "4px",
        }
    ):
        solara.Text(
            f"Day {day} {clock} | Campus {on_campus} | "
            f"Correct {correct_summary}"
        )
        solara.Text(
            f" | Generated {generated} | Bins {fill_l:.1f} L | "
            f"{'Playing' if playing.value else 'Paused'} | "
            f"Running {'Yes' if running else 'No'}"
        )


@solara.component
def SortingChart(model):
    refresh_counter.get()

    fig = Figure(figsize=(5.2, 3.2))
    ax = fig.subplots()

    df = model.datacollector.get_model_vars_dataframe()
    if not df.empty and df["waste_disposed_items"].iloc[-1] > 0:
        disposed = df["waste_disposed_items"]
        rate = 100 * df["waste_correctly_sorted_items"].div(disposed.where(disposed > 0))
        ax.plot(df.index, rate, color="#15803d", linewidth=2)
        ax.set_ylim(0, 100)
        ax.set_xlabel("Model minute")
        ax.set_ylabel("Correctly sorted (%)")
        ax.set_title("Share of disposed items in correct bins")
        ax.grid(True, alpha=0.25)
    else:
        ax.text(
            0.5, 0.5, "No items disposed yet. Run the model.",
            ha="center", va="center", transform=ax.transAxes
        )
        ax.set_axis_off()

    fig.tight_layout()
    solara.FigureMatplotlib(fig)


@solara.component
def DiversionMassChart(model):
    refresh_counter.get()
    fig = Figure(figsize=(5.2, 3.2))
    ax = fig.subplots()
    df = model.datacollector.get_model_vars_dataframe()
    if not df.empty and df["research_disposed_kg"].iloc[-1] > 0:
        disposed = df["research_disposed_kg"]
        rate = 100 * df["research_diverted_kg"].div(disposed.where(disposed > 0))
        ax.plot(df.index, rate, color="#0f766e", linewidth=2)
        ax.set_ylim(0, 100)
        ax.set_xlabel("Model minute")
        ax.set_ylabel("Diversion by mass (%)")
        ax.set_title("Correctly diverted mass / disposed mass")
        ax.grid(True, alpha=0.25)
    else:
        ax.text(0.5, 0.5, "No waste disposed yet. Run the model.",
                ha="center", va="center", transform=ax.transAxes)
        ax.set_axis_off()
    fig.tight_layout()
    solara.FigureMatplotlib(fig)
    solara.Text("Correct recycling and compost mass ÷ total disposed mass; excludes contamination and carried items.")


@solara.component
def DestinationChart(model):
    refresh_counter.get()

    fig = Figure(figsize=(5.2, 3.2))
    ax = fig.subplots()

    if model.disposal_records:
        matrix = [[sum(r.item.category == source and r.bin_category == destination
                       for r in model.disposal_records) for destination in CATEGORIES]
                  for source in CATEGORIES]
        ax.imshow(matrix, cmap="Blues", vmin=0)
        ax.set_xticks(range(4), ["Landfill", "Mixed", "Paper", "Compost"], rotation=30, ha="right")
        ax.set_yticks(range(4), ["Landfill", "Mixed", "Paper", "Compost"])
        ax.set_xlabel("Bin used")
        ax.set_ylabel("Item belongs in")
        ax.set_title("Disposal destinations (items)")
        for row in range(4):
            for column in range(4):
                ax.text(column, row, str(matrix[row][column]), ha="center", va="center", color="black")
    else:
        ax.text(
            0.5, 0.5, "No items disposed yet. Run the model.",
            ha="center", va="center", transform=ax.transAxes
        )
        ax.set_axis_off()

    fig.tight_layout()
    solara.FigureMatplotlib(fig)


def waste_details_snapshot(model):
    parts = [f"Snapshot at model minute {model.minute_of_day}. Updates only when refreshed."]
    carried = sum(len(p.carried_waste) for p in model.person_agents)
    parts.append(f"**Generated:** {len(model.generated_items)} items  ·  **Awaiting disposal:** {carried} items")
    parts.append("**Stations** · marker colour: grey = no disposals, green = ≥75% correct, amber = 50–74%, red = <50%.")
    rows = ["| Station | Correct / disposed | Fill |", "|---:|---:|---:|"]
    for station in model.station_map.values():
        records = [r for r in model.disposal_records if r.station_id == station.station_id]
        correct = sum(r.correctly_sorted for r in records)
        filled = sum(b.fill_level for b in station.bins)
        capacity = sum(b.capacity for b in station.bins)
        rows.append(f"| {station.station_id} | {correct}/{len(records)} | {filled:.1f}/{capacity:.0f} L |")
    parts.append("\n".join(rows))

    if model.disposal_records:
        recent = ["| Minute | Item type | Bin used | Station | Result |", "|---:|---|---|---:|---|"]
        for record in reversed(model.disposal_records[-10:]):
            recent.append(
                f"| {record.minute} | {record.item.category} | {record.bin_category} "
                f"(#{record.bin_id}) | {record.station_id} | "
                f"{'Correct' if record.correctly_sorted else 'Incorrect'} |"
            )
        parts.append("**Recent disposals**\n\n" + "\n".join(recent))

    return "\n\n".join(parts)


@solara.component
def WasteDetails(model):
    snapshot, set_snapshot = solara.use_state(None)
    with solara.Row():
        widgets.Button(
            description="Hide details" if snapshot is not None else "Show details",
            on_click=lambda: set_snapshot(None if snapshot is not None else waste_details_snapshot(model)),
        )
        if snapshot is not None:
            widgets.Button(description="Refresh snapshot", on_click=lambda: set_snapshot(waste_details_snapshot(model)))
    if snapshot is not None:
        with solara.Column(style={"height": "420px", "overflow-y": "auto", "overflow-anchor": "none"}):
            solara.Markdown(snapshot)


def set_station_option(station, attribute, value):
    setattr(station, attribute, value)
    refresh()


@solara.component
def ResearchOutcomes(model):
    refresh_counter.get()
    m = model.research_metrics()
    # Fixed rows avoid changing paragraph wraps and Markdown table reflow.
    values = [
        ("Knowledge", f"{m['knowledge_percent']:.1f}%"),
        ("Learning events", str(m['learning_events'])),
        ("Correct diversion", f"{m['diverted_kg']:.2f} kg"),
        ("Contamination", f"{m['contamination_kg']:.2f} kg"),
        ("Carried", f"{m['carried_kg']:.2f} kg"),
        ("Collected", f"{m['collected_kg']:.2f} kg"),
        ("Illustrative emissions", f"{m['co2e_kg']:.2f} kg CO₂e"),
        ("Avoided vs landfill", f"{m['avoided_co2e_kg']:.2f} kg CO₂e"),
    ]
    def row(label, value):
        return (
            '<tr style="height:28px">'
            f'<td style="width:56%;padding:2px 0">{escape(label)}</td>'
            '<td style="text-align:right;white-space:nowrap;padding:2px 0;'
            f'font-variant-numeric:tabular-nums">{escape(value)}</td></tr>'
        )
    table_style = "width:100%;table-layout:fixed;border-collapse:collapse;font-size:14px"
    solara.HTML(tag="div", unsafe_innerHTML=(
        f'<table style="{table_style}"><tbody>'
        + ''.join(row(label, value) for label, value in values)
        + '</tbody></table><div style="height:22px;font-size:12px">'
        + 'Emissions comparison covers disposed waste only.</div>'
    )).key("outcome-values")
    solara.HTML(tag="div", unsafe_innerHTML=(
        f'<table style="{table_style}"><thead><tr style="height:32px">'
        '<th style="width:56%;text-align:left">Rule</th>'
        '<th style="text-align:right">Agents who know it</th></tr></thead><tbody>'
        + ''.join(row(rule.replace('_', ' '), str(sum(rule in p.known_rules for p in model.person_agents)))
                  for rule in RULE_MESSAGES)
        + '</tbody></table>'
    )).key("knowledge-table")


# ----------------------------
# Dashboard
# ----------------------------

@solara.component
def CompactCheckbox(*, label, value, on_value=None):
    checked = solara.use_reactive(value, on_value)
    # Vuetify 3 reserves validation-message space even for boolean controls.
    # Use its native compact density; retain compatibility with Vuetify 2.
    sizing = {"density": "compact"} if "density" in ipyvuetify.Checkbox.class_traits() else {"dense": True}
    return solara.v.Checkbox(
        label=label, v_model=checked.value, on_v_model=checked.set,
        hide_details=True, style_="margin: 0; flex: 0 0 auto;", **sizing,
    )


@solara.component
def Page(map_component=AgentMap, renderer_name="Leaflet"):
    PlayLoop()
    model = model_state.value

    with solara.Column(
        style={
            "padding": "10px",
            "gap": "10px",
            "width": "100%",
            "max-width": "1500px",
            "margin": "0 auto",
            "box-sizing": "border-box",
            "overflow-x": "hidden",
        }
    ):
        solara.Markdown("# OpenWaste · Research v2")
        solara.Markdown("Provisional parameters: survey distributions, item profiles and carbon factors await calibration.")

        with solara.Row(
            style={
                "display": "flex",
                "flex-wrap": "wrap",
                "gap": "10px",
                "align-items": "flex-start",
                "width": "100%",
                "min-width": "0",
            }
        ):
            # LEFT: parameters
            with solara.Column(
                style={
                    "flex": "0 1 360px",
                    "min-width": "320px",
                    "max-width": "380px",
                }
            ):
                with solara.Card("Model parameters"):
                    solara.SliderInt(
                        "Population size", value=pop_size,
                        min=10, max=5000, step=10
                    )
                    solara.InputInt("Random seed", value=random_seed)
                    solara.SliderFloat("Walking speed (m/s)", value=walking_speed, min=0.5, max=2.0, step=0.1)
                    CompactCheckbox(label="Smart bin feedback", value=smart_bins)
                    CompactCheckbox(label="Education screens", value=screens)
                    solara.Select(label="Ambassadors", value=ambassador_mode, values=["off", "targeted", "random"])
                    CompactCheckbox(label="Compost available", value=compost_enabled)
                    solara.SliderInt("Cleaning agents", value=cleaner_count, min=0, max=5)
                    solara.SliderInt("Minimum minutes between emptying bins", value=cleaning_interval, min=0, max=120)
                    solara.InputFloat(
                        "Waste generated (kg/person/hour)",
                        value=waste_rate,
                        on_value=lambda value: waste_rate.set(max(0.0, value or 0.0)),
                        dense=True,
                        style={"width": "100%"},
                    )
                    solara.SliderInt(
                        "Station reach (m)", value=disposal_radius,
                        min=1, max=30, step=1
                    )
                    solara.Markdown(
                        "Parameter changes apply when you press **Reset model**. "
                        "Interventions set defaults for all stations; adjust individual stations below."
                    )
                    widgets.Button(
                        description="Reset model", on_click=reset_model,
                        disabled=playing.value, button_style="primary",
                        layout={"width": "100%"},
                    )

            # CENTER: simulation + map
            with solara.Column(
                style={
                    "flex": "1 1 560px",
                    "min-width": "480px",
                    "max-width": "720px",
                    "gap": "10px",
                }
            ):
                with solara.Card(
                    "Simulation",
                    style={
                        "height": "190px",
                        "min-height": "190px",
                        "max-height": "190px",
                        "box-sizing": "border-box",
                        "overflow": "hidden",
                    },
                ):
                    with solara.Row(
                        style={
                            "height": "40px",
                            "min-height": "40px",
                            "max-height": "40px",
                            "gap": "6px",
                            "flex-wrap": "nowrap",
                            "align-items": "center",
                            "overflow": "hidden",
                        }
                    ):
                        widgets.Button(
                            description="Pause" if playing.value else "Play",
                            on_click=toggle_play,
                            button_style="warning" if playing.value else "primary",
                            layout={"width": "82px"},
                        )
                        for label, action in (
                            ("Step", step_model),
                            ("Run 10", lambda: run_steps(10)),
                            ("Run 50", lambda: run_steps(50)),
                            ("Reset", reset_model),
                        ):
                            widgets.Button(
                                description=label,
                                on_click=action,
                                disabled=playing.value,
                                layout={"width": "74px"},
                            ).key(label)

                    solara.SliderInt(
                        "Steps per display update", value=steps_per_update,
                        min=1, max=10, step=1,
                    )
                    solara.SliderFloat(
                        "Seconds between updates", value=step_delay,
                        min=0.1, max=2.0, step=0.1,
                    )
                    StatusPanel(model)

                with solara.Card(f"Campus map · {renderer_name}"):
                    map_component(model)
                    solara.Text(
                        "People: green = engaged sorter · amber = eager sorter · "
                        "red = uninvolved · blue = passive knower"
                    )

            # RIGHT: waste outcomes
            with solara.Column(
                style={
                    "flex": "0 1 390px",
                    "min-width": "340px",
                    "max-width": "430px",
                    "gap": "10px",
                }
            ):
                with solara.Card("Research outcomes"):
                    ResearchOutcomes(model)
                with solara.Card("Station interventions"):
                    for station in model.station_map.values():
                        solara.Markdown(f"**{station.label or station.station_id}**")
                        for attribute, label in (("compost_enabled", "Compost"), ("smart", "Smart feedback"), ("screen", "Screen"), ("ambassador", "Ambassador")):
                            CompactCheckbox(label=label, value=getattr(station, attribute),
                                on_value=lambda value, st=station, attr=attribute: set_station_option(st, attr, value))
                with solara.Card("Correct sorting"):
                    SortingChart(model)

                with solara.Card("Where items went"):
                    DestinationChart(model)

                with solara.Card("Station and item details"):
                    WasteDetails(model).key(f"details-{model_epoch.value}")
