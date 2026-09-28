"""Check station choice when a complete station is farther than a trash bin."""

import unittest

from model import GeoSIR
from waste import DEFAULT_DENSITY_KG_PER_L, WasteItem


class WasteDisposalTest(unittest.TestCase):
    def setUp(self):
        self.model = GeoSIR(pop_size=1)
        self.person = self.model.person_agents[0]
        station_11 = self.model.station_map[11]
        station_12 = self.model.station_map[12]
        station_13 = self.model.station_map[13]
        self.person.geometry = next(
            point
            for _, _, edge in self.model.walking_graph.edges(data=True)
            for index in range(201)
            if (point := edge["geometry"].interpolate(index / 200, normalized=True))
            and station_11.geometry.distance(point) <= self.model.disposal_radius_m
            and station_12.geometry.distance(point) < station_11.geometry.distance(point)
            and station_12.geometry.distance(point) < station_13.geometry.distance(point)
        )
        self.person.carried_waste = [
            WasteItem(0.05, "mixed recycling", DEFAULT_DENSITY_KG_PER_L["mixed recycling"])
        ]

    def test_engaged_sorter_uses_reachable_recycling_bin(self):
        self.person.agent_type = "engaged_sorter"
        self.person.dispose_waste()
        record = self.model.disposal_records[-1]
        self.assertEqual(record.station_id, 11)
        self.assertEqual(record.bin_category, "mixed recycling")
        self.assertTrue(record.correctly_sorted)

    def test_uninvolved_person_uses_nearest_landfill_bin(self):
        self.person.agent_type = "uninvolved"
        self.person.dispose_waste()
        record = self.model.disposal_records[-1]
        self.assertEqual(record.station_id, 12)
        self.assertEqual(record.bin_category, "landfill")
        self.assertFalse(record.correctly_sorted)


if __name__ == "__main__":
    unittest.main()
