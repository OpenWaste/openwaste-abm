"""Population representation must account for every active person exactly once."""
import unittest
from types import SimpleNamespace
from shapely.geometry import Point
from map_data import agent_snapshot, deck_population, population_counts
from model import GeoSIR


class PopulationMapTests(unittest.TestCase):
    def test_overlap_and_outings(self):
        people = [SimpleNamespace(unique_id=i, campus_state=state, route=route,
                                  route_index=index, geometry=Point(x, 45),
                                  agent_type=kind)
                  for i, (state, route, index, x, kind) in enumerate([
                      ('staying', [0], 0, -73, 'engaged_sorter'),
                      ('staying', [0, 1], 1, -73, 'uninvolved'),
                      ('staying', [0, 1], 0, -73, 'engaged_sorter'),
                      ('arriving', [0, 1], 0, -72, 'uninvolved'),
                      ('pending', [], 0, -73, 'uninvolved'),
                      ('left', [0], 0, -73, 'uninvolved'),
                      ('staying', [], 0, -72, 'engaged_sorter'),
                  ])]
        model = SimpleNamespace(person_agents=people, crs='EPSG:4326')
        counts = population_counts(model)
        self.assertEqual(counts, dict(active=5, travelling=2, at_destinations=3))
        travellers, groups = deck_population(agent_snapshot(model))
        self.assertEqual([p['id'] for p in travellers], [2, 3])
        self.assertEqual([g['count'] for g in groups], [2, 1])
        self.assertEqual(groups[0]['types'], {'engaged_sorter': 1, 'uninvolved': 1})
        self.assertEqual(groups[0]['position'], [-73, 45])
        self.assertEqual(deck_population([]), ([], []))

    def test_counts_follow_real_model_steps(self):
        model = GeoSIR(pop_size=30, seed=7, cleaner_count=0)
        for _ in range(90):
            model.step()
            counts = population_counts(model)
            travellers, groups = deck_population(agent_snapshot(model))
            self.assertEqual(len(travellers), counts['travelling'])
            self.assertEqual(sum(g['count'] for g in groups), counts['at_destinations'])
            self.assertEqual(counts['active'], counts['travelling'] + counts['at_destinations'])

class MotionTraceTests(unittest.TestCase):
    def test_tracing_preserves_model_and_caches_display_frame(self):
        from map_data import deck_motion_frame
        baseline = GeoSIR(pop_size=10, seed=9, cleaner_count=0)
        animated = GeoSIR(pop_size=10, seed=9, cleaner_count=0)
        deck_motion_frame(animated)
        saw_motion = False
        for _ in range(12):
            for _ in range(10):
                baseline.step()
                animated.step()
            frame = deck_motion_frame(animated)
            self.assertIs(frame, deck_motion_frame(animated))
            for person in frame['people']:
                if len(person.get('motion', [])) > 1:
                    saw_motion = True
                    self.assertEqual(person['motion'][-1], person['position'])
            self.assertEqual(agent_snapshot(baseline), agent_snapshot(animated))
            self.assertTrue(all(not getattr(p, 'map_motion', []) for p in animated.person_agents))
        self.assertTrue(saw_motion)
        self.assertEqual(len(baseline.disposal_records), len(animated.disposal_records))


if __name__ == '__main__':
    unittest.main()
