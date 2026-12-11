"""Serve the Exobiosphere dashboard on localhost using the existing scheduler."""

import argparse
import csv
import io
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from scheduler import (
    Resources, exact_schedule, first_come_schedule, load_inputs,
    shuffled_baseline_counts, usage,
)


PROJECT = Path(__file__).resolve().parent
MAX_LIMIT = 2**53 - 1  # Largest whole number the browser can represent exactly.
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}


def compare(scenario, assays, budget):
    low, middle, high = shuffled_baseline_counts(assays, budget)
    result = {
        "scenario": scenario.name,
        "budget": budget._asdict(),
        "assays": [{"id": assay.id, **assay.cost._asdict()} for assay in assays],
        "shuffles": {"min": low, "median": middle, "max": high},
    }
    for key, solve in (("first_come", first_come_schedule), ("exact", exact_schedule)):
        selected = solve(assays, budget)
        result[key] = {
            "selected_ids": [assay.id for assay in selected],
            "used": usage(selected)._asdict(),
        }
    return result


def comparison_csv(result):
    rows = []
    for key, label in (("first_come", "First-come"), ("exact", "Exact search")):
        method = result[key]
        ids = method["selected_ids"]
        rows.append({
            "scenario": result["scenario"],
            "method": label,
            "candidate_count": len(result["assays"]),
            "assay_count": len(ids),
            "selected_ids": " ".join(ids),
            **{f"budget_{field}": value for field, value in result["budget"].items()},
            **{f"used_{field}": value for field, value in method["used"].items()},
            **{f"shuffled_first_come_{key}": value for key, value in result["shuffles"].items()},
        })
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def read_budget(query, defaults):
    limits = defaults._asdict()
    for field in limits.keys() & query.keys():
        value = query[field][0]
        if not (value.isascii() and value.isdigit() and len(value) <= 16):
            raise ValueError("Resource limits must be nonnegative whole numbers.")
        limits[field] = int(value)
        if limits[field] > MAX_LIMIT:
            raise ValueError("The resource limit is too large.")
    return Resources(**limits)


def create_server(port):
    pools, scenarios = load_inputs(PROJECT)
    for scenario in scenarios:
        for field, limit in scenario.budget._asdict().items():
            if limit > MAX_LIMIT:
                raise ValueError(f"{scenario.name}: {field} exceeds the browser limit of {MAX_LIMIT}.")
    scenarios_by_name = {scenario.name: scenario for scenario in scenarios}
    presets = [{"name": s.name, "budget": s.budget._asdict()} for s in scenarios]

    class Handler(BaseHTTPRequestHandler):
        def respond(self, status, kind, body, attachment=False):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if attachment:
                self.send_header("Content-Disposition", 'attachment; filename="exobiosphere-results.csv"')
            self.end_headers()
            self.wfile.write(body)

        def json_response(self, status, value):
            self.respond(status, "application/json; charset=utf-8", json.dumps(value).encode("utf-8"))

        def do_GET(self):
            url = urlsplit(self.path)
            if url.path in FILES:
                filename, kind = FILES[url.path]
                self.respond(200, kind, (PROJECT / "frontend" / filename).read_bytes())
                return
            if url.path == "/api/scenarios":
                self.json_response(200, {"scenarios": presets})
                return
            if url.path not in {"/api/compare", "/api/compare.csv"}:
                self.send_error(404)
                return

            try:
                query = parse_qs(url.query, keep_blank_values=True, max_num_fields=5)
                if any(len(values) != 1 for values in query.values()):
                    raise ValueError("Use one value per resource limit and scenario.")
                name = query.get("scenario", [""])[0]
                if name not in scenarios_by_name:
                    raise ValueError("Choose one of the available scenarios.")
                scenario = scenarios_by_name[name]
                budget = read_budget(query, scenario.budget)
                result = compare(scenario, pools[scenario.pool], budget)
            except ValueError as error:
                self.json_response(400, {"error": str(error)})
                return

            if url.path == "/api/compare.csv":
                self.respond(200, "text/csv; charset=utf-8", comparison_csv(result), attachment=True)
            else:
                self.json_response(200, result)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000, help="Local port (default: 8000).")
    args = parser.parse_args()
    try:
        with create_server(args.port) as server:
            print(f"Open http://127.0.0.1:{server.server_port} in your browser.", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (OSError, KeyError, ValueError, OverflowError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
