# Exobiosphere — Orbital lab scheduler

Bradu Stanislav and Croitoru Artemie · FAF252 · Technical University of Moldova (UTM)

A simulated space lab has a list of experiments and limited resources. The scheduler picks the largest group the lab can finish. An assay means a lab test. All inputs are made up for the simulation.

## Run the browser dashboard

```sh
python3 web.py
```

Open [localhost:8000](http://127.0.0.1:8000). Pick a scenario, edit its resource limits, and run a comparison. The dashboard shows both schedules on the same timeline, compares their resource use, and lets you filter the assay queue or export the current results as CSV.

The dashboard uses the same scheduler and sample files as the command-line demo. It runs offline with Python 3 and needs no package installation. If port 8000 is in use, run `python3 web.py --port 8001` and open [localhost:8001](http://127.0.0.1:8001).

## Run the demo on a Mac

1. Open **Exobiosphere FAF252.pptx**.
2. When you reach slide 5, double-click **Run Demo.command** in Finder.
3. The Terminal window shows the first-come schedule running **A** and the exact search running **B, C and D**.
4. Press Enter to close the demo.

The demo needs Python 3 and works offline. It has no third-party package dependencies. If you already have Terminal open in this folder, use `python3 scheduler.py --demo`.

## What to say

- **Stanislav, slides 1–2.** “We simulate a lab in space. We want to finish as many experiments as we can. Every experiment takes weight, battery energy and time, and has a maximum power draw.”
- **Artemie, slides 3–4.** “First-come takes experiments in the order they arrive. Our method checks bigger groups first. Under normal limits it found 11 experiments. First-come fit 4 in the supplied order and had a median of 8 across 100 shuffled orders.”
- **Stanislav runs slide 5.** “The first method picks A. It has 15 minutes left, but none of the remaining tests fits all the limits.”
- **Artemie closes.** “Our program picks B, C and D. They use 6 kg, 60 Wh and 60 minutes. The highest power draw is 120 W, so the schedule fits all four limits.”

If the demo window is unavailable, slide 5 contains the same inputs and expected result. The deck has full speaker notes.

## Run the other scenarios

```sh
python3 scheduler.py
python3 scheduler.py --scenario "Low power"
python3 scheduler.py --results rerun.csv
python3 -B -m unittest -v
```

| Scenario | First-come in file order | First-come median from 100 shuffles | Exact search |
| --- | ---: | ---: | ---: |
| Four-assay demo | 1 | 3 | 3 |
| Nominal | 4 | 8 | 11 |
| Low energy | 3 | 6 | 9 |
| Short window | 3 | 6 | 8 |
| Low power | 7 | 8 | 9 |

`assays.csv` holds 4 demo assays and 16 mission assays. `scenarios.csv` holds the limits. You can change any limit in that file and run the matching scenario again. `results.csv` contains the saved results, with selected IDs, resource use and the range of first-come counts after shuffling with seed 2026.

## How it works

- **First-come** scans the file in order. It takes each assay that fits the remaining limits and keeps scanning after a skip.
- **Exact search** tries groups from biggest to smallest and stops at the first group within the limits. It has already ruled out every larger group. If several groups tie, the program returns the first in file order. The search supports up to 20 candidate assays per pool.
- **Mass, energy and time** add across the selected assays. **Peak power** is the highest power draw of any selected assay, because the lab runs one assay at a time. Each assay counts equally. The model assumes the lab is ready to run each assay and omits setup time.

The tests verify the demo, peak-power boundaries, results from a fresh run, and the optimal assay counts against an independent calculation.

[UTM hackathon challenge brief](https://prodiusskool.com/hackathon)
