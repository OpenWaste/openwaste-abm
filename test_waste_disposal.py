"""Behavioral and accounting regressions for research v2."""
import unittest
from dataclasses import replace
from unittest.mock import patch

from shapely.geometry import Point
from model import GeoSIR, WasteStationAgent, WasteBinAgent
from research import observe
from waste import RULE_WEIGHTS


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.m = GeoSIR(pop_size=2, seed=7, cleaner_count=0)
        self.p = self.m.person_agents[0]
        self.p.campus_state = 'staying'
        self.p.daily_schedule = replace(self.p.daily_schedule, departure_minute=1200)
        self.p.geometry = Point(0, 0)
        self.p.known_rules = set(RULE_WEIGHTS)
        self.p.confidence = 1
        self.p.attitude = 1
        self.p.stream_norms = {s: 1 for s in self.p.stream_norms}
        self.m.station_map = {}
        self.m.all_bins = []

    def station(self, sid, x, streams):
        s = WasteStationAgent(self.m, Point(x, 0), self.m.crs, sid)
        for i, stream in enumerate(streams):
            b = WasteBinAgent(self.m, s.geometry, self.m.crs, stream, capacity=1, bin_id=f'{sid}-{i}')
            b.station = s
            s.add_bin(b)
            self.m.all_bins.append(b)
        self.m.station_map[sid] = s
        return s

    def test_weighted_knowledge_and_paper_alternative(self):
        self.assertEqual(self.p.knowledge_score, 100)
        self.p.known_rules = {'food', 'coffee_cup'}
        self.assertEqual(self.p.knowledge_score, 33)
        self.p.known_rules.add('clean_paper')
        self.station(1, 0, ['Recycle'])
        self.p.emit_item('clean_paper', 'test')
        with patch.object(self.p.random, 'random', return_value=0):
            self.p.dispose_waste()
        self.assertTrue(self.m.disposal_records[-1].correctly_sorted)

    def test_motivated_bypasses_trash_then_deadline_fallback(self):
        self.station(1, 0, ['Trash'])
        self.p.emit_item('food', 'test')
        with patch.object(self.p.random, 'random', return_value=0):
            self.p.dispose_waste()
        self.assertEqual(len(self.p.carried_waste), 1)
        self.m.minute_of_day += 16
        self.p.dispose_waste()
        self.assertEqual(self.m.disposal_records[-1].bin_category, 'landfill')

    def test_unmotivated_uses_trash(self):
        self.station(1, 0, ['Trash', 'Compost'])
        self.p.emit_item('food', 'test')
        with patch.object(self.p.random, 'random', return_value=1):
            self.p.dispose_waste()
        self.assertEqual(self.m.disposal_records[-1].bin_category, 'landfill')

    def test_disabled_compost_and_capacity(self):
        s = self.station(1, 0, ['Compost'])
        s.compost_enabled = False
        self.p.emit_item('food', 'test')
        self.p.dispose_waste()
        self.assertEqual(len(self.p.carried_waste), 1)
        s.compost_enabled = True
        s.bins[0].capacity = .01
        self.assertFalse(s.bins[0].can_accept(self.p.carried_waste[0]))

    def test_smart_feedback_teaches_and_corrects(self):
        s = self.station(1, 0, ['Trash', 'Compost'])
        s.smart = True
        self.p.known_rules.clear()
        self.p.emit_item('food', 'test')
        with patch.object(self.p.random, 'random', return_value=0):
            self.p.dispose_waste()
        self.assertIn('food', self.p.known_rules)
        self.assertTrue(self.m.disposal_records[-1].correctly_sorted)
        self.assertFalse(self.p.learn('food', 'smart'))

    def test_screen_one_trial_per_encounter_and_motivation(self):
        s = self.station(1, 0, ['Trash'])
        s.screen = True
        self.p.known_rules.clear()
        self.p.attitude = 0
        self.p.confidence = 0
        self.p.stream_norms = {s: 0 for s in self.p.stream_norms}
        with patch.object(self.p.random, 'random', return_value=0):
            self.p.educate(s)
        self.assertEqual(self.p.known_rules, set())
        self.p.encounters.clear()
        self.p.attitude = self.p.confidence = 1
        self.p.stream_norms = {s: 1 for s in self.p.stream_norms}
        with patch.object(self.p.random, 'random', return_value=.24) as draw:
            self.p.educate(s)
            self.p.educate(s)
        self.assertEqual(draw.call_count, 1)
        self.assertEqual(len(self.p.known_rules), 1)

    def test_exception_overrides_packaging_and_carbon(self):
        self.station(1, 0, ['Trash', 'Recycle'])
        self.p.emit_item('styrofoam', 'test')
        with patch.object(self.p.random, 'random', return_value=0):
            self.p.dispose_waste()
        self.assertTrue(self.m.disposal_records[-1].correctly_sorted)
        self.assertEqual(self.m.research_metrics()['diverted_kg'], 0)
        self.assertEqual(self.m.research_metrics()['avoided_co2e_kg'], 0)

    def test_social_observation_and_resistance(self):
        self.station(1, 0, ['Trash'])
        other = self.m.person_agents[1]
        other.geometry = self.p.geometry
        other.campus_state = 'staying'
        other.known_rules = set()
        other.confidence = 0
        self.p.known_rules.clear()
        self.p.emit_item('food', 'test')
        with patch.object(self.p.random, 'random', return_value=1):
            self.p.dispose_waste()
        with patch.object(self.m.random, 'random', return_value=0):
            observe(self.m)
        self.assertEqual(other.misconceptions['food'], 'landfill')
        other.learn('food', 'test')
        self.assertNotIn('food', other.misconceptions)

    def test_seed_mass_balance_and_cleaning(self):
        results = []
        for _ in range(2):
            m = GeoSIR(pop_size=6, seed=23, smart_bins=True, screens=True,
                       cleaner_count=1, cleaning_interval_minutes=20)
            for _ in range(1440):
                m.step()
            stats = m.research_metrics()
            self.assertAlmostEqual(stats['generated_kg'], stats['disposed_kg'] + stats['carried_kg'])
            self.assertAlmostEqual(stats['disposed_kg'], stats['collected_kg'] + sum(i.mass_kg for b in m.all_bins for i in b.items))
            self.assertTrue(all(b.fill_level <= b.capacity + 1e-9 for b in m.all_bins))
            times = [e[0] for e in m.cleaning_events]
            self.assertTrue(all(b-a >= 20 for a,b in zip(times,times[1:])))
            self.assertGreater(len(times), 0)
            results.append(stats)
        self.assertEqual(results[0], results[1])

    def test_feedback_probability_boundaries(self):
        for draw, expected in ((.329, True), (.33, False)):
            self.m.disposal_records.clear()
            self.p.known_rules.clear()
            self.p.encounters.clear()
            self.p.item_decisions.clear()
            self.p.carried_waste.clear()
            self.m.station_map.clear()
            station = self.station(1, 0, ['Trash', 'Compost'])
            station.smart = True
            self.p.emit_item('food', 'test')
            item = self.p.carried_waste[0]
            self.p.item_decisions[id(item)] = [False, ('landfill',), self.m.minute_of_day + 10]
            with patch.object(self.p.random, 'random', return_value=draw):
                self.p.dispose_waste()
            self.assertEqual('food' in self.p.known_rules, expected)

    def test_movement_budget_and_en_route_encounter(self):
        m = GeoSIR(pop_size=1, seed=2, cleaner_count=0, disposal_radius_m=1)
        p = m.person_agents[0]
        u, v, edge = max(m.walking_graph.edges(data=True), key=lambda e: e[2]['length'])
        p.set_route(u, v)
        station = next(iter(m.station_map.values()))
        station.geometry = m.point_along_walking_edge(u, v, edge['length']/2)
        m.station_map = {station.station_id: station}
        p.known_rules = set(RULE_WEIGHTS)
        p.emit_item('styrofoam', 'test')
        p.item_decisions[id(p.carried_waste[0])] = [True, ('landfill',), 1000]
        p.movement_remaining = edge['length']
        p.advance_route(edge['length'])
        self.assertEqual(len(m.disposal_records), 1)
        position = p.geometry
        p.advance_route(1000)
        self.assertEqual(position, p.geometry)
        self.assertAlmostEqual(p.movement_remaining, 0)

    def test_equal_ambassador_staffing(self):
        a = GeoSIR(pop_size=1, seed=1, ambassador_mode='targeted')
        b = GeoSIR(pop_size=1, seed=1, ambassador_mode='random')
        self.assertEqual(a.ambassador_end-a.ambassador_start, b.ambassador_end-b.ambassador_start)


if __name__ == '__main__':
    unittest.main()
