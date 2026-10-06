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
    kind: str | None = None
    generated_minute: int = 0
    source: str = "background"

    @property
    def accepted_streams(self):
        return ACCEPTED_STREAMS[self.kind] if self.kind else (self.category,)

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
    station_id: str | int
    bin_id: str | int
    bin_category: str
    correctly_sorted: bool
    minute: int


# User-provided case-study knowledge coverage, distinct from item frequencies.
RULE_WEIGHTS = dict(zip(
    ("food", "soiled_paper", "container", "styrofoam", "wrapper", "coffee_cup", "clean_paper"),
    (23, 20, 22, 7, 10, 10, 8),
))
RULE_MESSAGES = {
    "food": "All food waste is compostable.",
    "soiled_paper": "Napkins, paper bags and oily paper are compostable.",
    "container": "Most containers and packaging are recyclable.",
    "styrofoam": "Plastic #6 and styrofoam are not accepted for recycling.",
    "wrapper": "Composite chip and candy wrappers are not recyclable.",
    "coffee_cup": "Coffee cups belong in mixed recycling.",
    "clean_paper": "Clean paper can use mixed or paper recycling; soiled paper cannot use paper recycling.",
}
ACCEPTED_STREAMS = {
    "food": ("compost",), "soiled_paper": ("compost",),
    "container": ("mixed recycling",), "styrofoam": ("landfill",),
    "wrapper": ("landfill",), "coffee_cup": ("mixed recycling",),
    "clean_paper": ("paper recycling", "mixed recycling"),
}
