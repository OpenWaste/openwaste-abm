---
title: ABM Waste Behavior
emoji: ♻️
colorFrom: green
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# OpenWaste ABM

A Mesa and Mesa-Geo agent-based model of waste-sorting behavior at Concordia University, with a Solara dashboard and an ipyleaflet map. The current pedestrian network is a small GIS proof of concept. One model step represents one minute; research v2 uses a configurable walking speed (default 1.3 m/s, pending local calibration). See [Research v2](RESEARCH_V2.md) for mechanisms, assumptions, configuration, and tests.

## Project files

- `model.py`: agents, behavioral model, social network, and walking network.
- `app.py`: Solara dashboard and direct ipyleaflet map.
- `walking_paths_sep28.geojson`: active pedestrian paths used for movement.
- `waste_stations_oct6.geojson`: active waste-station locations.
- `station_bins_oct6.geojson`: active bin inventory, linked by station ID.
- `model_locations_oct6.geojson`: loaded campus location metadata.
- `export.geojson`: campus building geometry.
- `requirements.txt` and `Dockerfile`: Python and Docker deployment setup.
- `.github/workflows/sync-to-hf.yml`: GitHub to Hugging Face synchronization.

Keep these GeoJSON files beside the Python files. The model and both dashboards use the dated files above; older files remain available as previous versions. Arrivals use locations typed `entrance`. Provisional destinations are sampled uniformly from the other model locations (including vertical access), with no capacity or role weighting. Each location maps to its nearest walking node; the original coordinates are preserved. Schedules retain arrival and destination location IDs for a future schedule table.

## Run locally

Use Python 3.13. From this directory:

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
solara run app.py --host 127.0.0.1 --port 7860
```

Open `http://127.0.0.1:7860`. On Windows, activate with `.venv\\Scripts\\activate`.

To use the label-free CARTO Positron basemap, save your CARTO Basemaps API key
once in `local_settings.toml` alongside `app.py` (copy
`local_settings.example.toml` if the file does not exist):

```toml
CARTO_BASEMAP_API_KEY = "your-key"
```

Restart Solara after saving. The app automatically reads this file on future
starts, regardless of the terminal's working directory. The local settings file
is excluded from Git and Docker images.

For hosting, set `CARTO_BASEMAP_API_KEY` as a deployment secret. An environment
variable overrides the local file; an explicitly empty variable selects the
OpenStreetMap fallback. Without a key, the app also uses OpenStreetMap.

Alternatively, run the same Docker configuration as the Space:

```bash
docker build -t openwaste-abm .
docker run --rm -p 7860:7860 openwaste-abm
```

Open `http://localhost:7860`.

## Deploy through GitHub

1. Create a GitHub repository for this folder and push it to its `main` branch.
2. In the GitHub repository settings, create an Actions secret named `HF_TOKEN` containing a Hugging Face token with write access to the Space.
3. Each push to `main` runs `.github/workflows/sync-to-hf.yml`, which mirrors the repository to the Docker Space [`iwonatlife/MesaGeoWasteBehaviorABM`](https://huggingface.co/spaces/iwonatlife/MesaGeoWasteBehaviorABM). Hugging Face then rebuilds the Space.

The workflow mirrors deletions too, so review changes before pushing to `main`. The Space remains the deployment target; develop and review changes in GitHub/Codex.

## Current model notes

The social influence graph is `self.network`; the separate pedestrian routing graph is `self.walking_graph`. A run covers 24 simulated hours, starting at 07:30, with one minute per step. Each person receives a provisional student, staff, or faculty schedule from `daily_schedule.py`: an arrival time, departure time, entrance node, and destination node. They take the shortest connected walking route to that node, stay there, then return to their entrance and leave once. Walking nodes are temporary stand-ins for entrances, classrooms, offices, and labs; the schedule distributions and walking speed are not calibrated. People appear on the map only while on campus. The app uses direct `ipyleaflet.*.element()` map components and a fixed-height simulation card to keep the map from moving when the step display updates.

The detailed bin configuration for all 15 stations comes from the September 9, 2026 source app.

### Population performance benchmarks

Run the repeatable CPU benchmark from the repository directory:

```bash
python benchmark_population.py
```

Defaults: populations 100, 500, 1,000 and 5,000; seed 42; 60 warmup minutes;
30 measured minutes. Results are saved incrementally to
`benchmarks/population.json`. Override with `--populations`, `--seed`,
`--warmup`, `--steps`, and `--output`. For example, use `--warmup 240` to
measure a later part of the day. Each run reports initialization, median/p95
model step, geographic snapshot, GeoJSON conversion, JSON serialization,
active-agent range and payload size. Active population follows the existing
schedules; total population is not the number simultaneously on the map.

These measurements exclude browser drawing, widget synchronization, charts and
network latency. For a browser check, choose a population in the dashboard,
press Reset model, then test Step, Run 50, Play/Pause and map pan/zoom. The
population slider now permits up to 5,000 people. Pause before manual stepping
or resetting. Controls use standard widget buttons because the installed
Solara 1.61 / ipyvuetify 3 combination did not deliver Solara button clicks.

### Compare Leaflet and deck.gl

Both renderers live in this repository and share the same model, configuration,
controls, metrics and snapshot helpers. There is no second copy of the ABM.
The original `app.py` remains available as the Leaflet/Canvas version. Docker and the Hugging Face Space launch `app_deckgl.py`, the current map-first interface.

```bash
# Existing renderer
solara run app.py --port 7860

# Optional WebGL renderer (install once)
python -m pip install -r requirements-deckgl.txt
solara run app_deckgl.py --port 8780
```

Use separate servers for independent sessions. Match population, seed, options
and model minute when comparing. The deck.gl map uses the same CARTO settings
and OpenStreetMap fallback. It uses a persistent WebGL canvas and updates point
layers without resetting the camera. Hover over people or stations for details.
The Leaflet map is 427 pixels high. The deck.gl app uses a full-window map
with floating playback controls and key metrics. Parameters, Results and Details
open one scrollable panel at a time. Click a station to edit its interventions;
use Fit paths to restore the overview. The Details panel stays a manual snapshot. Agent motion is interpolated between
display updates; browser performance benchmarks remain future work.

`deck_map.py` adapts model snapshots; `deck_map.js` renders them with deck.gl
9.1.14, loaded from jsDelivr. This experimental version requires network access
to that CDN and browser WebGL support. Its optional Python dependency is
anywidget. A separate fork/project is unnecessary unless the apps later diverge
in model behavior or deployment ownership.

The deck.gl view animates each displayed batch along recorded walking positions.
Animation duration follows “Seconds between updates”; simulation steps and
outcomes are unchanged. Destination circles absorb arriving dots at the end of
the animation. Counters show the latest model state, so they can briefly lead
animated positions by one display interval. Pause settles the latest positions;
Reset clears motion history. The browser's reduced-motion preference disables
animation. Leaflet rendering remains unchanged.

Motion regression checks: `node test_deck_motion.mjs` and
`python -m unittest test_map_data`.
