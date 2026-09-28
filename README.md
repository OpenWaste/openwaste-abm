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

A Mesa and Mesa-Geo agent-based model of waste-sorting behavior at Concordia University, with a Solara dashboard and an ipyleaflet map. The current pedestrian network is a small GIS proof of concept. One model step represents one minute; the current 10 m per step walking distance is a visualization test value, not a calibrated walking speed.

## Project files

- `model.py`: agents, behavioral model, social network, and walking network.
- `app.py`: Solara dashboard and direct ipyleaflet map.
- `walking_paths.geojson`: pedestrian paths used for movement.
- `export.geojson`: campus building geometry.
- `requirements.txt` and `Dockerfile`: Python and Docker deployment setup.
- `.github/workflows/sync-to-hf.yml`: GitHub to Hugging Face synchronization.

Keep both GeoJSON files beside the Python files. The model loads `walking_paths.geojson` relative to `model.py`.

## Run locally

Use Python 3.13. From this directory:

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
solara run app.py --host 127.0.0.1 --port 7860
```

Open `http://127.0.0.1:7860`. On Windows, activate with `.venv\\Scripts\\activate`.

To use the label-free CARTO Positron basemap, request a CARTO Basemaps API key and set
`CARTO_BASEMAP_API_KEY` before starting Solara. For example, on macOS or Linux:

```bash
export CARTO_BASEMAP_API_KEY="your-key"
solara run app.py --host 127.0.0.1 --port 7860
```

Without a key, the map uses the existing OpenStreetMap basemap. Keep the key out of
the repository; set it as a deployment secret when hosting the app.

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
