import random
import unittest
from types import SimpleNamespace
from social_network import build_social_network
from research import load_config


class SocialNetworkTests(unittest.TestCase):
    def people(self, n):
        return [SimpleNamespace(unique_id=i, daily_schedule=SimpleNamespace(
            role='student', arrival_minute=480+i//3, arrival_node=(0,0))) for i in range(n)]

    def test_bounds_scaling_and_reproducibility(self):
        means = []
        for n in (100, 1000, 5000):
            people = self.people(n)
            graph = build_social_network(people, random.Random(42), load_config())
            self.assertEqual(set(graph), set(range(n)))
            self.assertFalse(any(a == b for a, b in graph.edges))
            self.assertTrue(all(d <= graph.nodes[i]['target_degree'] <= 30 for i,d in graph.degree))
            means.append(sum(dict(graph.degree).values())/n)
            self.assertGreater(means[-1], 18)
        self.assertLess(max(means)-min(means), 2)
        self.assertEqual(set(graph.edges), set(build_social_network(people, random.Random(42), load_config()).edges))

    def test_arrival_preference_and_schedule_preservation(self):
        people = self.people(3)
        schedules = [p.daily_schedule for p in people]
        cfg = load_config()
        cfg['arrival_acquaintance_probability'] = 1
        graph = build_social_network(people, random.Random(1), cfg)
        self.assertEqual(graph.number_of_edges(), 3)
        self.assertTrue(all(p.daily_schedule is s for p,s in zip(people,schedules)))

    def test_small_populations(self):
        for n in (0,1,2):
            graph = build_social_network(self.people(n),random.Random(1),load_config())
            self.assertEqual(graph.number_of_edges(), n*(n-1)//2)

if __name__ == '__main__':
    unittest.main()
