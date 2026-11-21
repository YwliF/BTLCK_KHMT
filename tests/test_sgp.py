import importlib.util
import json
import os
import subprocess
import sys
from itertools import product
from pathlib import Path
from shutil import which

import pytest
from pysat.formula import IDPool
from pysat.solvers import Solver

from sgp.benchmark import matrix
from sgp.exact import BackendError, linear_rows, linear_shape, require_linear_capacity
from sgp.problem import Instance, validate
from sgp.runner import Run, solve
from sgp.sat import AMO_ENCODINGS, SIZE_ENCODINGS, at_most_one, build_cnf, decode_sat, nsc_exact


def test_nsc_projects_to_exact_cardinality():
    for n in range(8):
        lits = list(range(1, n + 1))
        for k in range(-1, n + 2):
            with Solver(bootstrap_with=nsc_exact(lits, k, IDPool(start_from=n + 1))) as solver:
                for values in product((False, True), repeat=n):
                    assumptions = [lit if value else -lit for lit, value in zip(lits, values)]
                    assert solver.solve(assumptions=assumptions) == (sum(values) == k), (n, k, values)


@pytest.mark.parametrize("encoding", AMO_ENCODINGS)
def test_amo_respects_all_assignments(encoding):
    for n in range(1, 10):
        lits = list(range(1, n + 1))
        with Solver(bootstrap_with=at_most_one(lits, encoding, IDPool(start_from=n + 1))) as solver:
            for values in product((False, True), repeat=n):
                assumptions = [lit if value else -lit for lit, value in zip(lits, values)]
                assert solver.solve(assumptions=assumptions) == (sum(values) <= 1)


@pytest.mark.parametrize(
    ("triplet", "expected"),
    [((1, 1, 3), True), ((1, 3, 1), True), ((1, 3, 2), False),
     ((3, 1, 4), True), ((2, 2, 3), True), ((2, 2, 4), False),
     ((2, 3, 2), False), ((3, 3, 4), True)],
)
def test_full_cnf(triplet, expected):
    instance = Instance(*triplet)
    for size, pairs, symmetry in product(SIZE_ENCODINGS, ("direct", "meet"), (False, True)):
        cnf = build_cnf(instance, size=size, pairs=pairs, symmetry=symmetry)
        with Solver(bootstrap_with=cnf.clauses) as solver:
            assert solver.solve() is expected
            if expected:
                assert validate(instance, decode_sat(instance, solver.get_model())) is None


@pytest.mark.parametrize(
    "bad",
    [[], [[[0, 1], [2, 3]]], [[[0], [1, 2, 3]]] * 2, [[[0, 0], [2, 3]]] * 2,
     [[[False, 1], [2, 3]]] * 2, [[[0, 1], [2, 4]]] * 2, [[[0, 1], [2, 3]]] * 2,
     [[[0, 1, 2, 3]]] * 2, None],
)
def test_bad_schedules_are_rejected(bad):
    assert validate(Instance(2, 2, 2), bad) is not None


def test_linear_counts_and_license_limit():
    for instance, symmetry in product((Instance(3, 1, 4), Instance(2, 2, 3), Instance(2, 3, 1)), (False, True)):
        count, rows = linear_shape(instance, symmetry)
        constraints = list(linear_rows(instance, symmetry))
        assert rows == len(constraints)
        assert max(max(indices) for indices, _, _, _ in constraints) + 1 == count
    with pytest.raises(BackendError) as error:
        require_linear_capacity({"linear_limit": 1000}, 999, 1001)
    assert error.value.status == "LICENSE_LIMIT"


@pytest.mark.parametrize(
    ("method", "package"),
    [("sat", "pysat"), ("cplex-mip", "cplex"), ("cplex-cp", "docplex"),
     ("gurobi", "gurobipy"), ("cp-sat", "ortools")],
)
def test_backends_on_feasible_and_infeasible(method, package):
    if importlib.util.find_spec(package) is None:
        pytest.skip(f"{package} is not installed")
    if method == "gurobi" and os.getenv("SGP_TEST_GUROBI") != "1":
        pytest.skip("Set SGP_TEST_GUROBI=1 to test with the configured Gurobi license")
    if method == "cplex-cp" and which("cpoptimizer") is None:
        pytest.skip("CP Optimizer executable is not installed on PATH")
    run = Run(method=method)
    yes = solve(Instance(3, 3, 4), run)
    no = solve(Instance(2, 2, 4), run)
    assert (yes["status"], yes["validated"]) == ("SAT", True), yes
    assert (no["status"], no["validated"]) == ("UNSAT", None), no


def test_watchdog_model_timeout():
    result = solve(Instance(3, 3, 4), Run(model_timeout=0.000001))
    assert (result["status"], result["timeout_phase"]) == ("TIMEOUT", "model")


def test_watchdog_solve_timeout():
    result = solve(Instance(5, 3, 6), Run(timeout=0.000001))
    assert (result["status"], result["timeout_phase"]) == ("TIMEOUT", "solve")
    assert result["cnf_clauses"] > 0


def test_cli_round_trip(tmp_path):
    output = tmp_path / "schedule.json"
    command = [sys.executable, "-m", "sgp"]
    result = subprocess.run([*command, "solve", "2", "2", "3", "--output", str(output)],
                            capture_output=True, text=True, check=True)
    assert json.loads(result.stdout)["status"] == "SAT"
    validated = subprocess.run([*command, "validate", str(output)], capture_output=True, text=True, check=True)
    assert json.loads(validated.stdout) == {"valid": True, "error": None}


def test_reproducible_matrix():
    config = json.loads(Path("config/benchmark.json").read_text(encoding="utf-8"))
    planned = matrix(config, None)
    assert {run.method for _, _, run in planned} == {"sat", "gurobi", "cplex-mip", "cplex-cp", "cp-sat"}
    assert {run.seed for _, _, run in planned if run.supports_seed} == {11, 29}
    assert all(run.seed == 11 for _, _, run in planned if not run.supports_seed)
