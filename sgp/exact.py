from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from itertools import combinations
from math import comb
from time import perf_counter
from typing import Any, Callable, Iterator

from .problem import Instance, Schedule

EXACT = ("gurobi", "cplex-mip", "cplex-cp", "cp-sat")
Stats = dict[str, Any]
Checkpoint = Callable[[Stats], None]


class BackendError(RuntimeError):
    def __init__(self, status: str, detail: str):
        super().__init__(detail)
        self.status = status


def require_linear_capacity(probe: Stats, variables: int, rows: int) -> None:
    limit = probe.get("linear_limit")
    if limit is not None and max(variables, rows) > limit:
        raise BackendError(
            "LICENSE_LIMIT", f"Model requires {variables} variables and {rows} rows; limit is {limit} each"
        )


def solver_error(backend: str, error: Exception) -> BackendError:
    code = getattr(error, "errno", None)
    if code is None and len(error.args) >= 3 and type(error.args[-1]) is int:
        code = error.args[-1]
    message = str(error).lower()
    if code in (1016, 10010) or "problem size limit exceeded" in message:
        status = "LICENSE_LIMIT"
    else:
        status = "ERROR"
    suffix = f" (code {code})" if type(code) is int else ""
    return BackendError(status, f"{backend}: {type(error).__name__}{suffix}")


def probe_license(backend: str, executable: str | None = None) -> Stats:
    """Run a tiny model and retain only allowlisted metadata."""
    captured = StringIO()
    with redirect_stdout(captured), redirect_stderr(captured):
        try:
            if backend == "gurobi":
                import gurobipy as gp

                with gp.Env() as env, gp.Model(env=env) as model:
                    model.Params.OutputFlag = 0
                    model.Params.TimeLimit = 3
                    x = model.addVar(vtype=gp.GRB.BINARY)
                    model.addConstr(x == 1)
                    model.optimize()
                    assert model.SolCount and x.X > 0.5
                banner = captured.getvalue().lower()
                if "restricted license" in banner or "size-limited license" in banner:
                    license_type, limit = "Restricted", 2000
                elif "academic" in banner:
                    license_type, limit = "Academic", None
                else:
                    license_type, limit = "Unclassified (conservative bound)", 2000
                return {"status": "OK", "version": ".".join(map(str, gp.gurobi.version())),
                        "license_type": license_type, "linear_limit": limit}

            if backend == "cplex-mip":
                import cplex

                with cplex.Cplex() as model:
                    silence_cplex(model)
                    model.parameters.timelimit.set(3)
                    model.variables.add(lb=[1.0], ub=[1.0], types="B")
                    model.solve()
                    assert model.solution.is_primal_feasible()
                    return {"status": "OK", "version": model.get_version(),
                            "license_type": "Unclassified (Community bound applied)",
                            "linear_limit": 1000}

            if backend == "cplex-cp":
                from docplex.cp.model import CpoModel
                from docplex.cp.solver.solver import CpoSolver

                model = CpoModel()
                x = model.binary_var()
                model.add(x == 1)
                options = cp_options(3, 0, executable)
                with CpoSolver(model, **options) as solver:
                    version = solver.agent.version_info
                    result = solver.solve()
                    assert result.is_solution() and result[x] == 1
                community = version.get("CommunityEdition")
                return {"status": "OK", "version": version.get("SolverVersion"),
                        "license_type": "Community" if community is True else
                        "Non-Community (edition subtype undisclosed)" if community is False else
                        "Unclassified (Community bound applied)",
                        "search_bits_limit": None if community is False else 1000}
        except Exception as error:
            safe_error = solver_error(backend, error)
            return {"status": safe_error.status, "detail": str(safe_error)}
    raise ValueError(f"no license probe for {backend}")


def silence_cplex(model: Any) -> None:
    model.set_log_stream(None)
    model.set_error_stream(None)
    model.set_warning_stream(None)
    model.set_results_stream(None)


def linear_shape(instance: Instance, symmetry: bool) -> tuple[int, int]:
    g, w, n = instance.g, instance.w, instance.n
    pair_count = comb(n, 2) if instance.p > 1 and w > 1 else 0
    fixed = n + (w - 1) * min(g, instance.p) if symmetry else 0
    return w * n * g + w * pair_count, w * (n + g) + pair_count * (w * g + 1) + fixed


def linear_rows(instance: Instance, symmetry: bool) -> Iterator[tuple[list[int], list[float], str, int]]:
    g, p, w, n = instance.g, instance.p, instance.w, instance.n
    x = [[[((t * n + i) * g + k) for k in range(g)] for i in range(n)] for t in range(w)]
    for week in x:
        for groups in week:
            yield groups, [1.0] * g, "E", 1
        for k in range(g):
            yield [groups[k] for groups in week], [1.0] * n, "E", p

    if p > 1 and w > 1:
        for index, (a, b) in enumerate(combinations(range(n), 2)):
            first = w * n * g + index * w
            for t, week in enumerate(x):
                for k in range(g):
                    yield [week[a][k], week[b][k], first + t], [1.0, 1.0, -1.0], "L", 1
            yield list(range(first, first + w)), [1.0] * w, "L", 1
    if symmetry:
        for t, i, k in instance.fixed_assignments():
            yield [x[t][i][k]], [1.0], "E", 1


def decode_linear(instance: Instance, values: list[float]) -> Schedule:
    schedule: Schedule = []
    for t in range(instance.w):
        schedule.append([
            [i for i in range(instance.n) if values[(t * instance.n + i) * instance.g + k] > 0.5]
            for k in range(instance.g)
        ])
    return schedule


def run_mip(
    backend: str, instance: Instance, seconds: float, seed: int, symmetry: bool,
    checkpoint: Checkpoint, license_info: Stats,
) -> tuple[str, Schedule | None, Stats]:
    start = perf_counter()
    count, rows = linear_shape(instance, symmetry)
    require_linear_capacity(license_info, count, rows)
    checkpoint({"model_variables": count, "model_constraints": rows})
    values: list[float] | None = None

    if backend == "gurobi":
        import gurobipy as gp

        with gp.Env(empty=True) as env:
            env.setParam("OutputFlag", 0)
            env.start()
            with gp.Model(env=env) as model:
                model.Params.Threads = 1
                model.Params.Seed = seed
                model.Params.TimeLimit = seconds
                variables = model.addVars(count, vtype=gp.GRB.BINARY)
                for indices, coeffs, sense, rhs in linear_rows(instance, symmetry):
                    expr = gp.LinExpr(coeffs, [variables[j] for j in indices])
                    model.addLConstr(expr, gp.GRB.EQUAL if sense == "E" else gp.GRB.LESS_EQUAL, rhs)
                model.update()
                checkpoint({"model_seconds": perf_counter() - start})
                solve_start = perf_counter()
                model.optimize()
                elapsed = perf_counter() - solve_start
                if model.SolCount:
                    status = "SAT"
                    values = model.getAttr("X", [variables[j] for j in range(instance.w * instance.n * instance.g)])
                else:
                    status = {gp.GRB.INFEASIBLE: "UNSAT", gp.GRB.TIME_LIMIT: "TIMEOUT"}.get(
                        model.Status, "UNKNOWN"
                    )
                stats = {"native_status": model.Status, "nodes": model.NodeCount, "solve_seconds": elapsed}
    else:
        import cplex

        with cplex.Cplex() as model:
            silence_cplex(model)
            model.parameters.threads.set(1)
            model.parameters.randomseed.set(seed)
            model.parameters.timelimit.set(seconds)
            model.variables.add(ub=[1.0] * count, types="B" * count)
            indices, coeffs, senses, rhs = zip(*linear_rows(instance, symmetry))
            model.linear_constraints.add(
                lin_expr=[cplex.SparsePair(ind=list(i), val=list(c)) for i, c in zip(indices, coeffs)],
                senses="".join(senses), rhs=list(rhs),
            )
            checkpoint({"model_seconds": perf_counter() - start})
            solve_start = perf_counter()
            model.solve()
            elapsed = perf_counter() - solve_start
            native = model.solution.get_status()
            name = model.solution.get_status_string(native).lower()
            if model.solution.is_primal_feasible():
                status = "SAT"
                values = model.solution.get_values(0, instance.w * instance.n * instance.g - 1)
            elif native == model.solution.status.MIP_infeasible:
                status = "UNSAT"
            else:
                status = "TIMEOUT" if "time limit" in name else "UNKNOWN"
            stats = {"native_status": native, "nodes": model.solution.progress.get_num_nodes_processed(),
                     "solve_seconds": elapsed}
    return status, decode_linear(instance, values) if values is not None else None, stats


def cp_options(seconds: float, seed: int, executable: str | None) -> Stats:
    options = {"agent": "local", "Workers": 1, "RandomSeed": seed, "TimeLimit": seconds,
               "LogVerbosity": "Quiet"}
    if executable:
        options["execfile"] = executable
    return options


def run_cplex_cp(
    instance: Instance, seconds: float, seed: int, symmetry: bool, checkpoint: Checkpoint,
    license_info: Stats, executable: str | None,
) -> tuple[str, Schedule | None, Stats]:
    from docplex.cp.model import CpoModel
    from docplex.cp.solver.solver import CpoSolver

    start = perf_counter()
    g, p, w, n = instance.g, instance.p, instance.w, instance.n
    bound = license_info.get("search_bits_limit")
    if bound is not None and n * w * (g - 1).bit_length() > bound:
        raise BackendError("LICENSE_LIMIT", f"Conservative search-space bound exceeds {bound} bits")
    model = CpoModel()
    group = [model.integer_var_list(n, min=0, max=g - 1, name=f"group_{t}") for t in range(w)]
    constraints = 0
    for week in group:
        for k in range(g):
            model.add(model.count(week, k) == p)
            constraints += 1
    if p > 1 and w > 1:
        for a, b in combinations(range(n), 2):
            model.add(model.sum(week[a] == week[b] for week in group) <= 1)
            constraints += 1
    if symmetry:
        for t, i, k in instance.fixed_assignments():
            model.add(group[t][i] == k)
            constraints += 1
    with CpoSolver(model, **cp_options(seconds, seed, executable)) as solver:
        checkpoint({"model_seconds": perf_counter() - start, "model_variables": n * w,
                    "model_constraints": constraints})
        solve_start = perf_counter()
        result = solver.solve()
        elapsed = perf_counter() - solve_start
    native = result.get_solve_status()
    schedule = None
    if result.is_solution():
        status = "SAT"
        schedule = instance.decode([[result[var] for var in week] for week in group])
    elif native == "Infeasible":
        status = "UNSAT"
    elif result.get_stop_cause() == "SearchStoppedByLimit":
        status = "TIMEOUT"
    else:
        status = "UNKNOWN"
    return status, schedule, {"native_status": native, "solve_seconds": elapsed,
                              "search_stop_cause": result.get_stop_cause()}


def run_cp_sat(
    instance: Instance, seconds: float, seed: int, symmetry: bool, checkpoint: Checkpoint,
) -> tuple[str, Schedule | None, Stats]:
    from ortools.sat.python import cp_model

    start = perf_counter()
    g, p, w, n = instance.g, instance.p, instance.w, instance.n
    model = cp_model.CpModel()
    group = [[model.new_int_var(0, g - 1, f"group_{t}_{i}") for i in range(n)] for t in range(w)]
    for t, week in enumerate(group):
        membership = [[model.new_bool_var(f"x_{t}_{i}_{k}") for k in range(g)] for i in range(n)]
        for i in range(n):
            model.add_map_domain(week[i], membership[i])
        for k in range(g):
            model.add(sum(membership[i][k] for i in range(n)) == p)
    if p > 1 and w > 1:
        for a, b in combinations(range(n), 2):
            meetings = []
            for t, week in enumerate(group):
                meet = model.new_bool_var(f"meet_{t}_{a}_{b}")
                model.add(week[a] != week[b]).only_enforce_if(~meet)
                meetings.append(meet)
            model.add_at_most_one(meetings)
    if symmetry:
        for t, i, k in instance.fixed_assignments():
            model.add(group[t][i] == k)
    checkpoint({"model_seconds": perf_counter() - start, "model_variables": len(model.proto.variables),
                "model_constraints": len(model.proto.constraints)})
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = seed
    solver.parameters.max_time_in_seconds = seconds
    solve_start = perf_counter()
    native = solver.solve(model)
    elapsed = perf_counter() - solve_start
    schedule = None
    if native in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        status = "SAT"
        schedule = instance.decode([[solver.value(var) for var in week] for week in group])
    elif native == cp_model.INFEASIBLE:
        status = "UNSAT"
    elif native == cp_model.MODEL_INVALID:
        status = "ERROR"
    else:
        status = "TIMEOUT" if solver.wall_time >= seconds * 0.95 else "UNKNOWN"
    return status, schedule, {"native_status": solver.status_name(native), "solve_seconds": elapsed,
                              "branches": solver.num_branches, "conflicts": solver.num_conflicts}
