"""Research v2 behavior. All uncalibrated coefficients live in research_config.json."""
import json
import math
from pathlib import Path

import mesa
import networkx as nx
from waste import WasteItem, DisposalRecord, RULE_WEIGHTS, ACCEPTED_STREAMS


def clamp(value):
    return max(0., min(1., value))


def load_config(path=None):
    cfg = json.loads(Path(path or Path(__file__).with_name('research_config.json')).read_text())
    for key in ('smart_probability', 'screen_probability', 'ambassador_probability',
                'knowledge_probability', 'arrival_acquaintance_probability', 'background_share',
                'misinformation_probability', 'social_learning_probability', 'motivation_threshold'):
        if not 0 <= cfg[key] <= 1:
            raise ValueError(f'{key} must be in [0, 1]')
    if len(cfg['tpb_weights']) != 3 or any(w < 0 for w in cfg['tpb_weights']) or not math.isclose(sum(cfg['tpb_weights']), 1):
        raise ValueError('TPB weights must be three nonnegative values summing to one')
    if set(cfg['item_profile']) != set(RULE_WEIGHTS):
        raise ValueError('Item profile must contain all seven rule types')
    for item in cfg['item_profile'].values():
        if item['weight'] < 0 or item['mass_kg'] <= 0 or item['density'] <= 0:
            raise ValueError('Invalid item profile')
    if sum(i['weight'] for i in cfg['item_profile'].values()) <= 0:
        raise ValueError('Item weights must have positive total')
    if not cfg['screen_rules'] or any(r not in RULE_WEIGHTS for r in cfg['screen_rules']):
        raise ValueError('Screen loop must contain known rule IDs')
    for key in ('message_minutes', 'cleaner_service_minutes', 'ambassador_duration_minutes'):
        if cfg[key] <= 0:
            raise ValueError(f'{key} must be positive')
    for role in ('student', 'staff', 'faculty', 'visitor'):
        bounds = cfg['acquaintance_ranges'].get(role)
        if (not isinstance(bounds, list) or len(bounds) != 2
                or any(type(v) is not int for v in bounds)
                or not 0 <= bounds[0] <= bounds[1]):
            raise ValueError(f'Invalid acquaintance range for {role}')
    for key in ('arrival_neighbor_count', 'arrival_window_minutes'):
        if type(cfg[key]) is not int or cfg[key] < 1:
            raise ValueError(f'{key} must be a positive integer')
    return cfg


class ResearchPerson:
    def init_research(self):
        c = self.model.research_config
        self.attitude = clamp(self.random.gauss(c['attitude_mean'], c['attitude_sd']))
        self.subjective_norm = clamp(self.random.gauss(c['norm_mean'], .15))
        self.stream_norms = {s: self.subjective_norm for streams in ACCEPTED_STREAMS.values() for s in streams}
        self.known_rules = {r for r in RULE_WEIGHTS if self.random.random() < c['knowledge_probability']}
        self.misconceptions = {}
        self.confidence = self.knowledge_score / 100
        self.perceived_control = self.confidence
        self.encounters = set()
        self.item_decisions = {}
        self.events_done = set()
        self.outing = None
        self.walking_speed_m_s = self.model.walking_speed_m_s

    @property
    def knowledge_score(self):
        return sum(RULE_WEIGHTS[r] for r in self.known_rules)

    def learn(self, rule, source):
        if rule is None or rule in self.known_rules:
            return False
        self.known_rules.add(rule)
        self.misconceptions.pop(rule, None)
        self.confidence = self.knowledge_score / 100
        self.model.learning_events.append((self.model.minute_of_day, self.unique_id, rule, source))
        return True

    def tpb(self, stream='compost'):
        c = self.model.research_config
        available = max(0, self.daily_schedule.departure_minute - self.model.minute_of_day)
        time_control = min(1., available / max(1., c['max_wait_minutes']))
        self.perceived_control = clamp(.55 * self.confidence + .45 * time_control)
        a, n, p = c['tpb_weights']
        self.intention = clamp(a * self.attitude + n * self.stream_norms.get(stream, self.subjective_norm) + p * self.perceived_control)
        return self.intention

    def generate_waste(self):
        c = self.model.research_config
        self.waste_mass_budget_kg += self.waste_rate_kg_per_hour / 60 * c['background_share']
        profile = c['item_profile']
        # A persistent next item avoids bias against heavier items as budget accrues.
        if not hasattr(self, 'next_item_kind'):
            self.next_item_kind = self.random.choices(list(profile), [v['weight'] for v in profile.values()])[0]
        while self.waste_mass_budget_kg >= profile[self.next_item_kind]['mass_kg']:
            kind = self.next_item_kind
            self.emit_item(kind, 'background')
            self.waste_mass_budget_kg -= profile[kind]['mass_kg']
            self.next_item_kind = self.random.choices(list(profile), [v['weight'] for v in profile.values()])[0]

    def emit_item(self, kind, source):
        spec = self.model.research_config['item_profile'][kind]
        item = WasteItem(spec['mass_kg'], ACCEPTED_STREAMS[kind][0], spec['density'],
                         kind=kind, generated_minute=self.model.minute_of_day, source=source)
        self.carried_waste.append(item)
        self.model.generated_items.append(item)

    def plan_outings(self):
        arrival, departure = self.daily_schedule.arrival_minute, self.daily_schedule.departure_minute
        self.outing_events = [(arrival + (departure-arrival)//3, 'coffee'),
                              (arrival + 2*(departure-arrival)//3, 'meal')]
        self.outing_budget = self.waste_rate_kg_per_hour * (departure-arrival)/60 * (1-self.model.research_config['background_share'])

    def update_outing(self):
        if self.campus_state != 'staying':
            return
        if self.outing is None:
            self.seek_station()
        if self.outing is None:
            for index, (minute, kind) in enumerate(self.outing_events):
                if index not in self.events_done and self.model.minute_of_day >= minute:
                    self.events_done.add(index)
                    self.outing = (kind, 'out')
                    origin = self.route[-1]
                    # Mapped food/coffee destinations can replace these connected proxies.
                    targets = [n for n in nx.node_connected_component(self.model.walking_graph, origin) if n != origin]
                    if not targets:
                        self.outing = None
                        return
                    self.set_route(origin, self.random.choice(targets))
                    break
        if self.outing is not None and self.advance_route(self.walking_speed_m_s * 60):
            kind, direction = self.outing
            if kind == 'sorting':
                if direction == 'out':
                    self.outing = (kind, 'back')
                    self.set_route(self.route[-1], self.daily_schedule.destination_node)
                else:
                    self.outing = None
            elif direction == 'out':
                choices = ('coffee_cup', 'soiled_paper') if kind == 'coffee' else ('food', 'container', 'wrapper', 'soiled_paper')
                # Each outing has half the event budget; unspent mass is not fabricated.
                budget = self.outing_budget / 2
                while True:
                    fitting = [k for k in choices if self.model.research_config['item_profile'][k]['mass_kg'] <= budget + 1e-12]
                    if not fitting:
                        break
                    selected = self.random.choice(fitting)
                    self.emit_item(selected, kind)
                    budget -= self.model.research_config['item_profile'][selected]['mass_kg']
                self.outing = (kind, 'back')
                self.set_route(self.route[-1], self.daily_schedule.destination_node)
            else:
                self.outing = None

    def seek_station(self):
        if not self.carried_waste:
            return
        origin = self.route[-1]
        options = []
        for item in self.carried_waste:
            decision = self.item_decisions.get(id(item))
            if not decision or not decision[0]:
                continue
            for station in self.model.station_map.values():
                if not any(b.category in decision[1] and b.can_accept(item) for b in station.get_available_bins()):
                    continue
                node = self.model.station_nodes[station.station_id]
                if node == origin or self.model.walking_graph.nodes[node]['geometry'].distance(station.geometry) > self.model.disposal_radius_m:
                    continue
                try:
                    distance = nx.shortest_path_length(self.model.walking_graph, origin, node, weight='length')
                except nx.NetworkXNoPath:
                    continue
                if self.model.minute_of_day + distance/(self.walking_speed_m_s*60) <= decision[2]:
                    options.append((distance, node))
        if options:
            self.outing = ('sorting', 'out')
            self.set_route(origin, min(options)[1])

    def educate(self, station):
        c = self.model.research_config
        sid = station.station_id
        if station.screen and (sid, 'screen') not in self.encounters:
            self.encounters.add((sid, 'screen'))
            rule = station.screen_rules[(self.model.minute_of_day // c['message_minutes']) % len(station.screen_rules)]
            if self.tpb() >= c['motivation_threshold'] and rule not in self.known_rules and self.random.random() < c['screen_probability']:
                self.learn(rule, 'screen')
        if getattr(station, 'educator', None) is not None and station.educator.active and (sid, 'ambassador') not in self.encounters:
            self.encounters.add((sid, 'ambassador'))
            for stream in self.stream_norms:
                self.stream_norms[stream] = clamp(self.stream_norms[stream] + .1)
            missing = [r for r in RULE_WEIGHTS if r not in self.known_rules]
            if missing and self.random.random() < c['ambassador_probability']:
                self.learn(self.random.choice(missing), 'ambassador')

    def dispose_waste(self):
        reachable = sorted((s for s in self.model.station_map.values()
                            if s.geometry.distance(self.geometry) <= self.model.disposal_radius_m),
                           key=lambda s: s.geometry.distance(self.geometry))
        for station in reachable:
            self.educate(station)
        for item in self.carried_waste[:]:
            c = self.model.research_config
            key = id(item)
            if key not in self.item_decisions:
                effort = self.random.random() < self.tpb(item.category)
                if item.kind in self.known_rules or item.kind is None:
                    perceived = item.accepted_streams
                elif item.kind in self.misconceptions:
                    perceived = (self.misconceptions[item.kind],)
                elif item.kind in ('styrofoam', 'wrapper') and 'container' in self.known_rules:
                    perceived = ('mixed recycling',)
                else:
                    perceived = (self.random.choice(('landfill', 'mixed recycling', 'compost')),)
                wait = c['max_wait_minutes'] * self.intention * self.perceived_control
                deadline = min(self.model.minute_of_day + wait, self.daily_schedule.departure_minute)
                self.item_decisions[key] = [effort, perceived, deadline]
            effort, perceived, deadline = self.item_decisions[key]
            for station in reachable:
                if item.kind in self.known_rules:
                    perceived = item.accepted_streams
                fitting = [b for b in station.get_available_bins() if b.can_accept(item)]
                chosen = next((b for b in fitting if b.category in perceived), None) if effort else None
                if chosen is None and (not effort or self.model.minute_of_day >= deadline):
                    chosen = next((b for b in fitting if b.category == 'landfill'), None)
                if chosen is None:
                    continue
                # Feedback requires a deposit attempt, not merely passing the bin.
                feedback_key = (station.station_id, 'smart', key)
                if station.smart and feedback_key not in self.encounters:
                    self.encounters.add(feedback_key)
                    if item.kind not in self.known_rules and self.random.random() < c['smart_probability']:
                        self.learn(item.kind, 'smart')
                        effort, perceived = True, item.accepted_streams
                        self.item_decisions[key][:2] = [effort, perceived]
                        correct_bin = next((b for b in fitting if b.category in perceived), None)
                        if correct_bin is not None:
                            chosen = correct_bin
                        elif self.model.minute_of_day < deadline:
                            continue
                        else:
                            chosen = next((b for b in fitting if b.category == 'landfill'), None)
                            if chosen is None:
                                continue
                chosen.dispose(item)
                self.carried_waste.remove(item)
                del self.item_decisions[key]
                record = DisposalRecord(item, self.unique_id, station.station_id, chosen.bin_id,
                                        chosen.category, chosen.category in item.accepted_streams, self.model.minute_of_day)
                self.model.disposal_records.append(record)
                self.model.observation_events.append((record, self.geometry, effort))
                break

    def research_step(self):
        self.movement_remaining = self.walking_speed_m_s * 60
        active = self.update_daily_location()
        if not active:
            return
        self.generate_waste()
        self.dispose_waste()
        self.update_outing()
        self.dispose_waste()
        # Reset only after leaving a station's range, not at each message cycle.
        near = {s.station_id for s in self.model.station_map.values()
                if s.geometry.distance(self.geometry) <= self.model.disposal_radius_m}
        self.encounters = {e for e in self.encounters if e[0] in near}
        high = self.tpb() >= self.model.research_config['motivation_threshold']
        knowledgeable = self.knowledge_score >= 60
        self.agent_type = ('engaged_sorter' if knowledgeable else 'eager_sorter') if high else ('passive_knower' if knowledgeable else 'uninvolved')
        self.model.counts[self.agent_type] += 1


class AmbassadorAgent(mesa.Agent):
    """Station-assigned educator; one staffing slot per enabled station."""
    def __init__(self, model, station):
        super().__init__(model)
        self.station = station
        self.geometry = station.geometry
        station.educator = self

    @property
    def active(self):
        return self.station.ambassador and self.model.ambassador_start <= self.model.minute_of_day < self.model.ambassador_end


class CleanerAgent(mesa.Agent):
    """One bin per service, graph travel time and minimum service interval."""
    def __init__(self, model):
        super().__init__(model)
        self.node = model.entrance_nodes[0]
        self.target = None
        self.ready_at = model.start_minute
        self.next_service = model.start_minute

    def step(self):
        m = self.model
        if self.target is not None:
            if m.minute_of_day >= self.ready_at:
                b = self.target
                m.collected_items.extend(b.items)
                m.cleaning_events.append((m.minute_of_day, b.bin_id, sum(i.mass_kg for i in b.items)))
                b.reset_bin()
                self.node = m.station_nodes[b.station.station_id]
                self.target = None
                self.next_service = m.minute_of_day + m.cleaning_interval_minutes
            return
        if m.minute_of_day < self.next_service:
            return
        reserved = {a.target for a in m.cleaners}
        candidates = [b for b in m.all_bins if b.fill_level > 0 and b not in reserved]
        candidates.sort(key=lambda b: b.fill_level / b.capacity, reverse=True)
        for b in candidates:
            try:
                distance = nx.shortest_path_length(m.walking_graph, self.node, m.station_nodes[b.station.station_id], weight='length')
            except nx.NetworkXNoPath:
                continue
            self.target = b
            self.ready_at = m.minute_of_day + max(1, math.ceil(distance/(m.walking_speed_m_s*60))) + m.research_config['cleaner_service_minutes']
            break


def observe(model):
    c = model.research_config
    by_id = {p.unique_id: p for p in model.person_agents}
    for record, position, effort in model.observation_events:
        actor = by_id[record.person_id]
        for p in model.person_agents:
            if p is actor or p.campus_state not in ('arriving', 'staying', 'leaving') or p.geometry.distance(position) > c['observation_radius_m']:
                continue
            tied = model.network.has_edge(actor.unique_id, p.unique_id)
            strength = 2 if tied else 1
            stream = record.bin_category
            rate = c['norm_learning_rate'] * strength
            # Observable effort and use of a stream, not omniscient correctness.
            p.stream_norms[stream] = clamp(p.stream_norms[stream] + rate * (float(effort) - p.stream_norms[stream]))
            rule = record.item.kind
            if rule is None or rule in p.known_rules:
                continue
            if tied and rule in actor.known_rules and model.random.random() < c['social_learning_probability']:
                p.learn(rule, 'social')
                p.attitude = clamp(p.attitude + c['attitude_learning_rate'] * (actor.attitude-p.attitude))
            elif model.random.random() < c['misinformation_probability'] * (1-p.confidence) * strength:
                p.misconceptions[rule] = stream
    model.observation_events.clear()


def metrics(model):
    records = model.disposal_records
    disposed = sum(r.item.mass_kg for r in records)
    diverted = sum(r.item.mass_kg for r in records if r.correctly_sorted and r.bin_category != 'landfill')
    contamination = sum(r.item.mass_kg for r in records if not r.correctly_sorted and r.bin_category != 'landfill')
    carbon = baseline = 0.
    for r in records:
        factors = model.research_config['carbon_kg_co2e_per_kg'].get(r.item.kind, {'landfill': 0})
        base = factors['landfill']
        baseline += r.item.mass_kg * base
        carbon += r.item.mass_kg * (factors.get(r.bin_category, base) if r.correctly_sorted else base)
    return {
        'generated_kg': sum(i.mass_kg for i in model.generated_items),
        'disposed_kg': disposed, 'diverted_kg': diverted, 'contamination_kg': contamination,
        'carried_kg': sum(i.mass_kg for p in model.person_agents for i in p.carried_waste),
        'collected_kg': sum(i.mass_kg for i in model.collected_items),
        'correct_fraction': sum(r.correctly_sorted for r in records)/len(records) if records else 0,
        'knowledge_percent': sum(p.knowledge_score for p in model.person_agents)/max(1, len(model.person_agents)),
        'co2e_kg': carbon, 'avoided_co2e_kg': baseline-carbon,
        'learning_events': len(model.learning_events), 'cleaning_services': len(model.cleaning_events),
        'full_bin_minutes': model.full_bin_minutes,
    }
