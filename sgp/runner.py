import multiprocessing as mp
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import asdict, dataclass
from io import StringIO
from math import isfinite
from multiprocessing.connection import Connection
from time import perf_counter

import psutil

from .exact import (
    EXACT, BackendError, Stats, probe_license, run_cp_sat, run_cplex_cp, run_mip, solver_error,
)
from .problem import Instance, validate

SAT_SOLVERS = ("g3", "cadical195", "m22")
METHODS = ("sat", *EXACT)
COMMERCIAL = ("gurobi", "cplex-mip", "cplex-cp")


@dataclass(frozen=True)
class Run:
    method: str = "sat"
    solver: str = "g3"
    size: str = "nsc"
    amo: str = "pairwise"
    pairs: str = "direct"
    symmetry: bool = True
    seed: int = 1
    timeout: float = 5.0
    model_timeout: float = 15.0
    cpoptimizer: str | None = None

    def __post_init__(self) -> None:
        if self.method not in METHODS:
            raise ValueError("unknown method")
        if self.method == "sat":
            from .sat import AMO_ENCODINGS, PAIR_ENCODINGS, SIZE_ENCODINGS

            if self.solver not in SAT_SOLVERS or self.size not in SIZE_ENCODINGS:
                raise ValueError("unknown SAT solver or group-size encoding")
            if self.amo not in AMO_ENCODINGS or self.pairs not in PAIR_ENCODINGS:
                raise ValueError("unknown AMO or meeting encoding")
        if type(self.seed) is not int or not 0 <= self.seed <= 2_000_000_000:
            raise ValueError("seed must be an integer from 0 to 2000000000")
        if any(not isfinite(value) or value <= 0 for value in (self.timeout, self.model_timeout)):
            raise ValueError("time limits must be positive and finite")

    @property
    def supports_seed(self) -> bool:
        return self.method != "sat" or self.solver == "cadical195"

    @property
    def label(self) -> str:
        if self.method != "sat":
            return self.method
        return f"{self.solver}/{self.size}/{self.amo}/{self.pairs}"


def run_sat(instance: Instance, run: Run, connection: Connection) -> tuple[str, object, Stats]:
    from pysat.solvers import Solver

    from .sat import build_cnf, decode_sat

    start = perf_counter()
    cnf = build_cnf(instance, run.size, run.amo, run.pairs, run.symmetry)
    counts = {"cnf_variables": cnf.nv, "cnf_clauses": len(cnf.clauses)}
    connection.send(("metrics", counts))
    with Solver(name=run.solver, bootstrap_with=cnf.clauses) as solver:
        del cnf
        if run.solver == "cadical195":
            solver.configure({"seed": run.seed})
        connection.send(("solve", {"model_seconds": perf_counter() - start}))
        solve_start = perf_counter()
        answer = solver.solve()
        elapsed = perf_counter() - solve_start
        schedule = decode_sat(instance, solver.get_model()) if answer is True else None
        native = {"solve_seconds": elapsed, "native_status": str(answer)}
        native.update(solver.accum_stats())
    status = {True: "SAT", False: "UNSAT", None: "UNKNOWN"}[answer]
    return status, schedule, native


def worker(connection: Connection, instance: Instance, run: Run, license_info: Stats) -> None:
    def checkpoint(stats: Stats) -> None:
        connection.send(("solve" if "model_seconds" in stats else "metrics", stats))

    with connection, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
        try:
            if run.method in COMMERCIAL and license_info["status"] != "OK":
                raise BackendError(license_info["status"], license_info["detail"])
            if run.method == "sat":
                status, schedule, stats = run_sat(instance, run, connection)
            elif run.method in ("gurobi", "cplex-mip"):
                status, schedule, stats = run_mip(
                    run.method, instance, run.timeout, run.seed, run.symmetry, checkpoint, license_info,
                )
            elif run.method == "cplex-cp":
                status, schedule, stats = run_cplex_cp(
                    instance, run.timeout, run.seed, run.symmetry, checkpoint, license_info, run.cpoptimizer,
                )
            else:
                status, schedule, stats = run_cp_sat(
                    instance, run.timeout, run.seed, run.symmetry, checkpoint,
                )
            if status == "SAT":
                stats["validation_error"] = validate(instance, schedule)
                stats["validated"] = stats["validation_error"] is None
                if not stats["validated"]:
                    status = "INVALID"
            connection.send(("done", {**stats, "status": status, "schedule": schedule}))
        except Exception as error:
            failure = error if isinstance(error, BackendError) else solver_error(run.method, error)
            connection.send(("done", {"status": failure.status, "detail": str(failure)}))


def sampled_memory(process: psutil.Process) -> tuple[int, list[psutil.Process]]:
    try:
        children = process.children(recursive=True)
    except psutil.Error:
        return 0, []
    rss = 0
    for item in (process, *children):
        try:
            rss += item.memory_info().rss
        except psutil.Error:
            continue
    return rss, children


def terminate(process: mp.Process, descendants: list[psutil.Process]) -> None:
    if process.is_alive():
        process.kill()
    for child in reversed(descendants):
        try:
            child.kill()
        except psutil.Error:
            continue
    process.join()


def probe_worker(connection: Connection, backend: str, executable: str | None) -> None:
    with connection:
        connection.send(probe_license(backend, executable))


def bounded_probe(backend: str, executable: str | None = None) -> Stats:
    context = mp.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(target=probe_worker, args=(sender, backend, executable))
    with receiver, sender:
        process.start()
        sender.close()
        try:
            if receiver.poll(20):
                return receiver.recv()
            return {"status": "ERROR", "detail": f"{backend}: license probe timed out"}
        except EOFError:
            return {"status": "ERROR", "detail": f"{backend}: license probe exited prematurely"}
        finally:
            _, descendants = sampled_memory(psutil.Process(process.pid)) if process.is_alive() else (0, [])
            process.join(0.2)
            terminate(process, descendants if process.is_alive() else [])
            process.close()


def solve(instance: Instance, run: Run, license_info: Stats | None = None) -> Stats:
    license_info = license_info or (bounded_probe(run.method, run.cpoptimizer) if run.method in COMMERCIAL else {})
    context = mp.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    proc = context.Process(target=worker, args=(sender, instance, run, license_info))
    data: Stats = {**asdict(instance), "n": instance.n, "instance": instance.name,
                   "config": run.label, "method": run.method,
                   "solver": run.solver if run.method == "sat" else run.method,
                   "size": run.size if run.method == "sat" else None,
                   "amo": run.amo if run.method == "sat" else None,
                   "pairs": run.pairs if run.method == "sat" else None,
                   "symmetry": run.symmetry, "seed": run.seed if run.supports_seed else None,
                   "timeout": run.timeout, "model_timeout": run.model_timeout,
                   "validated": None, "license": license_info or None}
    start = perf_counter()
    solve_started = None
    peak = 0
    known_children: dict[int, psutil.Process] = {}
    with receiver, sender:
        proc.start()
        sender.close()
        monitor = psutil.Process(proc.pid)
        try:
            while "status" not in data:
                rss, children = sampled_memory(monitor)
                peak = max(peak, rss)
                known_children.update((child.pid, child) for child in children)
                deadline = (start + run.model_timeout if solve_started is None else
                            solve_started + run.timeout + (0.25 if run.method != "sat" else 0.0))
                remaining = deadline - perf_counter()
                if receiver.poll(max(0.0, min(0.025, remaining))):
                    kind, stats = receiver.recv()
                    data.update(stats)
                    if kind == "solve":
                        solve_started = perf_counter()
                elif remaining <= 0:
                    data["status"] = "TIMEOUT"
                    data["timeout_phase"] = "model" if solve_started is None else "solve"
                    if solve_started is not None:
                        data["solve_seconds"] = run.timeout
        except EOFError:
            data.update(status="ERROR", detail="solver worker exited before sending a result")
        finally:
            if data.get("status") != "TIMEOUT" or "timeout_phase" not in data:
                proc.join(0.2)
            terminate(proc, list(known_children.values()) if proc.is_alive() else [])
            data["worker_exit_code"] = proc.exitcode
            proc.close()
    data["total_seconds"] = perf_counter() - start
    data["peak_rss_bytes"] = peak or None
    return data
