import argparse
import json
import logging
import sys
from dataclasses import asdict
from pathlib import Path

from .benchmark import benchmark, environment, write_json
from .problem import Instance, validate
from .runner import COMMERCIAL, METHODS, SAT_SOLVERS, Run, bounded_probe, solve
from .sat import AMO_ENCODINGS, PAIR_ENCODINGS, SIZE_ENCODINGS


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description="Exact Social Golfer Problem models")
    commands = cli.add_subparsers(dest="command", required=True)

    single = commands.add_parser("solve", help="solve and validate one instance")
    for key in ("g", "p", "w"):
        single.add_argument(key, type=int)
    single.add_argument("--method", choices=METHODS, default="sat")
    single.add_argument("--solver", choices=SAT_SOLVERS, default="g3")
    single.add_argument("--size", choices=SIZE_ENCODINGS, default="nsc")
    single.add_argument("--amo", choices=AMO_ENCODINGS, default="pairwise")
    single.add_argument("--pairs", choices=PAIR_ENCODINGS, default="direct")
    single.add_argument("--no-symmetry", action="store_true")
    single.add_argument("--seed", type=int, default=1)
    single.add_argument("--timeout", type=float, default=5.0)
    single.add_argument("--model-timeout", type=float, default=15.0)
    single.add_argument("--cpoptimizer", help="path to the installed CP Optimizer executable")
    single.add_argument("--output", type=Path, help="save a validated solution as JSON")

    check = commands.add_parser("validate", help="validate a solution JSON file independently")
    check.add_argument("path", type=Path)

    doctor = commands.add_parser("doctor", help="check the environment, solvers and licenses")
    doctor.add_argument("--cpoptimizer")

    batch = commands.add_parser("benchmark", help="run a serial, time-limited experiment")
    batch.add_argument("--config", type=Path, default=Path("config/benchmark.json"))
    batch.add_argument("--output", type=Path, default=Path("results"))
    batch.add_argument("--cpoptimizer")

    analyze = commands.add_parser("analyze", help="summarize CSV/JSON and generate figures")
    analyze.add_argument("--results", type=Path, default=Path("results"))
    analyze.add_argument("--report-dir", type=Path, default=Path("report"))
    return cli


def main() -> int:
    cli = parser()
    args = cli.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr)
    try:
        if args.command == "solve":
            instance = Instance(args.g, args.p, args.w)
            run = Run(args.method, args.solver, args.size, args.amo, args.pairs, not args.no_symmetry,
                      args.seed, args.timeout, args.model_timeout, args.cpoptimizer)
            result = solve(instance, run)
            if args.output and result["status"] == "SAT":
                write_json(args.output, {"instance": asdict(instance), "schedule": result["schedule"]})
            print(json.dumps(result, indent=2))
            return 0 if result["status"] in ("SAT", "UNSAT") else 2
        if args.command == "validate":
            solution = json.loads(args.path.read_text(encoding="utf-8"))
            error = validate(Instance(**solution["instance"]), solution["schedule"])
            print(json.dumps({"valid": error is None, "error": error}, ensure_ascii=False))
            return int(error is not None)
        if args.command == "doctor":
            info = environment()
            info["licenses"] = {method: bounded_probe(method, args.cpoptimizer) for method in COMMERCIAL}
            info["solver_checks"] = {
                solver: solve(Instance(2, 2, 2), Run(solver=solver))["status"] for solver in SAT_SOLVERS
            }
            info["solver_checks"]["cp-sat"] = solve(Instance(2, 2, 2), Run(method="cp-sat"))["status"]
            print(json.dumps(info, indent=2))
            statuses = [item["status"] for item in info["licenses"].values()]
            return 0 if all(s == "OK" for s in statuses) and all(
                s == "SAT" for s in info["solver_checks"].values()
            ) else 2
        if args.command == "benchmark":
            return 0 if benchmark(args.config, args.output, args.cpoptimizer) else 2
        from .analysis import analyze

        analyze(args.results, args.report_dir)
        return 0
    except (ValueError, OSError, KeyError, TypeError, ImportError) as error:
        cli.exit(2, f"error: {error}\n")
    return 2
