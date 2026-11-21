import csv
import json
import logging
import os
import platform
import sys
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import psutil

from .exact import Stats
from .problem import Instance
from .runner import COMMERCIAL, Run, bounded_probe, solve

logger = logging.getLogger(__name__)


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def package_versions() -> Stats:
    packages = ("python-sat", "gurobipy", "cplex", "docplex", "ortools", "psutil")
    versions = {}
    for package in packages:
        try:
            versions[package] = version(package)
        except PackageNotFoundError:
            versions[package] = None
    return versions


def environment() -> Stats:
    processor = platform.processor() or platform.machine()
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                processor = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        except OSError:
            pass
    elif Path("/proc/cpuinfo").is_file():
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("model name"):
                processor = line.partition(":")[2].strip()
                break
    return {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "python": platform.python_version(), "os": platform.platform(), "cpu": processor,
        "physical_cores": psutil.cpu_count(logical=False), "logical_cores": os.cpu_count(),
        "ram_bytes": psutil.virtual_memory().total, "packages": package_versions(),
        "sat_engines": {"g3": "Glucose 3 via PySAT", "cadical195": "CaDiCaL 1.9.5 via PySAT",
                        "m22": "MiniSat 2.2 via PySAT"},
    }


def matrix(config: Stats, cpoptimizer: str | None) -> list[tuple[str, Instance, Run]]:
    entries = []
    for suite in config["suites"]:
        for triplet in suite["instances"]:
            for base in suite["runs"]:
                args = {"timeout": suite["seconds"], "model_timeout": config["model_timeout"], **base}
                run = Run(**args, cpoptimizer=cpoptimizer)
                for seed in config["seeds"] if run.supports_seed else config["seeds"][:1]:
                    entries.append((suite["name"], Instance(*triplet), Run(**args, seed=seed, cpoptimizer=cpoptimizer)))
    return entries


def save_results(output: Path, rows: list[Stats]) -> Stats:
    write_json(output / "raw/runs.json", rows)
    fields = sorted(set().union(*(row.keys() for row in rows)))
    with (output / "raw/runs.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in row.items()})
    by_instance: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        by_instance[row["instance"]][row["status"]].append(row["id"])
    contradictions = {
        inst: {status: found[status] for status in ("SAT", "UNSAT")}
        for inst, found in by_instance.items() if {"SAT", "UNSAT"} <= found.keys()
    }
    invalid = [row["id"] for row in rows if row["status"] == "INVALID"]
    audit = {"runs": len(rows), "sat_unsat_conflicts": contradictions, "invalid": invalid}
    write_json(output / "processed/audit.json", audit)
    return audit


def benchmark(config_path: Path, output: Path, cpoptimizer: str | None = None) -> bool:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    planned = matrix(config, cpoptimizer)
    if not planned:
        raise ValueError("benchmark plan is empty")
    raw = output / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    rows = []
    journal = raw / "runs.jsonl"
    if journal.exists():
        raise ValueError("benchmark already exists in the output directory; use a new --output path")
    with journal.open("x", encoding="utf-8", newline="\n") as stream:
        licenses = {
            method: bounded_probe(method, cpoptimizer)
            for method in COMMERCIAL if any(run.method == method for _, _, run in planned)
        }
        env = {**environment(), "licenses": licenses, "configuration": config, "planned_runs": len(planned),
               "workers_per_solver": 1, "concurrent_runs": 1}
        write_json(raw / "environment.json", env)
        for index, (suite, instance, run) in enumerate(planned, 1):
            identifier = f"{index:03d}-{suite}-{instance.name}"
            result = solve(instance, run, licenses.get(run.method))
            schedule = result.pop("schedule", None)
            row = {"id": identifier, "suite": suite, **result}
            if row["status"] == "SAT":
                path = Path("solutions") / f"{identifier}.json"
                write_json(output / path, {"instance": asdict(instance), "schedule": schedule})
                row["solution_file"] = path.as_posix()
            rows.append(row)
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
            stream.flush()
            logger.info("%3d/%d %s %s %-24s %s", index, len(planned), suite, instance.name, run.label, row["status"])
    audit = save_results(output, rows)
    return not (audit["sat_unsat_conflicts"] or audit["invalid"])
