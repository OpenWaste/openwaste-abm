import math
import json
from collections import defaultdict, deque
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import mesa
import mesa_geo as mg
import networkx as nx
from social_network import build_social_network
from shapely.geometry import Point
from research import ResearchPerson, CleanerAgent, AmbassadorAgent, load_config, observe, metrics
from daily_schedule import DAY_MINUTES, sample_schedule
from waste import BIN_CATEGORIES, DEFAULT_DENSITY_KG_PER_L, DEFAULT_WASTE_PROFILE, DisposalRecord, WasteItem


WASTE_STREAM_TO_BIN_TYPE = {
    "landfill": "Trash",
    "mixed_recycling": "Recycle",
    "mixed recycling": "Recycle",
    "paper_recycling": "Paper Recycle",
    "paper": "Paper Recycle",
    "paper recycling": "Paper Recycle",
    "compost": "Compost",
}


def load_bin_data(filepath):
    """Load active bin records from the QGIS attribute-only GeoJSON table."""
    with Path(filepath).open("r", encoding="utf-8") as source:
        features = json.load(source).get("features", [])

    bins = []
    for feature in features:
        properties = feature.get("properties") or {}
        if not properties.get("active", True):
            continue
        stream = str(properties.get("waste_stream", "")).strip().lower()
        if stream not in WASTE_STREAM_TO_BIN_TYPE:
            raise ValueError(f"Unknown waste stream {stream!r} in {filepath}")
        bins.append(
            {
                **properties,
                "bin_type": WASTE_STREAM_TO_BIN_TYPE[stream],
                "capacity_l": float(properties["capacity_l"]),
            }
        )
    return bins


DEFAULT_BIN_DATA = load_bin_data(Path(__file__).with_name("station_bins_oct6.geojson"))

def compute_station_convenience_custom(bin_data):
    """Return a provisional convenience factor for each station."""
    station_bins = defaultdict(list)
    for b in bin_data:
        station_bins[b["station_id"]].append(b)
    
    convenience = {}
    for sid, bins in station_bins.items():
        bin_types = set(b["bin_type"] for b in bins)
        if len(bin_types) == 1 and "Trash" in bin_types:
            convenience[sid] = 1.0
        else:
            convenience[sid] = 0.75
    return convenience

class PersonAgent(ResearchPerson, mg.GeoAgent):
    """Person Agent with network-based intention logic and social influence awareness."""

    def __init__(
        self,
        model,
        geometry,
        crs,
        agent_type,
        mobility_range,
        intention_threshold,
        dropout_rate,
        social_threshold=2,  # number of engaged_sorter neighbors to influence change
        influence_radius=1000,  # spatial influence radius for awareness
    ):
        super().__init__(model, geometry, crs)
        self.agent_type = agent_type  # e.g. "eager_sorter", "engaged_sorter", or for recycling: "engaged_sorter"/"non-engaged_sorter"
        self.mobility_range = mobility_range
        self.intention_threshold = intention_threshold
        self.dropout_rate = dropout_rate
        self.social_threshold = social_threshold
        self.influence_radius = influence_radius
        self.steps_engaged_sorter = 0
        self.steps_uninvolved = 0
        self.awareness = 0.0  # Initialize awareness
        self.waste_rate_kg_per_hour = model.waste_rate_kg_per_hour
        self.waste_profile = model.waste_profile.copy()
        self.waste_mass_budget_kg = 0.0
        self.carried_waste = []


        self.init_research()

    def __repr__(self):
        return f"Person {self.unique_id}"

    def set_daily_schedule(self, schedule):
        self.daily_schedule = schedule
        self.campus_state = "pending"
        self.route = []
        self.route_index = 0
        self.path_progress = 0.0
        self.plan_outings()

    def record_map_position(self):
        # Optional presentation trace, bounded even when no client consumes it.
        if getattr(self.model, "record_map_motion", False):
            if not hasattr(self, "map_motion"):
                self.map_motion = deque(maxlen=4096)
            point = (self.geometry.x, self.geometry.y)
            if not self.map_motion or self.map_motion[-1] != point:
                self.map_motion.append(point)

    def set_route(self, origin, destination):
        self.route = nx.shortest_path(
            self.model.walking_graph, origin, destination, weight="length"
        )
        self.route_index = 0
        self.path_progress = 0.0
        self.geometry = self.model.walking_graph.nodes[origin]["geometry"]
        self.record_map_position()

    def advance_route(self, distance):
        """Follow the shortest walking route and stop exactly at its target."""
        remaining = min(max(0.0, float(distance)), getattr(self, "movement_remaining", float(distance)))
        while remaining > 0 and self.route_index < len(self.route) - 1:
            u, v = self.route[self.route_index:self.route_index + 2]
            length = self.model.walking_graph.edges[u, v]["length"]
            travel = min(remaining, length - self.path_progress, max(0.5, self.model.disposal_radius_m / 2))
            self.path_progress += travel
            remaining -= travel
            if hasattr(self, "movement_remaining"):
                self.movement_remaining -= travel
            self.geometry = self.model.point_along_walking_edge(u, v, self.path_progress)
            self.record_map_position()
            self.dispose_waste()
            if self.path_progress >= length:
                self.route_index += 1
                self.path_progress = 0.0
                self.geometry = self.model.walking_graph.nodes[v]["geometry"]
        return self.route_index == len(self.route) - 1

    def update_daily_location(self):
        schedule = self.daily_schedule
        minute = self.model.minute_of_day
        if self.campus_state == "pending" and minute >= schedule.arrival_minute:
            self.campus_state = "arriving"
            self.set_route(schedule.arrival_node, schedule.destination_node)
        if self.campus_state in ("arriving", "staying") and minute >= schedule.departure_minute:
            self.campus_state = "leaving"
            self.outing = None
            if self.route_index < len(self.route) - 1 and self.path_progress:
                # Preserve position/progress on this edge and append the exit path.
                u, v = self.route[self.route_index:self.route_index + 2]
                tail = nx.shortest_path(self.model.walking_graph, v, schedule.arrival_node, weight="length")
                self.route = [u] + tail
                self.route_index = 0
            else:
                self.set_route(self.route[self.route_index], schedule.arrival_node)
        if self.campus_state in ("arriving", "leaving"):
            arrived = self.advance_route(self.walking_speed_m_s * 60)
            if arrived:
                self.campus_state = "staying" if self.campus_state == "arriving" else "left"
        return self.campus_state in ("arriving", "staying", "leaving")

    def initialize_on_walking_edge(self, u, v, progress):
        """Place the agent on one walking-graph edge.

        u -> v defines the current travel direction. ``progress`` is the
        distance from u along the edge, in model CRS units (metres for the
        current projected CRS).
        """
        self.path_u = u
        self.path_v = v
        self.path_progress = float(progress)
        self.geometry = self.model.point_along_walking_edge(
            u, v, self.path_progress
        )

    def move_along_walking_network(self, distance):
        """Move along connected walking edges by ``distance``.

        At a junction, choose a random connected edge. Immediate U-turns are
        avoided when another option exists; at dead ends the agent reverses.
        Remaining distance carries across junctions, so one model step can
        traverse more than one short edge.
        """
        remaining = max(0.0, float(distance))

        while remaining > 0:
            edge = self.model.walking_graph.edges[self.path_u, self.path_v]
            edge_length = edge["length"]
            distance_to_node = edge_length - self.path_progress

            if remaining < distance_to_node:
                self.path_progress += remaining
                remaining = 0.0
            else:
                remaining -= distance_to_node
                previous_node = self.path_u
                current_node = self.path_v

                options = list(self.model.walking_graph.neighbors(current_node))
                forward_options = [node for node in options if node != previous_node]
                if forward_options:
                    next_node = self.random.choice(forward_options)
                elif options:
                    next_node = self.random.choice(options)
                else:
                    # Defensive fallback for an isolated node.
                    remaining = 0.0
                    self.path_progress = edge_length
                    break

                self.path_u = current_node
                self.path_v = next_node
                self.path_progress = 0.0

        self.geometry = self.model.point_along_walking_edge(
            self.path_u, self.path_v, self.path_progress
        )

    def move_point(self, dx, dy):
        # Retained for backwards compatibility with older experiments.
        return Point(self.geometry.x + dx, self.geometry.y + dy)

    def step(self):
        if self.campus_state not in ("pending", "left"):
            self.record_map_position()
        self.research_step()

class NeighbourhoodAgent(mg.GeoAgent):
    """Neighbourhood agent. Changes color according to number of engaged_sorter inside it (spatially or via network)."""

    def __init__(self, model, geometry, crs, agent_type="unsustainable area", sustainable_area_threshold=1):
        super().__init__(model, geometry, crs)
        self.agent_type = agent_type
        self.sustainable_area_threshold = sustainable_area_threshold  # When a neighborhood is considered a hot-spot

    def __repr__(self):
        return f"Neighbourhood {self.unique_id}"

    def color_sustainable_area(self):
        # Step 1: Get agents spatially intersecting this neighborhood
        spatial_neighbors = self.model.space.get_intersecting_agents(self)
        spatial_engaged_sorter = [agent for agent in spatial_neighbors if getattr(agent, "campus_state", None) in ("arriving", "staying", "leaving") and getattr(agent, "agent_type", None) == "engaged_sorter"]

        # Step 2: Get agents connected through network to those in the neighborhood
        network_engaged_sorter = set()
        if hasattr(self.model, "network"):
            for agent in spatial_neighbors:
                if agent in self.model.network:
                    neighbors = self.model.network.neighbors(agent)
                    for n in neighbors:
                        if getattr(n, "agent_type", None) == "engaged_sorter":
                            network_engaged_sorter.add(n)

        # Step 3: Total engaged_sorter agents (spatial + network)
        total_engaged_sorter = len(spatial_engaged_sorter) + len(network_engaged_sorter)

        # Step 4: Set sustainable area or unsustainable area
        if total_engaged_sorter > self.sustainable_area_threshold:
            self.agent_type = "sustainable area"
        else:
            self.agent_type = "unsustainable area"

    def step(self):
        """Advance agent one step."""
        self.color_sustainable_area()
        self.model.counts[self.agent_type] += 1

class WasteBinAgent(mg.GeoAgent):
    def __init__(self, model, geometry, crs, bin_type="Trash", capacity=100,
                 visible=True, instructions=True,
                 cleanliness=1.0, more_favorable=False, bin_id=None,
                 technology="conventional"):
        super().__init__(model, geometry, crs)
        self.bin_type = bin_type
        self.category = BIN_CATEGORIES[bin_type]
        self.bin_id = bin_id
        self.capacity = capacity  # litres
        self.fill_level = 0.0  # litres
        self.items = []
        self.visible = visible
        self.instructions = instructions
        self.cleanliness = cleanliness  # 0.0 (dirty) to 1.0 (clean)
        self.more_favorable = more_favorable
        self.technology = technology
#if the bin is full
    def is_full(self):
        return self.fill_level >= self.capacity
#disposing of waste
    def can_accept(self, item):
        enabled = self.category != "compost" or not hasattr(self, "station") or self.station.compost_enabled
        return enabled and self.fill_level + item.volume_l <= self.capacity + 1e-9

    def dispose(self, item):
        if not self.can_accept(item):
            return False
        self.fill_level += item.volume_l
        self.items.append(item)
        return True

#reset bin        
    def reset_bin(self):
        self.fill_level = 0.0
        self.items.clear()
        
    def step(self):
        pass  # placeholder for future behavior like auto-cleaning or signaling full status
    
    def status_report(self):
        return {
            "bin_type": self.bin_type,
            "category": self.category,
            "fill_level_l": self.fill_level,
            "capacity_l": self.capacity,
            "item_count": len(self.items),
            "cleanliness": round(self.cleanliness, 2),
            "visible": self.visible,
        }

class WasteStationAgent(mg.GeoAgent):
    def __init__(self, model, geometry, crs, station_id=None, bins=None,
                 visibility=1.0, label=None, building_id=None, floor=None):
        super().__init__(model, geometry, crs)
        self.station_id = station_id
        self.bins = bins if bins is not None else []  # Holds WasteBinAgent objects
        self.visibility = visibility  # how noticeable this station is (0–1)
        self.label = label
        self.building_id = building_id
        self.floor = floor
        self.compost_enabled = True
        self.smart = False
        self.screen = False
        self.screen_rules = list(model.research_config["screen_rules"])
        self.ambassador = False

    def add_bin(self, bin_agent):
        """Attach a WasteBinAgent to this station."""
        self.bins.append(bin_agent)

    def get_available_bins(self):
        """Return bins that are not full."""
        return [b for b in self.bins if not b.is_full() and (b.category != "compost" or self.compost_enabled)]

    def get_closest_bin(self, person_agent):
        """Return the closest available bin for a given PersonAgent."""
        available = self.get_available_bins()
        if not available:
            return None
        # Use geometry distance
        return min(available, key=lambda b: b.geometry.distance(person_agent.geometry))

    def step(self):
        # Future behavior: e.g., broadcast signals if all bins are full
        if all(bin.is_full() for bin in self.bins):
            print(f"Station {self.station_id} is full!")

def get_engaged_sorter_count(model):
    return model.counts["engaged_sorter"]

def get_eager_sorter_count(model):
    return model.counts["eager_sorter"]

def get_uninvolved_count(model):
    return model.counts["uninvolved"]

def get_passive_knower_count(model):
    return model.counts["passive_knower"]

def get_sustainable_area_count(model):
    return model.counts["sustainable area"]

def get_unsustainable_area_count(model):
    return model.counts["unsustainable area"]

class GeoSIR(mesa.Model):
    """Model class for a simplistic intention model with network + waste bins."""

    geojson_regions = str(Path(__file__).with_name("export.geojson"))

    def __init__(
        self,
        crs="EPSG:32617",
        bin_data=None,
        pop_size=30,
        mobility_range=500,
        initial_engaged_sorter_fraction=0.3,
        initial_uninvolved_fraction=0.4,
        init_intention=0.2,
        exposure_dist=500,
        max_intention_threshold=0.2,
        max_dropout_time=5,
        network_radius=5000,
        path_step_distance=None,
        walking_paths_file=None,
        waste_stations_file=None,
        station_bins_file=None,
        model_locations_file=None,
        waste_rate_kg_per_hour=0.12,
        waste_profile=None,
        waste_item_mass_kg=0.05,
        disposal_radius_m=8.0,
        seed=None,
        research_config_file=None,
        walking_speed_m_s=1.3,
        smart_bins=False,
        screens=False,
        ambassador_mode="off",
        cleaner_count=1,
        cleaning_interval_minutes=30,
        compost_enabled=True,

    ):
        super().__init__(seed=seed)
        if walking_speed_m_s <= 0 or cleaning_interval_minutes < 0 or cleaner_count < 0:
            raise ValueError("Speed must be positive; cleaning parameters nonnegative")
        if ambassador_mode not in ("off", "targeted", "random"):
            raise ValueError("Unknown ambassador mode")
        self.research_config = load_config(research_config_file)
        self.walking_speed_m_s = walking_speed_m_s if path_step_distance is None else path_step_distance / 60
        if self.walking_speed_m_s <= 0:
            raise ValueError("Walking distance must be positive")
        self.cleaning_interval_minutes = cleaning_interval_minutes
        self.learning_events = []
        self.observation_events = []
        self.collected_items = []
        self.cleaning_events = []
        self.full_bin_minutes = 0

        if waste_rate_kg_per_hour < 0 or waste_item_mass_kg <= 0 or disposal_radius_m < 0:
            raise ValueError("Waste rate and radius must be nonnegative; item mass must be positive")
        self.waste_profile = dict(DEFAULT_WASTE_PROFILE if waste_profile is None else waste_profile)
        if (set(self.waste_profile) != set(DEFAULT_WASTE_PROFILE)
                or any(weight < 0 for weight in self.waste_profile.values())
                or not math.isclose(sum(self.waste_profile.values()), 1.0, abs_tol=1e-9)):
            raise ValueError("Waste profile must give four nonnegative category shares summing to one")
        self.waste_rate_kg_per_hour = waste_rate_kg_per_hour
        self.waste_item_mass_kg = waste_item_mass_kg
        self.disposal_radius_m = disposal_radius_m
        self.generated_items = []
        self.disposal_records = []

        if bin_data is None:
            if station_bins_file is None:
                bin_data = DEFAULT_BIN_DATA
            else:
                bin_data = load_bin_data(station_bins_file)
        self.station_convenience = compute_station_convenience_custom(bin_data)

        # Core space
        self.crs = crs
        self.space = mg.GeoSpace(crs=crs, warn_crs_conversion=False)

        if waste_stations_file is None:
            waste_stations_file = Path(__file__).with_name("waste_stations_oct6.geojson")
        self.waste_stations_file = str(waste_stations_file)
        station_gdf = gpd.read_file(self.waste_stations_file)
        if station_gdf.empty:
            raise ValueError(f"No waste stations found in {self.waste_stations_file}")
        if station_gdf.crs is None:
            station_gdf = station_gdf.set_crs("EPSG:4326")
        station_gdf = station_gdf.to_crs(self.crs)
        if station_gdf["station_id"].duplicated().any():
            raise ValueError("Waste station IDs must be unique")
        self.waste_stations_gdf = station_gdf
        self.station_ids = station_gdf["station_id"].tolist()
        self.station_points = dict(zip(self.station_ids, station_gdf.geometry))
        
        # SIR params
        self.pop_size = pop_size
        self.mobility_range = mobility_range
        self.initial_engaged_sorter_fraction = initial_engaged_sorter_fraction
        self.initial_uninvolved_fraction = initial_uninvolved_fraction
        self.initial_intention = init_intention
        self.exposure_distance = exposure_dist
        self.intention_threshold = max_intention_threshold
        self.dropout_rate = max_dropout_time
        self.running = True
        
        # Social-network parameter
        self.network_radius = network_radius

        # One minute per step; speed is expressed in metres per second.
        self.path_step_distance = self.walking_speed_m_s * 60

        # Default to walking_paths_sep28.geojson in the same folder as model.py,
        # while allowing another file to be supplied explicitly if desired.
        if walking_paths_file is None:
            walking_paths_file = Path(__file__).with_name("walking_paths_sep28.geojson")
        self.walking_paths_file = str(walking_paths_file)

        if model_locations_file is None:
            model_locations_file = Path(__file__).with_name("model_locations_oct6.geojson")
        self.model_locations_file = str(model_locations_file)
        self.model_locations_gdf = gpd.read_file(self.model_locations_file)
        if self.model_locations_gdf.crs is None:
            self.model_locations_gdf = self.model_locations_gdf.set_crs("EPSG:4326")
        self.model_locations_gdf = self.model_locations_gdf.to_crs(self.crs)

        self.walking_graph = self.build_walking_graph(self.walking_paths_file)
        self.start_minute = 7 * 60 + 30
        self.minute_of_day = self.start_minute
        self.configure_model_locations()

        # DataCollector (assume your get_xxx_count functions exist)
        self.datacollector = mesa.DataCollector(
            {
                "engaged_sorter": get_engaged_sorter_count,
                "eager_sorter": get_eager_sorter_count,
                "uninvolved": get_uninvolved_count,
                "passive_knower": get_passive_knower_count,
                "unsustainable area": get_unsustainable_area_count,
                "sustainable area": get_sustainable_area_count,
                "waste_generated_kg": lambda m: sum(i.mass_kg for i in m.generated_items),
                "waste_disposed_kg": lambda m: sum(r.item.mass_kg for r in m.disposal_records),
                "waste_correctly_sorted_kg": lambda m: sum(
                    r.item.mass_kg for r in m.disposal_records if r.correctly_sorted
                ),
                "waste_in_bins_l": lambda m: sum(b.fill_level for b in m.all_bins),
                "waste_generated_items": lambda m: len(m.generated_items),
                "waste_disposed_items": lambda m: len(m.disposal_records),
                "waste_correctly_sorted_items": lambda m: sum(
                    r.correctly_sorted for r in m.disposal_records
                ),
            }
        )
        

        # Create Neighbourhood agents from geojson
        ac = mg.AgentCreator(NeighbourhoodAgent, model=self)
        neighbourhood_agents = ac.from_file(self.geojson_regions)
        self.space.add_agents(neighbourhood_agents)

        # Create Person agents
        self.person_agents = []

        for _ in range(pop_size):
            r = self.random.random()
            if r < 0.25:
                agent_type = "engaged_sorter"
            elif r < 0.5:
                agent_type = "eager_sorter"
            elif r < 0.75:
                agent_type = "uninvolved"
            else:
                agent_type = "passive_knower"

        
            mobility_range = self.random.randint(0, self.mobility_range)
            dropout = self.random.randint(1, self.dropout_rate)
            intention_threshold = self.random.uniform(0, self.intention_threshold)

            unique_person = mg.AgentCreator(
                PersonAgent,
                model=self,
                crs=self.space.crs,
                agent_kwargs={
                    "agent_type": agent_type,
                    "mobility_range": mobility_range,
                    "dropout_rate": dropout,
                    "intention_threshold": intention_threshold,
                },
            )

            role = self.random.choices(
                ("student", "staff", "faculty"), weights=(0.7, 0.2, 0.1)
            )[0]
            daily_schedule = sample_schedule(
                self.random, role, self.entrance_location_ids, self.destination_location_ids,
                location_nodes=self.location_nodes
            )
            start_point = self.walking_graph.nodes[daily_schedule.arrival_node]["geometry"]
            person = unique_person.create_agent(start_point)
            person.set_daily_schedule(daily_schedule)
            self.space.add_agents(person)
            self.person_agents.append(person)

        # Acquaintance degree stays bounded as population grows. Independently
        # sampled schedules are preserved; nearby arrivals are preferred ties.
        self.network = build_social_network(self.person_agents, self.random, self.research_config)

        # Create waste stations if bin_data is provided
        self.all_bins = []
        self.station_map = {}
        if bin_data:
            self.create_waste_agents(bin_data)
        self.station_nodes = {sid: min(self.walking_graph, key=lambda n: self.walking_graph.nodes[n]['geometry'].distance(station.geometry)) for sid, station in self.station_map.items()}
        for station in self.station_map.values():
            station.compost_enabled = compost_enabled
            station.smart = smart_bins
            station.screen = screens
            station.ambassador = ambassador_mode != "off"
        self.ambassador_start = self.research_config['ambassador_hours'][0]
        if ambassador_mode == "random":
            self.ambassador_start = self.random.randint(8*60, 18*60-int(self.research_config['ambassador_duration_minutes']))
        self.ambassador_end = self.ambassador_start + self.research_config['ambassador_duration_minutes']
        self.ambassadors = [AmbassadorAgent(self, station) for station in self.station_map.values()]
        self.cleaners = [CleanerAgent(self) for _ in range(cleaner_count)]
        for name in metrics(self):
            self.datacollector._new_model_reporter('research_' + name, lambda m, key=name: m._research_metrics[key])

    def configure_model_locations(self):
        """Map named places to existing walking nodes without changing GIS geometry."""
        locations = self.model_locations_gdf
        required = {"location_id", "type"}
        if locations.empty or not required.issubset(locations.columns):
            raise ValueError("Model locations require location_id and type columns and at least one row")
        if locations["location_id"].isna().any() or locations["location_id"].duplicated().any():
            raise ValueError("Model location IDs must be non-null and unique")
        self.location_nodes = {}
        self.location_access_distance_m = {}
        for row in locations.itertuples():
            if row.geometry is None or row.geometry.is_empty or row.geometry.geom_type != "Point":
                raise ValueError(f"Model location {row.location_id} must have a Point geometry")
            node = min(self.walking_graph, key=lambda n:
                       self.walking_graph.nodes[n]["geometry"].distance(row.geometry))
            self.location_nodes[row.location_id] = node
            self.location_access_distance_m[row.location_id] = row.geometry.distance(
                self.walking_graph.nodes[node]["geometry"])
        self.entrance_location_ids = locations.loc[locations["type"] == "entrance", "location_id"].tolist()
        self.destination_location_ids = locations.loc[locations["type"] != "entrance", "location_id"].tolist()
        if not self.entrance_location_ids or not self.destination_location_ids:
            raise ValueError("Model locations need at least one entrance and one non-entrance destination")
        self.entrance_nodes = list(dict.fromkeys(self.location_nodes[i] for i in self.entrance_location_ids))
        self.destination_nodes = list(dict.fromkeys(self.location_nodes[i] for i in self.destination_location_ids))

    def research_metrics(self):
        return metrics(self)


    @staticmethod
    def _walking_node_key(point, decimals=2):
        """Return a stable graph-node key for an endpoint.

        Rounding to centimetres absorbs tiny floating-point differences at
        QGIS-snapped junctions while remaining much tighter than the scale of
        pedestrian movement in the model.
        """
        return (round(point.x, decimals), round(point.y, decimals))

    def build_walking_graph(self, filepath):
        """Load walking LineStrings and convert their endpoints to a graph."""
        paths = gpd.read_file(filepath)
        if paths.empty:
            raise ValueError(f"No walking paths found in {filepath}")

        if paths.crs is None:
            paths = paths.set_crs("EPSG:4326")
        paths = paths.to_crs(self.crs)

        graph = nx.Graph()
        for feature_id, row in paths.iterrows():
            geom = row.geometry
            if geom is None or geom.is_empty:
                continue
            if geom.geom_type != "LineString":
                raise ValueError(
                    f"Walking feature {feature_id} is {geom.geom_type}; "
                    "this test expects LineStrings only."
                )

            start = Point(geom.coords[0])
            end = Point(geom.coords[-1])
            u = self._walking_node_key(start)
            v = self._walking_node_key(end)

            graph.add_node(u, geometry=start)
            graph.add_node(v, geometry=end)
            graph.add_edge(
                u,
                v,
                feature_id=int(feature_id),
                geometry=geom,
                length=float(geom.length),
                geometry_start=u,
                geometry_end=v,
            )

        if graph.number_of_edges() == 0:
            raise ValueError("Walking graph contains no usable edges")
        if not nx.is_connected(graph):
            components = nx.number_connected_components(graph)
            raise ValueError(
                f"Walking graph has {components} disconnected components. "
                "Check QGIS snapping and junctions."
            )

        self.walking_paths_gdf = paths
        print(
            f"Walking graph: {graph.number_of_nodes()} nodes, "
            f"{graph.number_of_edges()} edges"
        )
        return graph

    def point_along_walking_edge(self, u, v, distance_from_u):
        """Return a Shapely point ``distance_from_u`` along edge u -> v."""
        edge = self.walking_graph.edges[u, v]
        geom = edge["geometry"]
        length = edge["length"]
        distance_from_u = min(max(float(distance_from_u), 0.0), length)

        if u == edge["geometry_start"]:
            interpolation_distance = distance_from_u
        else:
            interpolation_distance = length - distance_from_u

        return geom.interpolate(interpolation_distance)

    def create_waste_agents(self, bin_data):
        capacity_map = {"Low": 50, "Medium": 100, "High": 200}

        # Create stations first
        self.station_map = {}
        station_rows = self.waste_stations_gdf.set_index("station_id")
        for sid in self.station_ids:
            row = station_rows.loc[sid]
            station = WasteStationAgent(
                self,
                row.geometry,
                self.crs,
                sid,
                label=row.get("label"),
                building_id=row.get("building_id"),
                floor=row.get("floor"),
            )
            self.space.add_agents([station])
            self.station_map[sid] = station

        # create bins and attach to stations
        if bin_data:
            for bin_record in bin_data:
                station_id = bin_record["station_id"]
                if station_id not in self.station_map:
                    raise ValueError(
                        f"Bin {bin_record['bin_id']} refers to unknown station {station_id}"
                    )
                pt = self.station_points[station_id]
                capacity = bin_record.get("capacity_l")
                if capacity is None:
                    capacity = capacity_map[bin_record["capacity"]]
                bin_agent = WasteBinAgent(
                    self, pt, self.crs,
                    bin_type=bin_record["bin_type"],
                    bin_id=bin_record["bin_id"],
                    capacity=float(capacity),
                    visible=bin_record.get("visible", True),
                    instructions=bin_record.get("instructions", True),
                    cleanliness=1.0 if bin_record.get("clean", True) else 0.5,
                    technology=bin_record.get("type", "conventional"),
                )
                bin_agent.station = self.station_map[station_id]
                self.station_map[station_id].add_bin(bin_agent)
                self.all_bins.append(bin_agent)
            self.space.add_agents(self.all_bins)
    
    def find_home(self, neighbourhood_agents):
        this_neighbourhood = self.random.randint(0, len(neighbourhood_agents) - 1)
        center_x, center_y = neighbourhood_agents[this_neighbourhood].geometry.centroid.coords.xy
        this_bounds = neighbourhood_agents[this_neighbourhood].geometry.bounds
        spread_x = int(this_bounds[2] - this_bounds[0])
        spread_y = int(this_bounds[3] - this_bounds[1])
        this_x = center_x[0] + self.random.randint(0, spread_x) - spread_x / 2
        this_y = center_y[0] + self.random.randint(0, spread_y) - spread_y / 2
        return this_x, this_y

    def reset_counts(self):
        self.counts = {
            "engaged_sorter": 0,
            "eager_sorter": 0,
            "uninvolved": 0,
            "passive_knower": 0,
            "unsustainable area": 0,
            "sustainable area": 0,
        }

    def step(self):
        if not self.running:
            return
        self.minute_of_day += 1
        self.reset_counts()


        # Update PersonAgents — note intention logic must use self.network neighbors now
        self.agents_by_type[PersonAgent].shuffle_do("step")

        observe(self)
        self.full_bin_minutes += sum(b.is_full() for b in self.all_bins)
        for cleaner in self.cleaners:
            cleaner.step()

        # Update NeighbourhoodAgents
        self.agents_by_type[NeighbourhoodAgent].do("step")

        self._research_metrics = metrics(self)
        self.datacollector.collect(self)

        # The first experiment runs for exactly one simulated day.
        if self.minute_of_day >= self.start_minute + DAY_MINUTES:
            self.running = False
            
    def plot_network(self):
        #pos = {agent: (agent.geometry.x, agent.geometry.y) for agent in self.person_agents}
        pos = {agent.unique_id: (agent.geometry.x, agent.geometry.y) for agent in self.person_agents}
        nx.draw(self.network, pos, node_size=50, node_color='blue', edge_color='gray')
        plt.show()
