import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from .benchmark import write_json
from .exact import Stats

DECIDED = {"SAT", "UNSAT"}
STATUSES = ("SAT", "UNSAT", "TIMEOUT", "LICENSE_LIMIT", "UNKNOWN", "ERROR", "INVALID")
NAMES = {"g3": "Glucose", "cadical195": "CaDiCaL", "m22": "MiniSat", "cplex-mip": "CPLEX MIP",
         "cplex-cp": "CP Optimizer", "gurobi": "Gurobi", "cp-sat": "CP-SAT"}


def encoding_name(row: Stats) -> str:
    if not row["symmetry"]:
        return "NSC without SB"
    if row["pairs"] == "meet":
        return "Meeting flags"
    if row["amo"] != "pairwise":
        return row["amo"].capitalize() + " AMO"
    return {"nsc": "NSC", "sequential": "Sequential size",
            "cardnet": "Cardinality net", "totalizer": "Totalizer"}[row["size"]]


def label(row: Stats) -> str:
    if row["suite"] == "encoding":
        return encoding_name(row)
    name = NAMES.get(row["solver"], row["solver"])
    if row["suite"] in {"paper", "extension"} and row["method"] == "sat":
        return name + (" direct" if row["pairs"] == "direct" else " meeting flags")
    return name


def group_summary(rows: list[Stats]) -> list[Stats]:
    grouped: dict[tuple[str, str], list[Stats]] = defaultdict(list)
    for row in rows:
        grouped[row["suite"], label(row)].append(row)
    summary = []
    for (suite, name), group in grouped.items():
        counts = Counter(row["status"] for row in group)
        decided = [row["solve_seconds"] for row in group if row["status"] in DECIDED]
        summary.append({
            "suite": suite, "configuration": name, "runs": len(group),
            **{status: counts[status] for status in STATUSES},
            "decision_rate": len(decided) / len(group),
            "median_solve_seconds_decided": median(decided) if decided else None,
        })
    return summary


def write_csv(path: Path, rows: list[Stats]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def analyze(results: Path) -> None:
    rows = json.loads((results / "raw/runs.json").read_text(encoding="utf-8"))
    environment = json.loads((results / "raw/environment.json").read_text(encoding="utf-8"))
    audit = json.loads((results / "processed/audit.json").read_text(encoding="utf-8"))
    if len(rows) != environment["planned_runs"] or audit["sat_unsat_conflicts"] or audit["invalid"]:
        raise ValueError("benchmark is incomplete or contains conflicting or invalid results")
    summary = group_summary(rows)
    processed = results / "processed"
    write_json(processed / "summary.json", summary)
    write_csv(processed / "summary.csv", summary)
