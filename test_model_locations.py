"""Named destinations remain linked to reachable pedestrian access nodes."""
import random
import unittest
from daily_schedule import sample_schedule
from model import GeoSIR


class ModelLocationTests(unittest.TestCase):
    def test_named_visits_and_arrival(self):
        model = GeoSIR(pop_size=30, seed=7, cleaner_count=0)
        self.assertEqual(len(model.entrance_location_ids), 4)
        self.assertEqual(len(model.destination_location_ids), 8)
        for person in model.person_agents:
            schedule = person.daily_schedule
            self.assertIn(schedule.arrival_location_id, model.entrance_location_ids)
            self.assertIn(schedule.destination_location_id, model.destination_location_ids)
            self.assertEqual(schedule.destination_node, model.location_nodes[schedule.destination_location_id])
        # Isolate each initial arrival journey from subsequent station outings.
        for person in model.person_agents:
            schedule = person.daily_schedule
            model.minute_of_day = schedule.arrival_minute
            person.update_daily_location()
            while person.campus_state == 'arriving':
                person.update_daily_location()
            self.assertEqual(person.campus_state, 'staying')
            self.assertTrue(person.geometry.equals(model.walking_graph.nodes[schedule.destination_node]['geometry']))

    def test_colocated_named_places(self):
        nodes = {'entrance': (0, 0), 'room': (0, 0)}
        schedule = sample_schedule(random.Random(7), 'student', ['entrance'], ['room'], nodes)
        self.assertEqual(schedule.destination_location_id, 'room')
        self.assertEqual(schedule.arrival_node, schedule.destination_node)

    def test_duplicate_ids_rejected(self):
        model = GeoSIR(pop_size=2, seed=7)
        model.model_locations_gdf.loc[1, 'location_id'] = model.model_locations_gdf.loc[0, 'location_id']
        with self.assertRaisesRegex(ValueError, 'unique'):
            model.configure_model_locations()


if __name__ == '__main__':
    unittest.main()
