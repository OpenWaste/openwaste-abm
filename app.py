from pathlib import Path
import json
import os
from urllib.parse import quote

import ipyleaflet
import solara
from matplotlib.figure import Figure
from pyproj import Transformer

from model import GeoSIR, PersonAgent
from waste import CATEGORIES


# ----------------------------
# Reactive model parameters
# ----------------------------

pop_size = solara.reactive(80)
mobility_range = solara.reactive(500)
initial_engaged_sorter_fraction = solara.reactive(0.30)
initial_uninvolved_fraction = solara.reactive(0.40)
init_intention = solara.reactive(0.40)
exposure_dist = solara.reactive(800)
max_intention_threshold = solara.reactive(0.70)
max_dropout_time = solara.reactive(7)
waste_rate = solara.reactive(0.12)
disposal_radius = solara.reactive(60)

playing = solara.reactive(False)
step_delay = solara.reactive(0.6)
steps_per_update = solara.reactive(1)
refresh_counter = solara.reactive(0)
model_epoch = solara.reactive(0)


def make_model():
    return GeoSIR(
        pop_size=pop_size.value,
        mobility_range=mobility_range.value,
        initial_engaged_sorter_fraction=initial_engaged_sorter_fraction.value,
        initial_uninvolved_fraction=initial_uninvolved_fraction.value,
        init_intention=init_intention.value,
        exposure_dist=exposure_dist.value,
        max_intention_threshold=max_intention_threshold.value,
        max_dropout_time=max_dropout_time.value,
        waste_rate_kg_per_hour=waste_rate.value,
        disposal_radius_m=disposal_radius.value,
    )


model_state = solara.reactive(make_model())


# ----------------------------
# Mapping helpers
# ----------------------------

PERSON_COLORS = {
    "engaged_sorter": "green",
    "eager_sorter": "orange",
    "uninvolved": "red",
    "passive_knower": "blue",
}


def person_icon_url(color):
    """A compact person symbol that stays readable without covering paths."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" '
        'viewBox="0 0 20 20">'
        f'<circle cx="10" cy="10" r="9" fill="{color}" stroke="white" stroke-width="1.5"/>'
        '<circle cx="10" cy="7" r="2.2" fill="white"/>'
        '<path d="M5.8 15c.3-2.5 1.8-3.8 4.2-3.8s3.9 1.3 4.2 3.8" '
        'fill="white"/>'
        '</svg>'
    )
    return "data:image/svg+xml," + quote(svg, safe="")


PERSON_ICON_URLS = {
    agent_type: person_icon_url(color)
    for agent_type, color in PERSON_COLORS.items()
}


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


def xy_to_latlon(model, geometry):
    transformer = Transformer.from_crs(model.crs, "EPSG:4326", always_xy=True)
    lon, lat = transformer.transform(geometry.x, geometry.y)
    return (lat, lon)


_geojson_path = Path(__file__).with_name("export.geojson")
with _geojson_path.open("r", encoding="utf-8") as f:
    BUILDING_GEOJSON = json.load(f)

_walking_geojson_path = Path(__file__).with_name("walking_paths.geojson")
with _walking_geojson_path.open("r", encoding="utf-8") as f:
    WALKING_PATHS_GEOJSON = json.load(f)

_carto_key = os.environ.get("CARTO_BASEMAP_API_KEY", "").strip()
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
    playing.value = False
    model_state.value = make_model()
    model_epoch.value += 1
    refresh()


def step_model():
    model = model_state.value
    if getattr(model, "running", True):
        model.step()
    refresh()


def run_steps(n):
    playing.value = False
    model = model_state.value
    for _ in range(n):
        if not getattr(model, "running", True):
            break
        model.step()
    refresh()


def toggle_play():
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
    # Rerun this component when agent positions/state change.
    refresh_counter.get()
    epoch = model_epoch.value

    layers = [
        ipyleaflet.TileLayer.element(
            url=BASEMAP_URL,
            attribution=BASEMAP_ATTRIBUTION,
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

    # Station icon colour shows sorting accuracy; the tooltip shows fullness.
    for station in model.station_map.values():
        records = [r for r in model.disposal_records if r.station_id == station.station_id]
        accuracy = sum(r.correctly_sorted for r in records) / len(records) if records else None
        color = "#6b7280" if accuracy is None else ("#15803d" if accuracy >= 0.75 else "#d97706" if accuracy >= 0.5 else "#dc2626")
        fill_l = sum(b.fill_level for b in station.bins)
        capacity_l = sum(b.capacity for b in station.bins)
        fill_fraction = fill_l / capacity_l
        layers.append(
            ipyleaflet.Marker.element(
                location=xy_to_latlon(model, station.geometry),
                icon=ipyleaflet.Icon.element(
                    icon_url=STATION_ICON_URLS[color],
                    icon_size=[22, 22],
                    icon_anchor=[11, 11],
                ),
                title=(
                    f"Waste station {station.station_id}: "
                    f"{fill_l:.1f}/{capacity_l:.0f} L "
                    f"({fill_fraction:.1%} full, {len(records)} disposals)"
                ),
                alt=f"Waste station {station.station_id}",
                draggable=False,
            ).key(f"station-{epoch}-{station.station_id}-{len(records)}")
        )

    # Moving people. Stable order means Reacton can update the same widget
    # instances rather than replacing the whole map.
    for person in model.person_agents:
        if person.campus_state in ("pending", "left"):
            continue
        color = PERSON_COLORS.get(person.agent_type, "blue")
        layers.append(
            ipyleaflet.Marker.element(
                location=xy_to_latlon(model, person.geometry),
                icon=ipyleaflet.Icon.element(
                    icon_url=PERSON_ICON_URLS.get(
                        person.agent_type, PERSON_ICON_URLS["passive_knower"]
                    ),
                    icon_size=[20, 20],
                    icon_anchor=[10, 10],
                ),
                title=person.agent_type.replace("_", " ").title(),
                alt="Person agent",
                draggable=False,
            )
        )

    with solara.Column(
        style={
            "width": "100%",
            "height": "650px",
            "min-width": "0",
            "overflow": "hidden",
            "isolation": "isolate",
        }
    ):
        ipyleaflet.Map.element(
            center=(45.4965, -73.5782),
            zoom=17.75,
            zoom_snap=0.25,
            scroll_wheel_zoom=False,
            layers=layers,
            layout={"height": "640px", "width": "100%"},
        )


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


@solara.component
def WasteDetails(model):
    refresh_counter.get()
    carried = sum(len(p.carried_waste) for p in model.person_agents)
    solara.Markdown(f"**Generated:** {len(model.generated_items)} items  ·  **Awaiting disposal:** {carried} items")
    solara.Markdown("**Stations** · marker colour: grey = no disposals, green = ≥75% correct, amber = 50–74%, red = <50%. Marker size shows fill.")
    rows = ["| Station | Correct / disposed | Fill |", "|---:|---:|---:|"]
    for station in model.station_map.values():
        records = [r for r in model.disposal_records if r.station_id == station.station_id]
        correct = sum(r.correctly_sorted for r in records)
        filled = sum(b.fill_level for b in station.bins)
        capacity = sum(b.capacity for b in station.bins)
        rows.append(f"| {station.station_id} | {correct}/{len(records)} | {filled:.1f}/{capacity:.0f} L |")
    solara.Markdown("\n".join(rows))

    if model.disposal_records:
        recent = ["| Minute | Item type | Bin used | Station | Result |", "|---:|---|---|---:|---|"]
        for record in reversed(model.disposal_records[-10:]):
            recent.append(
                f"| {record.minute} | {record.item.category} | {record.bin_category} "
                f"(#{record.bin_id}) | {record.station_id} | "
                f"{'Correct' if record.correctly_sorted else 'Incorrect'} |"
            )
        solara.Markdown("**Recent disposals**\n\n" + "\n".join(recent))


# ----------------------------
# Dashboard
# ----------------------------

@solara.component
def Page():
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
        solara.Markdown("# ABM Waste Behavior")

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
                        min=10, max=100, step=1
                    )
                    solara.SliderInt(
                        "Mobility range", value=mobility_range,
                        min=100, max=1000, step=50
                    )
                    solara.Text("Initial engaged sorter fraction")
                    solara.SliderFloat(
                        "",
                        value=initial_engaged_sorter_fraction,
                        min=0.0, max=1.0, step=0.05
                    )
                    solara.Text("Initial uninvolved fraction")
                    solara.SliderFloat(
                        "",
                        value=initial_uninvolved_fraction,
                        min=0.0, max=1.0, step=0.05
                    )
                    solara.SliderFloat(
                        "Initial intention", value=init_intention,
                        min=0.0, max=1.0, step=0.05
                    )
                    solara.SliderInt(
                        "Exposure distance", value=exposure_dist,
                        min=100, max=1500, step=50
                    )
                    solara.Text("Maximum intention threshold")
                    solara.SliderFloat(
                        "",
                        value=max_intention_threshold,
                        min=0.0, max=1.0, step=0.05
                    )
                    solara.SliderInt(
                        "Maximum dropout time", value=max_dropout_time,
                        min=1, max=20, step=1
                    )
                    solara.InputFloat(
                        "Waste generated (kg/person/hour)",
                        value=waste_rate,
                        on_value=lambda value: waste_rate.set(max(0.0, value or 0.0)),
                        dense=True,
                        style={"width": "100%"},
                    )
                    solara.SliderInt(
                        "Station reach (m)", value=disposal_radius,
                        min=10, max=100, step=5
                    )
                    solara.Markdown(
                        "Parameter changes apply when you press **Reset model**."
                    )
                    solara.Button(
                        "Reset model",
                        on_click=reset_model,
                        color="primary",
                        block=True,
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
                        "height": "260px",
                        "min-height": "260px",
                        "max-height": "260px",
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
                        solara.Button(
                            "Pause" if playing.value else "Play",
                            on_click=toggle_play,
                            color="primary" if not playing.value else "warning",
                            style={
                                "width": "82px",
                                "min-width": "82px",
                                "max-width": "82px",
                            },
                        )
                        solara.Button("Step", on_click=step_model)
                        solara.Button("Run 10", on_click=lambda: run_steps(10))
                        solara.Button("Run 50", on_click=lambda: run_steps(50))
                        solara.Button("Reset", on_click=reset_model)

                    solara.SliderInt(
                        "Steps per display update", value=steps_per_update,
                        min=1, max=10, step=1,
                    )
                    solara.SliderFloat(
                        "Seconds between updates", value=step_delay,
                        min=0.1, max=2.0, step=0.1,
                    )
                    StatusPanel(model)

                with solara.Card("Campus map"):
                    AgentMap(model)

            # RIGHT: waste outcomes
            with solara.Column(
                style={
                    "flex": "0 1 390px",
                    "min-width": "340px",
                    "max-width": "430px",
                    "gap": "10px",
                }
            ):
                with solara.Card("Correct sorting"):
                    SortingChart(model)

                with solara.Card("Where items went"):
                    DestinationChart(model)

                with solara.Card("Station and item details"):
                    WasteDetails(model)
