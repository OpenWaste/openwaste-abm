"""Reproducible one-day smoke experiments; not calibrated causal estimates."""
import argparse
import csv
from pathlib import Path
from model import GeoSIR

SCENARIOS = {
    'baseline': {}, 'smart': {'smart_bins': True}, 'screens': {'screens': True},
    'ambassadors_targeted': {'ambassador_mode': 'targeted'},
    'ambassadors_random': {'ambassador_mode': 'random'},
    'combined': {'smart_bins': True, 'screens': True, 'ambassador_mode': 'targeted'},
}


def run(seeds=3, population=20):
    rows = []
    for name, settings in SCENARIOS.items():
        for seed in range(seeds):
            model = GeoSIR(pop_size=population, seed=seed, **settings)
            initial_knowledge = model.research_metrics()['knowledge_percent']
            while model.running:
                model.step()
            stats = model.research_metrics()
            assert abs(stats['generated_kg']-stats['disposed_kg']-stats['carried_kg']) < 1e-8
            assert abs(stats['disposed_kg']-stats['collected_kg']-sum(i.mass_kg for b in model.all_bins for i in b.items)) < 1e-8
            rows.append(dict(scenario=name, seed=seed, population=population,
                             initial_knowledge_percent=initial_knowledge, **stats))
            print(name, seed, round(stats['correct_fraction'], 3), flush=True)
    output = Path(__file__).with_name('research_results') / 'scenarios.csv'
    output.parent.mkdir(exist_ok=True)
    with output.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    return rows


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--seeds', type=int, default=3)
    parser.add_argument('--population', type=int, default=20)
    args = parser.parse_args()
    run(args.seeds, args.population)
