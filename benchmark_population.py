"""Repeatable CPU benchmarks; these do not measure browser FPS or transport."""
import argparse
from datetime import datetime, timezone
import gc
import json
from pathlib import Path
import platform
from statistics import median
from time import perf_counter

from model import GeoSIR
from map_data import agent_snapshot, agent_geojson


def summarize(samples):
    ordered = sorted(samples)
    return {'median_ms': median(samples) * 1000,
            'p95_ms': ordered[min(len(ordered)-1, int(len(ordered)*0.95))] * 1000}


def benchmark(population, warmup, steps, seed):
    gc.collect()
    start = perf_counter()
    model = GeoSIR(pop_size=population, seed=seed)
    initialization = perf_counter() - start
    for _ in range(warmup):
        model.step()
    timings = {name: [] for name in ('step', 'snapshot', 'geojson', 'serialization')}
    active, sizes = [], []
    for _ in range(steps):
        start = perf_counter()
        model.step()
        timings['step'].append(perf_counter()-start)
        start = perf_counter()
        snapshot = agent_snapshot(model)
        timings['snapshot'].append(perf_counter()-start)
        start = perf_counter()
        data = agent_geojson(snapshot)
        timings['geojson'].append(perf_counter()-start)
        start = perf_counter()
        payload = json.dumps(data, separators=(',', ':')).encode()
        timings['serialization'].append(perf_counter()-start)
        active.append(len(snapshot))
        sizes.append(len(payload))
    return {'population': population, 'initialization_s': initialization,
            'seed': seed, 'warmup_minutes': warmup, 'measured_minutes': steps,
            'end_minute': model.minute_of_day, 'active_min': min(active),
            'active_max': max(active), 'payload_bytes_max': max(sizes),
            'social_edges': model.network.number_of_edges(),
            **{name: summarize(values) for name, values in timings.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--populations', nargs='+', type=int, default=[100, 500, 1000, 5000])
    parser.add_argument('--warmup', type=int, default=60)
    parser.add_argument('--steps', type=int, default=30)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--output', type=Path, default=Path('benchmarks/population.json'))
    args = parser.parse_args()
    if min(args.populations) < 1 or args.warmup < 0 or args.steps < 1 or args.warmup + args.steps > 1440:
        parser.error('Use positive populations/steps and 0 <= warmup; total minutes must be <= 1440.')
    report = {'created_at': datetime.now(timezone.utc).isoformat(),
              'python': platform.python_version(), 'platform': platform.platform(),
              'scope': 'CPU only; excludes widget synchronization, charts, network and browser drawing.',
              'results': []}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for n in args.populations:
        print(f'Benchmarking {n} people...', flush=True)
        result = benchmark(n, args.warmup, args.steps, args.seed)
        report['results'].append(result)
        args.output.write_text(json.dumps(report, indent=2)+'\n')
        print(f"  active {result['active_min']}-{result['active_max']}; "
              f"step median {result['step']['median_ms']:.1f} ms; "
              f"initialization {result['initialization_s']:.2f} s", flush=True)


if __name__ == '__main__':
    main()
