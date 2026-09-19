# OpenWaste ABM

## Project context

This is a Mesa / Mesa-Geo waste-sorting ABM at Concordia University. The current walking paths are a small proof of concept, not a complete or calibrated campus network.

The deployment stack is Python 3.13, Mesa 3.5.1, Mesa-Geo 0.9.3, and Solara 1.61.0. See `requirements.txt` for the rest of the dependencies.

## Architecture

- `model.py` contains `GeoSIR`, agents, waste stations, behavior, and movement.
- `app.py` contains the Solara dashboard and ipyleaflet map.
- `export.geojson` contains campus buildings. `walking_paths.geojson` contains the pedestrian LineStrings.
- `self.network` is the social influence graph. `self.walking_graph` is the separate pedestrian routing graph. Never use one in place of the other.
- Agents move along walking edges, choose connected edges at junctions, and reverse at dead ends.
- One model step represents one minute. `path_step_distance` is currently a provisional visual test distance, not a calibrated speed.

## Visualization constraints

The map uses direct `ipyleaflet.*.element()` components. Preserve this approach unless a change is deliberately tested for stable rendering; the prior `make_geospace_component()` implementation caused map jumping. The simulation/status card has fixed height so changing counters do not shift the map vertically. Preserve that behavior.

## Development guidance

- Preserve working behavior when making changes. Make small changes and test each one before broader refactoring.
- After editing Python, check syntax and, when dependencies are available, launch the app and step the model.
- Keep GIS geometry in external GeoJSON files. Check CRS conversion and path connectivity when changing movement.
- Distinguish geographic position, pedestrian routing, and social influence in the model.
- Keep the Hugging Face README YAML front matter intact; it declares the Docker SDK and port.
