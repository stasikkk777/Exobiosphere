"""Select the largest set of simulated assays that fits a mission's budgets."""

import argparse
import csv
import random
from itertools import combinations
from pathlib import Path
from statistics import median
from typing import NamedTuple


class Resources(NamedTuple):
    mass_kg: int
    energy_wh: int
    duration_min: int
    peak_w: int


class Assay(NamedTuple):
    id: str
    cost: Resources


class Scenario(NamedTuple):
    name: str
    pool: str
    budget: Resources


def load_inputs(directory):
    def read_resources(row):
        return Resources(*(int(row[field]) for field in Resources._fields))

    pools = {}
    with (directory / "assays.csv").open(newline="", encoding="utf-8-sig") as file:
        for row in csv.DictReader(file):
            assay = Assay(row["id"], read_resources(row))
            pool = pools.setdefault(row["pool"], [])
            if not assay.id or any(amount <= 0 for amount in assay.cost):
                raise ValueError("Each assay needs an ID and positive resource costs.")
            if assay.cost.energy_wh * 60 > assay.cost.peak_w * assay.cost.duration_min:
                raise ValueError(f"Energy and duration imply power above the peak for {assay.id}.")
            if any(existing.id == assay.id for existing in pool):
                raise ValueError(f"Duplicate assay ID in pool {row['pool']}: {assay.id}")
            pool.append(assay)

    scenarios = []
    with (directory / "scenarios.csv").open(newline="", encoding="utf-8-sig") as file:
        for row in csv.DictReader(file):
            scenario = Scenario(row["scenario"], row["pool"], read_resources(row))
            if scenario.pool not in pools:
                raise ValueError(f"Unknown assay pool: {scenario.pool}")
            if any(limit < 0 for limit in scenario.budget):
                raise ValueError(f"Negative budget in scenario: {scenario.name}")
            scenarios.append(scenario)
    return pools, scenarios


def usage(assays):
    mass = energy = duration = peak = 0
    for assay in assays:
        assay_mass, assay_energy, assay_duration, assay_peak = assay.cost
        mass += assay_mass
        energy += assay_energy
        duration += assay_duration
        # The lab runs one assay at a time, so their power draws never overlap.
        peak = max(peak, assay_peak)
    return Resources(mass, energy, duration, peak)


def fits(cost, budget):
    return all(amount <= limit for amount, limit in zip(cost, budget))


def first_come_schedule(assays, budget):
    selected = []
    for assay in assays:
        candidate = [*selected, assay]
        if fits(usage(candidate), budget):
            selected.append(assay)
    return tuple(selected)


def exact_schedule(assays, budget):
    if len(assays) > 20:
        raise ValueError("This demo supports up to 20 assays per pool.")
    assays = [assay for assay in assays if fits(assay.cost, budget)]
    # Every larger subset has already been ruled out when the first one fits.
    for count in range(len(assays), 0, -1):
        for candidate in combinations(assays, count):
            if fits(usage(candidate), budget):
                return candidate
    return ()


def shuffled_baseline_counts(assays, budget):
    rng = random.Random(2026)
    shuffled = list(assays)
    counts = []
    for _ in range(100):
        rng.shuffle(shuffled)
        counts.append(len(first_come_schedule(shuffled, budget)))
    return min(counts), median(counts), max(counts)


def run_scenario(scenario, assays):
    budget = scenario.budget
    print(f"\n{scenario.name}  |  {len(assays)} candidate assays")
    print(f"Budget: {budget.mass_kg} kg, {budget.energy_wh} Wh, "
          f"{budget.duration_min} min, {budget.peak_w} W peak")
    shuffled_low, shuffled_median, shuffled_high = shuffled_baseline_counts(assays, budget)
    rows = []
    for method, schedule in (
        ("First-come", first_come_schedule(assays, budget)),
        ("Exact search", exact_schedule(assays, budget)),
    ):
        used = usage(schedule)
        ids = " ".join(assay.id for assay in schedule)
        count = f"{len(schedule)} {'assay' if len(schedule) == 1 else 'assays'}"
        print(f"{method:12} {count:>9}  |  "
              f"{used.mass_kg:2} kg  {used.energy_wh:3} Wh  {used.duration_min:3} min  "
              f"{used.peak_w:3} W peak  |  {ids or 'None'}")
        rows.append({
            "scenario": scenario.name,
            "method": method,
            "candidate_count": len(assays),
            "assay_count": len(schedule),
            "selected_ids": ids,
            **{f"budget_{key}": value for key, value in budget._asdict().items()},
            **{f"used_{key}": value for key, value in used._asdict().items()},
            "shuffled_first_come_min": shuffled_low,
            "shuffled_first_come_median": shuffled_median,
            "shuffled_first_come_max": shuffled_high,
        })
        if scenario.name == "Demo":
            start = 0
            for assay in schedule:
                end = start + assay.cost.duration_min
                print(f"  {assay.id}  minute {start} to {end}")
                start = end
    print(f"First-come across 100 shuffled queues: range {shuffled_low}–{shuffled_high}, "
          f"median {shuffled_median:g}")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--demo", action="store_true", help="Run the four-assay example.")
    selection.add_argument("--scenario", help="Run one named scenario from scenarios.csv.")
    parser.add_argument("--results", type=Path, help="Write results to this CSV path.")
    args = parser.parse_args()
    try:
        pools, scenarios = load_inputs(Path(__file__).resolve().parent)
        wanted = "demo" if args.demo else args.scenario
        selected = [scenario for scenario in scenarios
                    if wanted is None or scenario.name.casefold() == wanted.casefold()]
        if not selected:
            available = ", ".join(scenario.name for scenario in scenarios)
            raise ValueError(f"No matching scenario. Available: {available or 'none'}")
        rows = [
            row for scenario in selected
            for row in run_scenario(scenario, pools[scenario.pool])
        ]
        if args.results:
            with args.results.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
