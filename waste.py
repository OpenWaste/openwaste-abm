"""Passive waste records and provisional generation assumptions."""

from dataclasses import dataclass


CATEGORIES = ("landfill", "mixed recycling", "paper recycling", "compost")
BIN_CATEGORIES = {
    "Trash": "landfill",
    "Recycle": "mixed recycling",
    "Paper Recycle": "paper recycling",
    "Compost": "compost",
}
# kg/L; replace these illustrative values when item data is available.
DEFAULT_DENSITY_KG_PER_L = {
    "landfill": 0.15,
    "mixed recycling": 0.08,
    "paper recycling": 0.12,
    "compost": 0.50,
}
DEFAULT_WASTE_PROFILE = {
    "landfill": 0.35,
    "mixed recycling": 0.30,
    "paper recycling": 0.15,
    "compost": 0.20,
}


@dataclass(frozen=True)
class WasteItem:
    mass_kg: float
    category: str
    density_kg_per_l: float
    co2e_kg_per_kg: float | None = None

    def __post_init__(self):
        if self.mass_kg <= 0 or self.density_kg_per_l <= 0:
            raise ValueError("Waste mass and density must be positive")
        if self.category not in CATEGORIES:
            raise ValueError(f"Unknown waste category: {self.category}")

    @property
    def volume_l(self):
        return self.mass_kg / self.density_kg_per_l


@dataclass(frozen=True)
class DisposalRecord:
    item: WasteItem
    person_id: int
    station_id: int
    bin_id: int
    bin_category: str
    correctly_sorted: bool
    minute: int
