import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scheduler import (
    Assay, Resources, exact_schedule, first_come_schedule, load_inputs, usage,
)


PROJECT = Path(__file__).resolve().parent


def reachable_maximum(assays, budget):
    """Independent oracle based on reachable total mass, energy and time."""
    totals = {(0, 0, 0): 0}
    for assay in assays:
        if assay.cost.peak_w > budget.peak_w:
            continue
        for previous, count in list(totals.items()):
            new = tuple(a + b for a, b in zip(previous, assay.cost[:3]))
            if all(value <= limit for value, limit in zip(new, budget[:3])):
                totals[new] = max(totals.get(new, 0), count + 1)
    return max(totals.values())


class SchedulerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pools, cls.scenarios = load_inputs(PROJECT)

    def test_demo_shows_why_order_matters(self):
        demo = self.scenarios[0]
        assays = self.pools[demo.pool]
        self.assertEqual([a.id for a in first_come_schedule(assays, demo.budget)], ["A"])
        self.assertEqual([a.id for a in exact_schedule(assays, demo.budget)], ["B", "C", "D"])
        self.assertEqual(usage(exact_schedule(assays, demo.budget)), demo.budget)

    def test_peak_power_is_maximum_and_over_limit_assay_is_skipped(self):
        assays = [
            Assay("Too high", Resources(1, 20, 20, 91)),
            Assay("Fits exactly", Resources(1, 20, 20, 90)),
            Assay("Also fits", Resources(1, 15, 20, 80)),
        ]
        budget = Resources(10, 100, 60, 90)
        expected = tuple(assays[1:])
        self.assertEqual(usage(expected), Resources(2, 35, 40, 90))
        self.assertEqual(exact_schedule(assays, budget), expected)
        self.assertEqual(first_come_schedule(assays, budget), expected)

    def test_each_scenario_is_feasible_and_optimal(self):
        for scenario in self.scenarios:
            with self.subTest(scenario=scenario.name):
                assays = self.pools[scenario.pool]
                exact = exact_schedule(assays, scenario.budget)
                first = first_come_schedule(assays, scenario.budget)
                self.assertEqual(len(exact), reachable_maximum(assays, scenario.budget))
                self.assertGreaterEqual(len(exact), len(first))
                for selection in (exact, first):
                    self.assertEqual(len(selection), len(set(selection)))
                    self.assertTrue(all(a <= b for a, b in zip(usage(selection), scenario.budget)))
                shuffled = list(assays)
                random.Random(19).shuffle(shuffled)
                self.assertEqual(len(exact_schedule(shuffled, scenario.budget)), len(exact))

    def test_zero_capacity_returns_empty_schedule(self):
        assays = self.pools["demo"]
        self.assertEqual(exact_schedule(assays, Resources(0, 0, 0, 0)), ())
        self.assertEqual(first_come_schedule(assays, Resources(0, 0, 0, 0)), ())

    def test_seeded_small_cases_match_independent_oracle(self):
        rng = random.Random(252)
        for case in range(100):
            assays = [
                Assay(str(index), Resources(rng.randint(1, 5), rng.randint(5, 20),
                      rng.randint(10, 30), rng.randint(125, 160)))
                for index in range(rng.randint(0, 9))
            ]
            budget = Resources(rng.randint(0, 25), rng.randint(0, 80),
                               rng.randint(0, 100), rng.randint(125, 160))
            with self.subTest(case=case):
                self.assertEqual(len(exact_schedule(assays, budget)),
                                 reachable_maximum(assays, budget))

    def test_command_line_runs_from_another_directory_and_writes_results(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "run.csv"
            run = subprocess.run(
                [sys.executable, str(PROJECT / "scheduler.py"), "--results", str(output)],
                cwd=temp_dir, check=True, capture_output=True, text=True,
            )
            self.assertIn("Low power", run.stdout)
            self.assertEqual(output.read_bytes(), (PROJECT / "results.csv").read_bytes())


if __name__ == "__main__":
    unittest.main()
