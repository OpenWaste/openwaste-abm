from pathlib import Path
import json

import ipyleaflet
import solara
from matplotlib.figure import Figure
from pyproj import Transformer

from model import GeoSIR, PersonAgent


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

playing = solara.reactive(False)
step_delay = solara.reactive(0.6)
refresh_counter = solara.reactive(0)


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


# ----------------------------
# Simulation controls
# ----------------------------

def refresh():
    refresh_counter.value += 1


def reset_model():
    playing.value = False
    model_state.value = make_model()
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

    def run(cancel_event):
        if not is_playing:
            return

        while playing.value and not cancel_event.is_set():
            model = model_state.value

            if not getattr(model, "running", True):
                playing.value = False
                break

            model.step()
            refresh()
            cancel_event.wait(max(0.05, float(delay)))

    solara.use_thread(
        run,
        intrusive_cancel=False,
        dependencies=[is_playing, delay],
    )


# ----------------------------
# Direct Solara/ipyleaflet map
# ----------------------------

@solara.component
def AgentMap(model):
    # Rerun this component when agent positions/state change.
    refresh_counter.get()

    layers = [
        ipyleaflet.TileLayer.element(
            url=ipyleaflet.basemaps.OpenStreetMap.Mapnik["url"],
            attribution=ipyleaflet.basemaps.OpenStreetMap.Mapnik.get(
                "attribution", "OpenStreetMap contributors"
            ),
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

    # Static waste stations. Stable order and count.
    for station in model.station_map.values():
        layers.append(
            ipyleaflet.CircleMarker.element(
                location=xy_to_latlon(model, station.geometry),
                radius=7,
                color="black",
                fill_color="black",
                fill_opacity=1.0,
                weight=1,
            )
        )

    # Moving people. Stable order means Reacton can update the same widget
    # instances rather than replacing the whole map.
    for person in model.person_agents:
        color = PERSON_COLORS.get(person.agent_type, "blue")
        layers.append(
            ipyleaflet.CircleMarker.element(
                location=xy_to_latlon(model, person.geometry),
                radius=5,
                color=color,
                fill_color=color,
                fill_opacity=0.9,
                weight=1,
            )
        )

    with solara.Column(
        style={
            "width": "100%",
            "height": "530px",
            "min-width": "0",
            "overflow": "hidden",
            "isolation": "isolate",
        }
    ):
        ipyleaflet.Map.element(
            center=(45.4965, -73.5782),
            zoom=18,
            scroll_wheel_zoom=False,
            layers=layers,
            layout={"height": "520px", "width": "100%"},
        )


# ----------------------------
# Status and charts
# ----------------------------

@solara.component
def StatusPanel(model):
    refresh_counter.get()

    step_value = getattr(model, "steps", getattr(model, "time", 0))
    running = getattr(model, "running", True)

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
            f"Step: {step_value}   |   "
            f"Playback: {'Playing' if playing.value else 'Paused'}   |   "
            f"Running: {'Yes' if running else 'No'}"
        )


@solara.component
def BehaviorChart(model):
    refresh_counter.get()

    fig = Figure(figsize=(5.2, 3.2))
    ax = fig.subplots()

    df = model.datacollector.get_model_vars_dataframe()
    columns = [
        "passive_knower",
        "eager_sorter",
        "engaged_sorter",
        "uninvolved",
    ]

    if not df.empty and all(c in df.columns for c in columns):
        for column in columns:
            ax.plot(df.index, df[column], label=column.replace("_", " ").title())
        ax.legend(loc="best", fontsize=7)
        ax.set_xlabel("Model step")
        ax.set_ylabel("People")
        ax.set_title("Behavioral states")
        ax.grid(True, alpha=0.25)
    else:
        ax.text(
            0.5, 0.5, "Run at least one step.",
            ha="center", va="center", transform=ax.transAxes
        )
        ax.set_axis_off()

    fig.tight_layout()
    solara.FigureMatplotlib(fig)


@solara.component
def AreaChart(model):
    refresh_counter.get()

    fig = Figure(figsize=(5.2, 3.2))
    ax = fig.subplots()

    df = model.datacollector.get_model_vars_dataframe()
    columns = ["sustainable area", "unsustainable area"]

    if not df.empty and all(c in df.columns for c in columns):
        for column in columns:
            ax.plot(df.index, df[column], label=column.title())
        ax.legend(loc="best", fontsize=7)
        ax.set_xlabel("Model step")
        ax.set_ylabel("Areas")
        ax.set_title("Neighbourhood states")
        ax.grid(True, alpha=0.25)
    else:
        ax.text(
            0.5, 0.5, "Run at least one step.",
            ha="center", va="center", transform=ax.transAxes
        )
        ax.set_axis_off()

    fig.tight_layout()
    solara.FigureMatplotlib(fig)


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
                    "flex": "0 1 300px",
                    "min-width": "260px",
                    "max-width": "320px",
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
                    solara.SliderFloat(
                        "Initial engaged sorter fraction",
                        value=initial_engaged_sorter_fraction,
                        min=0.0, max=1.0, step=0.05
                    )
                    solara.SliderFloat(
                        "Initial uninvolved fraction",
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
                    solara.SliderFloat(
                        "Maximum intention threshold",
                        value=max_intention_threshold,
                        min=0.0, max=1.0, step=0.05
                    )
                    solara.SliderInt(
                        "Maximum dropout time", value=max_dropout_time,
                        min=1, max=20, step=1
                    )
                    solara.SliderFloat(
                        "Seconds per step", value=step_delay,
                        min=0.1, max=2.0, step=0.1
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
                        "height": "118px",
                        "min-height": "118px",
                        "max-height": "118px",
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

                    StatusPanel(model)

                with solara.Card("Campus map"):
                    AgentMap(model)

            # RIGHT: charts
            with solara.Column(
                style={
                    "flex": "0 1 390px",
                    "min-width": "340px",
                    "max-width": "430px",
                    "gap": "10px",
                }
            ):
                with solara.Card("Behavioral states"):
                    BehaviorChart(model)

                with solara.Card("Neighbourhood states"):
                    AreaChart(model)
