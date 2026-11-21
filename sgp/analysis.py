import csv
import json
from collections import Counter, defaultdict
from importlib.metadata import version
from pathlib import Path
from statistics import median

from .benchmark import write_json
from .exact import Stats

DECIDED = {"SAT", "UNSAT"}
STATUSES = ("SAT", "UNSAT", "TIMEOUT", "LICENSE_LIMIT", "UNKNOWN", "ERROR", "INVALID")
NAMES = {"g3": "Glucose", "cadical195": "CaDiCaL", "m22": "MiniSat", "cplex-mip": "CPLEX MIP",
         "cplex-cp": "CP Optimizer", "gurobi": "Gurobi", "cp-sat": "CP-SAT"}
COLORS = ("#286b82", "#449473", "#d17b2a", "#825b9f", "#b64956", "#4373b7", "#5c666f")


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
    if row["suite"] == "paper" and row["method"] == "sat":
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


def make_figures(rows: list[Stats], output: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import cnsplots as cns
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.ticker import FuncFormatter, MaxNLocator

    cns.setup_matplotlib()
    plt.rcParams.update({"text.usetex": False, "font.family": "DejaVu Sans", "font.size": 9})
    output.mkdir(parents=True, exist_ok=True)

    def save(fig, name: str) -> None:
        for suffix in ("pdf", "png"):
            cns.savefig(output / f"{name}.{suffix}", fig=fig, dpi=180, transparent=False,
                        bbox_inches="tight", pad_inches=0.08)
        plt.close(fig)

    main = [row for row in rows if row["suite"] == "main"]
    if main:
        instances = list(dict.fromkeys(row["instance"] for row in main))
        names = list(dict.fromkeys(label(row) for row in main))
        plotted: dict[tuple[str, str], list[Stats]] = defaultdict(list)
        for row in main:
            plotted[row["instance"], label(row)].append(row)
        fig, ax = plt.subplots(figsize=(8.0, 3.35))
        for j, name in enumerate(names):
            offsets, elapsed = [], []
            for i, instance in enumerate(instances):
                group = plotted[instance, name]
                offset = i + (j - (len(names) - 1) / 2) * 0.09
                decided = [item["solve_seconds"] for item in group if item["status"] in DECIDED]
                offsets.append(offset)
                elapsed.append(median(decided) if decided else float("nan"))
                if any(item["status"] == "TIMEOUT" for item in group):
                    ax.scatter(offset, group[0]["timeout"], color=COLORS[j], marker="^", s=21)
                if any(item["status"] == "LICENSE_LIMIT" for item in group):
                    ax.scatter(offset, group[0]["timeout"] * 1.23, color=COLORS[j], marker="x", s=23)
            ax.plot(offsets, elapsed, marker="o", markersize=3, linewidth=0.8, color=COLORS[j], label=name)
        ax.set(yscale="log", ylabel="Solve wall time (s)", xlabel="Instance (groups–players/group–weeks)",
               xticks=range(len(instances)), xticklabels=instances)
        ax.grid(axis="y", color="#e4e8ec", linewidth=0.6)
        handles, _ = ax.get_legend_handles_labels()
        handles.extend([
            Line2D([], [], color="#505050", marker="^", linestyle="None", label="Time limit"),
            Line2D([], [], color="#505050", marker="x", linestyle="None", label="License limit"),
        ])
        ax.legend(handles=handles, ncol=5, loc="lower center", bbox_to_anchor=(0.5, 1.04), frameon=False)
        save(fig, "runtime")

    encodings = [row for row in rows if row["suite"] == "encoding"]
    if encodings:
        labels = list(dict.fromkeys(row["instance"] for row in encodings))
        last = [row for row in encodings if row["instance"] == labels[-1] and row.get("cnf_clauses")]
        if last:
            names = [label(row) for row in last]
            fig, (left, right) = plt.subplots(1, 2, figsize=(7.4, 3.75), sharey=True)
            for ax, field, title, color in (
                (left, "cnf_variables", "Boolean variables", COLORS[0]),
                (right, "cnf_clauses", "CNF clauses", COLORS[2]),
            ):
                ax.barh(names, [row[field] for row in last], color=color, height=0.67)
                ax.set(xlabel=title, xlim=(0, max(row[field] for row in last) * 1.06))
                ax.xaxis.set_major_locator(MaxNLocator(nbins=5, integer=True))
                ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _position: f"{value:,.0f}"))
                ax.grid(axis="x", color="#e4e8ec", linewidth=0.6)
                ax.set_axisbelow(True)
            left.invert_yaxis()
            fig.subplots_adjust(wspace=0.27)
            save(fig, "cnf_size")

    summary = [item for item in group_summary(rows) if item["suite"] in ("main", "encoding")]
    if summary:
        fig, axes = plt.subplots(1, 2, figsize=(8.3, 4.1))
        for ax, suite, title in zip(axes, ("main", "encoding"), ("Solver comparison", "SAT encoding comparison")):
            group = [item for item in summary if item["suite"] == suite]
            names = [item["configuration"] for item in group]
            ax.barh(names, [item["decision_rate"] * 100 for item in group], color=COLORS[0], height=0.65)
            for j, item in enumerate(group):
                ax.text(102, j, f"{item['SAT'] + item['UNSAT']}/{item['runs']}", va="center",
                        fontsize=8, clip_on=False)
            ax.set(xlim=(0, 112), xlabel="Completed decisions (%)", title=title, xticks=[0, 25, 50, 75, 100])
            ax.grid(axis="x", color="#e4e8ec", linewidth=0.6)
            ax.set_axisbelow(True)
            ax.invert_yaxis()
        fig.subplots_adjust(wspace=0.86)
        save(fig, "decision_rate")


def tex(text: object) -> str:
    escaped = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
               "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
    return "".join(escaped.get(char, char) for char in str(text))


def tex_row(values: list[object]) -> str:
    return " & ".join(tex(value) for value in values)


def write_report_data(directory: Path, rows: list[Stats], env: Stats, summary: list[Stats]) -> None:
    generated = directory / "generated"
    generated.mkdir(parents=True, exist_ok=True)
    for suite in ("main", "encoding", "paper"):
        content = []
        for item in summary:
            if item["suite"] == suite:
                elapsed = item["median_solve_seconds_decided"]
                content.append(tex_row([
                    item["configuration"], item["runs"], item["SAT"], item["UNSAT"], item["TIMEOUT"],
                    item["LICENSE_LIMIT"], item["UNKNOWN"] + item["ERROR"] + item["INVALID"],
                    "--" if elapsed is None else f"{elapsed:.4f}",
                ]))
        (generated / f"{suite}.tex").write_text((r" \\" + "\n").join(content) + "\n", encoding="utf-8")

    counts = Counter(row["status"] for row in rows)
    values = {
        "RunCount": len(rows), "SatCount": counts["SAT"], "UnsatCount": counts["UNSAT"],
        "TimeoutCount": counts["TIMEOUT"], "LimitCount": counts["LICENSE_LIMIT"],
        "UnknownCount": counts["UNKNOWN"], "ErrorCount": counts["ERROR"], "InvalidCount": counts["INVALID"],
        "ExperimentCpu": env["cpu"], "ExperimentRam": f"{env['ram_bytes'] / 2**30:.1f}",
        "ExperimentOs": env["os"], "ExperimentPython": env["python"],
        "ExperimentPySat": env["packages"]["python-sat"], "ExperimentCpSat": env["packages"]["ortools"],
        "ExperimentGurobi": env["licenses"].get("gurobi", {}).get("version", "--"),
        "ExperimentCplexMip": env["licenses"].get("cplex-mip", {}).get("version", "--"),
        "ExperimentCplexCp": env["licenses"].get("cplex-cp", {}).get("version", "--"),
        "ExperimentPlot": version("cnsplots"),
    }
    macros = [rf"\newcommand{{\{name}}}{{{tex(value)}}}" for name, value in values.items()]
    (generated / "counts.tex").write_text("\n".join(macros) + "\n", encoding="utf-8")


def analyze(results: Path, report_dir: Path) -> None:
    rows = json.loads((results / "raw/runs.json").read_text(encoding="utf-8"))
    environment = json.loads((results / "raw/environment.json").read_text(encoding="utf-8"))
    audit = json.loads((results / "processed/audit.json").read_text(encoding="utf-8"))
    if len(rows) != environment["planned_runs"] or audit["sat_unsat_conflicts"] or audit["invalid"]:
        raise ValueError("benchmark is incomplete or contains conflicting or invalid results")
    summary = group_summary(rows)
    processed = results / "processed"
    write_json(processed / "summary.json", summary)
    write_csv(processed / "summary.csv", summary)
    make_figures(rows, results / "figures")
    write_report_data(report_dir, rows, environment, summary)
