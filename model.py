import math
from collections import defaultdict
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import mesa
import mesa_geo as mg
import networkx as nx
import numpy as np
from mesa.datacollection import DataCollector
from pyproj import Transformer
from shapely.geometry import Point
from daily_schedule import DAY_MINUTES, sample_schedule
from waste import BIN_CATEGORIES, DEFAULT_DENSITY_KG_PER_L, DEFAULT_WASTE_PROFILE, DisposalRecord, WasteItem


bin_data = [
    # Station 1
    {"station_id": 1, "bin_id": 1, "bin_type": "Trash", "capacity": "Medium", "visible": True, "instructions": True, "clean": True},
    
    # Station 2
    {"station_id": 2, "bin_id": 1, "bin_type": "Recycle", "capacity": "Medium", "visible": True, "instructions": True, "clean": True},
    {"station_id": 2, "bin_id": 2, "bin_type": "Compost", "capacity": "Low", "visible": True, "instructions": True, "clean": True},
    {"station_id": 2, "bin_id": 3, "bin_type": "Trash", "capacity": "Medium", "visible": True, "instructions": True, "clean": True},

    # Station 3
    {"station_id": 3, "bin_id": 1, "bin_type": "Paper Recycle", "capacity": "Medium", "visible": True, "instructions": True, "clean": False},

    # Station 4
    {"station_id": 4, "bin_id": 1, "bin_type": "Trash", "capacity": "Medium", "visible": True, "instructions": True, "clean": True},

    # Station 5
    {"station_id": 5, "bin_id": 1, "bin_type": "Compost", "capacity": "High", "visible": True, "instructions": True, "clean": True},
    {"station_id": 5, "bin_id": 2, "bin_type": "Recycle", "capacity": "High", "visible": True, "instructions": True, "clean": True},
    {"station_id": 5, "bin_id": 3, "bin_type": "Paper Recycle", "capacity": "High", "visible": True, "instructions": True, "clean": True},
    {"station_id": 5, "bin_id": 4, "bin_type": "Trash", "capacity": "High", "visible": True, "instructions": True, "clean": True},

    # Station 6
    {"station_id": 6, "bin_id": 1, "bin_type": "Trash", "capacity": "Medium", "visible": False, "instructions": True, "clean": True},
    {"station_id": 6, "bin_id": 2, "bin_type": "Recycle", "capacity": "Medium", "visible": False, "instructions": True, "clean": True},
    {"station_id": 6, "bin_id": 3, "bin_type": "Paper Recycle", "capacity": "Medium", "visible": False, "instructions": True, "clean": True},

    # Station 7
    {"station_id": 7, "bin_id": 1, "bin_type": "Trash", "capacity": "Medium", "visible": True, "instructions": True, "clean": True},
    {"station_id": 7, "bin_id": 2, "bin_type": "Recycle", "capacity": "Medium", "visible": True, "instructions": True, "clean": True},
    {"station_id": 7, "bin_id": 3, "bin_type": "Paper Recycle", "capacity": "Medium", "visible": True, "instructions": True, "clean": False},

    # Station 8
    {"station_id": 8, "bin_id": 1, "bin_type": "Trash", "capacity": "Low", "visible": True, "instructions": True, "clean": True},
    {"station_id": 8, "bin_id": 2, "bin_type": "Recycle", "capacity": "Low", "visible": True, "instructions": True, "clean": True},
    {"station_id": 8, "bin_id": 3, "bin_type": "Compost", "capacity": "Low", "visible": True, "instructions": True, "clean": True},

    # Station 9
    {"station_id": 9, "bin_id": 1, "bin_type": "Recycle", "capacity": "Low", "visible": True, "instructions": True, "clean": True},
    {"station_id": 9, "bin_id": 2, "bin_type": "Trash", "capacity": "Low", "visible": True, "instructions": True, "clean": True},
    {"station_id": 9, "bin_id": 3, "bin_type": "Compost", "capacity": "Low", "visible": True, "instructions": True, "clean": True},

    # Station 10
    {"station_id": 10, "bin_id": 1, "bin_type": "Paper Recycle", "capacity": "Medium", "visible": True, "instructions": True, "clean": True},
    {"station_id": 10, "bin_id": 2, "bin_type": "Recycle", "capacity": "Medium", "visible": True, "instructions": True, "clean": True},
    {"station_id": 10, "bin_id": 3, "bin_type": "Trash", "capacity": "Medium", "visible": True, "instructions": True, "clean": True},
    {"station_id": 10, "bin_id": 4, "bin_type": "Trash", "capacity": "Medium", "visible": True, "instructions": True, "clean": True},

    # Station 11
    {"station_id": 11, "bin_id": 1, "bin_type": "Trash", "capacity": "Low", "visible": True, "instructions": True, "clean": True},
    {"station_id": 11, "bin_id": 2, "bin_type": "Paper Recycle", "capacity": "Low", "visible": True, "instructions": True, "clean": True},
    {"station_id": 11, "bin_id": 3, "bin_type": "Recycle", "capacity": "Low", "visible": True, "instructions": True, "clean": True},
    {"station_id": 11, "bin_id": 4, "bin_type": "Compost", "capacity": "Low", "visible": True, "instructions": True, "clean": True},

    # Station 12
    {"station_id": 12, "bin_id": 1, "bin_type": "Trash", "capacity": "Low", "visible": True, "instructions": True, "clean": True},

    # Station 13
    {"station_id": 13, "bin_id": 1, "bin_type": "Trash", "capacity": "Low", "visible": True, "instructions": True, "clean": True},

    # Station 14
    {"station_id": 14, "bin_id": 1, "bin_type": "Paper Recycle", "capacity": "High", "visible": False, "instructions": True, "clean": True},
    {"station_id": 14, "bin_id": 2, "bin_type": "Recycle", "capacity": "High", "visible": False, "instructions": True, "clean": True},
    {"station_id": 14, "bin_id": 3, "bin_type": "Trash", "capacity": "High", "visible": False, "instructions": True, "clean": True},

    # Station 15
    {"station_id": 15, "bin_id": 1, "bin_type": "Paper Recycle", "capacity": "High", "visible": False, "instructions": True, "clean": True},
    {"station_id": 15, "bin_id": 2, "bin_type": "Recycle", "capacity": "High", "visible": False, "instructions": True, "clean": True},
    {"station_id": 15, "bin_id": 3, "bin_type": "Trash", "capacity": "High", "visible": False, "instructions": True, "clean": True},
]

DEFAULT_BIN_DATA = bin_data

def compute_station_convenience_custom(bin_data):
    """
    Returns a dictionary mapping station_id -> convenience factor (0-1)
    Rule:
    - Stations with only Trash bins: 1
    - All other stations: 0.75
    - Stations 1, 2, 12, 13 (near other trash stations): 0.5
    """
    station_bins = defaultdict(list)
    for b in bin_data:
        station_bins[b["station_id"]].append(b)
    
    convenience = {}
    for sid, bins in station_bins.items():
        bin_types = set(b["bin_type"] for b in bins)
        # Special stations near other trash stations
        if sid in [1, 2, 12, 13]:
            convenience[sid] = 0.5
        # Only-trash stations
        elif len(bin_types) == 1 and "Trash" in bin_types:
            convenience[sid] = 1.0
        # All other stations
        else:
            convenience[sid] = 0.75
    return convenience

def bell_curve_value(mean, std, low=0.0, high=1.0):
    """Sample a bounded value from a Gaussian distribution."""
    val = np.random.normal(mean, std)
    return min(max(val, low), high)

class PersonAgent(mg.GeoAgent):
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


        # Psychological / Social traits
        if self.agent_type == "engaged_sorter":
            # Knowledgeable & committed
            self.attitude = bell_curve_value(mean=0.85, std=0.05)
            self.subjective_norm = bell_curve_value(mean=0.8, std=0.1)
            self.perceived_control = bell_curve_value(mean=0.85, std=0.05)
            self.environmental_belief = bell_curve_value(mean=0.9, std=0.05)
            self.social_belief = bell_curve_value(mean=0.8, std=0.1)

        elif self.agent_type == "eager_sorter":
            # Low knowledge but high effort
            self.attitude = bell_curve_value(mean=0.8, std=0.1)  # strong motivation
            self.subjective_norm = bell_curve_value(mean=0.55, std=0.15)
            self.perceived_control = bell_curve_value(mean=0.4, std=0.15)  # might feel unsure
            self.environmental_belief = bell_curve_value(mean=0.7, std=0.15)
            self.social_belief = bell_curve_value(mean=0.5, std=0.15)
          

        elif self.agent_type == "uninvolved":
            # Low knowledge & low effort
            self.attitude = bell_curve_value(mean=0.3, std=0.15)
            self.subjective_norm = bell_curve_value(mean=0.3, std=0.15)
            self.perceived_control = bell_curve_value(mean=0.2, std=0.1)
            self.environmental_belief = bell_curve_value(mean=0.25, std=0.15)
            self.social_belief = bell_curve_value(mean=0.25, std=0.15)

        elif self.agent_type == "passive_knower":
            # Knowledgeable but passive
            self.attitude = bell_curve_value(mean=0.7, std=0.1)
            self.subjective_norm = bell_curve_value(mean=0.5, std=0.15)
            self.perceived_control = bell_curve_value(mean=0.6, std=0.15)
            self.environmental_belief = bell_curve_value(mean=0.7, std=0.1)
            self.social_belief = bell_curve_value(mean=0.55, std=0.15)
                     
        


        # Start with no fixed intention — it will evolve dynamically
        self.intention = 0.0  



    def __repr__(self):
        return f"Person {self.unique_id}"

    def set_daily_schedule(self, schedule):
        self.daily_schedule = schedule
        self.campus_state = "pending"
        self.route = []
        self.route_index = 0
        self.path_progress = 0.0

    def set_route(self, origin, destination):
        self.route = nx.shortest_path(
            self.model.walking_graph, origin, destination, weight="length"
        )
        self.route_index = 0
        self.path_progress = 0.0
        self.geometry = self.model.walking_graph.nodes[origin]["geometry"]

    def advance_route(self, distance):
        """Follow the shortest walking route and stop exactly at its target."""
        remaining = max(0.0, float(distance))
        while remaining > 0 and self.route_index < len(self.route) - 1:
            u, v = self.route[self.route_index:self.route_index + 2]
            length = self.model.walking_graph.edges[u, v]["length"]
            travel = min(remaining, length - self.path_progress)
            self.path_progress += travel
            remaining -= travel
            self.geometry = self.model.point_along_walking_edge(u, v, self.path_progress)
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
            was_staying = self.campus_state == "staying"
            self.campus_state = "leaving"
            origin = self.route[-1] if was_staying else self.route[self.route_index]
            # An agent already on an edge finishes that edge before heading out.
            if self.route_index < len(self.route) - 1 and self.path_progress:
                self.advance_route(self.model.walking_graph.edges[
                    self.route[self.route_index], self.route[self.route_index + 1]
                ]["length"] - self.path_progress)
                origin = self.route[self.route_index]
            self.set_route(origin, schedule.arrival_node)
        if self.campus_state in ("arriving", "leaving"):
            arrived = self.advance_route(self.model.path_step_distance)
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

    def get_network_neighbors(self):
        neighbors = list(self.model.network.neighbors(self))
        # For debugging / awareness
        print(f"Agent {self.unique_id} network neighbors: {[n.unique_id for n in neighbors]}")
        return neighbors

    def compute_accessibility_factor(self, radius=50):
        """
        Returns a value between 0 and 1 representing how accessible nearby stations are.
        radius: maximum distance (in same CRS units) to consider a station "accessible"
        """
        if not hasattr(self.model, "all_bins"):
            return 0

        accessible_stations = [
            station for station in self.model.all_bins  # use stations, not individual bins
            if station.geometry.distance(self.geometry) <= radius
        ]

        # Accessibility factor = proportion of stations within radius
        factor = len(accessible_stations) / len(self.model.all_bins) if self.model.all_bins else 0
        return factor


    
    def compute_intention_chance(self):
        spatial_radius = 100  # Distance to check neighbors within            
        my_pos = (self.geometry.x, self.geometry.y)  # Assuming point geometry

        # Get spatial neighbors from agents_by_type, not schedule
        spatial_neighbors = []
        for agent in self.model.agents_by_type[PersonAgent]:
            if agent != self:
                other_pos = (agent.geometry.x, agent.geometry.y)
                dist = ((my_pos[0] - other_pos[0])**2 + (my_pos[1] - other_pos[1])**2) ** 0.5
                if dist <= spatial_radius:
                    spatial_neighbors.append(agent)

        # Get network neighbors from your actual network object
        network_neighbors = []

        if hasattr(self.model, "network") and self.unique_id in self.model.network:
            neighbor_ids = list(self.model.network.neighbors(self.unique_id))
            network_neighbors = [self.model.network.nodes[n]["agent_ref"] for n in neighbor_ids]
        else:
            network_neighbors = []
        
    

        engaged_sorter_spatial = sum(1 for n in spatial_neighbors if n.agent_type == "engaged_sorter")
        engaged_sorter_network = sum(1 for n in network_neighbors if n.agent_type == "engaged_sorter")

        spatial_awareness = engaged_sorter_spatial / len(spatial_neighbors) if spatial_neighbors else 0
        network_awareness = engaged_sorter_network / len(network_neighbors) if network_neighbors else 0

        awareness = (spatial_awareness + network_awareness) / 2
        
        # NOTE: NEED TO REVIEW THIS EQUATION TO MATCH SURVEY ANSWERS AND SEE RELATIONSHIP BETWEEN AWARNESS AND intention
        
        base_intention_prob = 0.95

        #intention_chance = base_intention_prob * awareness    *original equation

        k = 10       # steepness
        x0 = 0.5     # midpoint awareness for 50% chance
        intention_chance = base_intention_prob / (1 + math.exp(-k * (awareness - x0)))



        # Calculate total neighbors counts
        total_network_neighbors = len(network_neighbors)
        total_spatial_neighbors = len(spatial_neighbors)

        # Debug prints with totals and engaged_sorter counts
        print(
            f"Agent {self.unique_id}: Network connections = {total_network_neighbors}, engaged_sorter neighbors = {engaged_sorter_network}; "
            f"Spatial connections = {total_spatial_neighbors}, engaged_sorter neighbors = {engaged_sorter_spatial}"
        )
        print(f"Agent {self.unique_id}: awareness updated to {awareness:.2f}")
        print(f"Agent {self.unique_id}: intention chance = {intention_chance:.3f}")

        return intention_chance


       


    def step(self):
        if not self.update_daily_location():
            return
        self.generate_waste()
        self.dispose_waste()
        neighbors_ids = list(self.model.network.neighbors(self.unique_id))
        neighbors = [agent for agent in self.model.person_agents if agent.unique_id in neighbors_ids and agent.campus_state in ("arriving", "staying", "leaving")]

        # === Network engaged_sorter neighbors count ===
        net_engaged_sorter = sum(1 for neighbor in neighbors if neighbor.agent_type == "engaged_sorter")

        # === Spatial neighbors within influence_radius ===
        buffered_geom = self.geometry.buffer(self.influence_radius)
        from mesa_geo import GeoAgent

        class TempAgent(GeoAgent):
            pass

        temp_agent = TempAgent(self.model, buffered_geom, self.model.space.crs)
        spatial_neighbors = self.model.space.get_intersecting_agents(temp_agent)
        spatial_engaged_sorter = [
            agent for agent in spatial_neighbors
            if isinstance(agent, PersonAgent) and agent.campus_state in ("arriving", "staying", "leaving") and agent.agent_type == "engaged_sorter" and agent != self
        ]

        engaged_sorter_net_count = net_engaged_sorter
        engaged_sorter_spatial_count = len(spatial_engaged_sorter)

        # === Update awareness ===
        awareness_increase = 0.1 * engaged_sorter_net_count + 0.05 * engaged_sorter_spatial_count
        self.awareness = min(1.0, self.awareness + awareness_increase)

        # Optional decay
        if engaged_sorter_net_count + engaged_sorter_spatial_count == 0:
            self.awareness = max(0, self.awareness - 0.05)

        # === Accessibility factor ===
        def accessibility_factor(radius=50):
            if not hasattr(self.model, "all_bins") or not self.model.all_bins:
                return 0
            accessible_stations = [
                station for station in self.model.all_bins
                if station.geometry.distance(self.geometry) <= radius
            ]
            return len(accessible_stations) / len(self.model.all_bins)

        access_factor = accessibility_factor(radius=50)  # adjust radius if needed

        # === Convenience factor ===
        convenience_factor = getattr(self, "convenience", 0.5)  # default if not set

        # === Intention probability (multiplicative) ===
        intention_prob = self.awareness * access_factor * convenience_factor

        # === Switching dynamics ===
        if self.agent_type == "non-engaged-sorter":
            if self.random.random() < intention_prob:
                print(f"Agent {self.unique_id} switched to engaged_sorter (p={intention_prob:.2f})")
                self.agent_type = "engaged_sorter"

        elif self.agent_type == "eager_sorter":
            for neighbor in neighbors:
                if neighbor.agent_type == "engaged_sorter" and self.random.random() < intention_prob:
                    self.agent_type = "engaged_sorter"
                    break

        elif self.agent_type == "engaged_sorter":
            if self.steps_engaged_sorter >= self.dropout_rate:
                self.agent_type = "uninvolved"
                self.steps_engaged_sorter = 0
            else:
                self.steps_engaged_sorter += 1

        elif self.agent_type == "uninvolved":
            self.steps_uninvolved += 1
            if self.steps_uninvolved >= 2:
                self.agent_type = "eager_sorter"
                self.steps_uninvolved = 0

        # === Path-constrained movement ===
        # One model step is currently treated as one minute. For this first
        # routing test, movement distance is a simple fixed model parameter.
        # Scheduled routing is handled at the start of this step.

        # === Count agent type for model summary ===
        self.model.counts[self.agent_type] += 1

    def generate_waste(self):
        """Accumulate an hourly mass rate while on campus; emit discrete items."""
        self.waste_mass_budget_kg += self.waste_rate_kg_per_hour / 60
        while self.waste_mass_budget_kg + 1e-12 >= self.model.waste_item_mass_kg:
            self.waste_mass_budget_kg -= self.model.waste_item_mass_kg
            category = self.random.choices(
                list(self.waste_profile), weights=list(self.waste_profile.values())
            )[0]
            item = WasteItem(
                self.model.waste_item_mass_kg, category,
                DEFAULT_DENSITY_KG_PER_L[category],
            )
            self.carried_waste.append(item)
            self.model.generated_items.append(item)

    def dispose_waste(self):
        if not self.carried_waste or not self.model.station_map:
            return
        reachable = sorted(
            (station for station in self.model.station_map.values()
             if station.geometry.distance(self.geometry) <= self.model.disposal_radius_m),
            key=lambda station: station.geometry.distance(self.geometry),
        )
        if not reachable:
            return
        for item in self.carried_waste[:]:
            # A person attempting to sort can use any station within reach.
            # Otherwise they use the nearest station and its landfill bin.
            accuracy = {
                "engaged_sorter": 1.0,
                "eager_sorter": 0.65,
                "passive_knower": 0.30,
                "uninvolved": 0.0,
            }.get(self.agent_type, 0.0)
            correct_stations = [
                station for station in reachable
                if any(b.category == item.category and b.can_accept(item) for b in station.bins)
            ]
            attempts_sorting = bool(correct_stations) and self.random.random() < accuracy
            station = correct_stations[0] if attempts_sorting else reachable[0]
            fitting = [b for b in station.bins if b.can_accept(item)]
            if not fitting:
                continue
            correct = [b for b in fitting if b.category == item.category]
            if correct and attempts_sorting:
                chosen = correct[0]
            else:
                chosen = next((b for b in fitting if b.category == "landfill"), fitting[0])
            if chosen.dispose(item):
                self.carried_waste.remove(item)
                self.model.disposal_records.append(DisposalRecord(
                    item, self.unique_id, station.station_id, chosen.bin_id,
                    chosen.category, chosen.category == item.category,
                    self.model.minute_of_day,
                ))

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
                 cleanliness=1.0, more_favorable=False, bin_id=None):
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
#if the bin is full
    def is_full(self):
        return self.fill_level >= self.capacity
#disposing of waste
    def can_accept(self, item):
        return self.fill_level + item.volume_l <= self.capacity + 1e-9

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
    def __init__(self, model, geometry, crs, station_id=None, bins=None, visibility=1.0):
        super().__init__(model, geometry, crs)
        self.station_id = station_id
        self.bins = bins if bins is not None else []  # Holds WasteBinAgent objects
        self.visibility = visibility  # how noticeable this station is (0–1)

    def add_bin(self, bin_agent):
        """Attach a WasteBinAgent to this station."""
        self.bins.append(bin_agent)

    def get_available_bins(self):
        """Return bins that are not full."""
        return [b for b in self.bins if not b.is_full()]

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
        path_step_distance=10.0,
        walking_paths_file=None,
        waste_rate_kg_per_hour=0.12,
        waste_profile=None,
        waste_item_mass_kg=0.05,
        disposal_radius_m=60.0,

    ):
        super().__init__()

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
            bin_data = DEFAULT_BIN_DATA
        self.station_convenience = compute_station_convenience_custom(bin_data)

        self.datacollector = DataCollector(
            model_reporters={
                "Avgawareness": lambda m: sum(a.awareness for a in m.schedule.agents if hasattr(a, "awareness")) / m.pop_size,
                "engaged_sorterCount": lambda m: sum(1 for a in m.schedule.agents if a.agent_type == "engaged_sorter"),
            }
        )          

        # Core space
        self.crs = crs
        self.space = mg.GeoSpace(crs=crs, warn_crs_conversion=False)
        
        # Fixed bin coordinates
        self.station_points = [
            Point(462451.85, 5033355.85),
            Point(462440.16, 5033345.20),
            Point(462449.54, 5033337.15),
            Point(462437.94, 5033338.49),
            Point(462451.00, 5033324.35),
            Point(462418.15, 5033336.65),
            Point(462383.20, 5033339.90),
            Point(462414.60, 5033435.90),
            Point(462425.10, 5033451.30),
            Point(462458.85, 5033435.85),
            Point(462344.10, 5033455.20),
            Point(462347.40, 5033451.30),
            Point(462336.80, 5033455.20),
            Point(462330.70, 5033491.60),
            Point(462344.10, 5033496.30),
        ]
        self.station_ids = list(range(1, 16))
        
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

        # Walking-network parameters. One model step is currently interpreted
        # as one minute. The 50 m value is deliberately provisional for this
        # proof of concept and can be calibrated later.
        self.path_step_distance = float(path_step_distance)

        # Default to walking_paths.geojson in the same folder as model.py,
        # while allowing another file to be supplied explicitly if desired.
        if walking_paths_file is None:
            walking_paths_file = Path(__file__).with_name("walking_paths.geojson")
        self.walking_paths_file = str(walking_paths_file)

        self.walking_graph = self.build_walking_graph(self.walking_paths_file)
        self.start_minute = 7 * 60 + 30
        self.minute_of_day = self.start_minute
        self.entrance_nodes = [node for node, degree in self.walking_graph.degree if degree == 1]
        if not self.entrance_nodes:
            self.entrance_nodes = list(self.walking_graph.nodes)
        self.destination_nodes = list(self.walking_graph.nodes)
        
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
                self.random, role, self.entrance_nodes, self.destination_nodes
            )
            start_point = self.walking_graph.nodes[daily_schedule.arrival_node]["geometry"]
            person = unique_person.create_agent(start_point)
            person.set_daily_schedule(daily_schedule)
            self.space.add_agents(person)
            self.person_agents.append(person)

        # Build network graph based on spatial proximity
        self.network = nx.Graph()
        for agent in self.person_agents:
            self.network.add_node(agent.unique_id, agent_ref=agent)

        # Connect agents within network_radius distance
        for i, agent1 in enumerate(self.person_agents):
            for agent2 in self.person_agents[i + 1:]:
                if agent1.geometry.distance(agent2.geometry) <= self.network_radius:
                    self.network.add_edge(agent1.unique_id, agent2.unique_id)
            
        print(f"Total agents: {len(self.person_agents)}")
        print(f"Total nodes in network: {self.network.number_of_nodes()}")
        print(f"Total edges in network: {self.network.number_of_edges()}")

        # Transform bin coordinates from WGS84 to UTM 17N
        transformer = Transformer.from_crs("EPSG:4326", self.crs, always_xy=True)
        wgs84_points = [
            (-73.5777225, 45.4959836),  # Station 1
            (-73.5778225, 45.4958836),  # Station 2
            (-73.5777325, 45.4958036),  # Station 3
            (-73.5778707, 45.4958146),  # Station 4
            (-73.5777025, 45.4956446),  # Station 5
            (-73.5781248, 45.4957846),  # Station 6
            (-73.578499, 45.4958246),   # Station 7
            (-73.5781731, 45.4967728),  # Station 8
            (-73.5780268, 45.4969228),  # Station 9
            (-73.5776066, 45.4967728),  # Station 10
            (-73.5789185, 45.4970228),  # Station 11
            (-73.5788785, 45.4969228),  # Station 12
            (-73.5790185, 45.4970228),  # Station 13
            (-73.5791032, 45.4974196),  # Station 14
            (-73.5789185, 45.4975164),  # Station 15
        ]
        self.station_points = [Point(transformer.transform(lon, lat)) for lon, lat in wgs84_points]
        self.station_ids = list(range(1, 16))

        # Create waste stations if bin_data is provided
        self.all_bins = []
        self.station_map = {}
        if bin_data:
            self.create_waste_agents(bin_data)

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
        for sid, pt in zip(self.station_ids, self.station_points):
            station = WasteStationAgent(self, pt, self.crs, sid)
            self.space.add_agents([station])
            self.station_map[sid] = station

        # create bins and attach to stations
        if bin_data:
            for bin in bin_data:
                pt = self.station_points[bin["station_id"]-1]
                bin_agent = WasteBinAgent(
                    self, pt, self.crs,
                    bin_type=bin["bin_type"],
                    bin_id=bin["bin_id"],
                    capacity=capacity_map[bin["capacity"]],
                    visible=bin["visible"],
                    instructions=bin["instructions"],
                    cleanliness=1.0 if bin["clean"] else 0.5
                )
                bin_agent.station = self.station_map[bin["station_id"]]
                self.station_map[bin["station_id"]].add_bin(bin_agent)
                self.all_bins.append(bin_agent)
            self.space.add_agents(self.all_bins)

    def compute_station_convenience_custom(bin_data):
        """
        Returns a dictionary mapping station_id -> convenience factor (0-1)
        Rule:
        - Stations with only Trash bins: 1
        - All other stations: 0.75
        - Stations 1, 2, 12, 13 (near other trash stations): 0.5
        """
        station_bins = defaultdict(list)
        for b in bin_data:
            station_bins[b["station_id"]].append(b)
    
        convenience = {}
        for sid, bins in station_bins.items():
            bin_types = set(b["bin_type"] for b in bins)
            # Special stations near other trash stations
            if sid in [1, 2, 12, 13]:
                convenience[sid] = 0.5
            # Only-trash stations
            elif len(bin_types) == 1 and "Trash" in bin_types:
                convenience[sid] = 1.0
            # All other stations
            else:
                convenience[sid] = 0.75
        return convenience

    # Apply to your model
    station_convenience = compute_station_convenience_custom(bin_data)
    print(station_convenience)
    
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

        # Update NeighbourhoodAgents
        self.agents_by_type[NeighbourhoodAgent].do("step")

        self.datacollector.collect(self)

        # The first experiment runs for exactly one simulated day.
        if self.minute_of_day >= self.start_minute + DAY_MINUTES:
            self.running = False
            
    def plot_network(self):
        #pos = {agent: (agent.geometry.x, agent.geometry.y) for agent in self.person_agents}
        pos = {agent.unique_id: (agent.geometry.x, agent.geometry.y) for agent in self.person_agents}
        nx.draw(self.network, pos, node_size=50, node_color='blue', edge_color='gray')
        plt.show()
