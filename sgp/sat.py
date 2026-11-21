from itertools import combinations, product
from math import isqrt

from pysat.card import CardEnc, EncType
from pysat.formula import CNF, IDPool

from .problem import Instance, Schedule

CARDINALITY = {
    "sequential": EncType.seqcounter,
    "cardnet": EncType.cardnetwrk,
    "totalizer": EncType.totalizer,
}
SIZE_ENCODINGS = ("nsc", *CARDINALITY)
AMO_ENCODINGS = ("pairwise", "sequential", "binary", "commander", "product")
PAIR_ENCODINGS = ("direct", "meet")


def nsc_exact(lits: list[int], bound: int, pool: IDPool) -> list[list[int]]:
    """Prefix thresholds from NSE (2)–(9), with explicit boundary values."""
    n = len(lits)
    if not 0 <= bound <= n:
        return [[]]
    if bound in (0, n):
        return [[literal if bound else -literal] for literal in lits]

    clauses: list[list[int]] = []
    previous: list[int] = []
    for literal in lits[:-1]:
        current = [pool.id() for _ in range(min(len(previous) + 1, bound))]
        for offset, threshold in enumerate(current):
            if offset < len(previous):
                carry = previous[offset]
                clauses.extend(([-carry, threshold], [literal, carry, -threshold]))
            if offset == 0:
                clauses.append([-literal, threshold])
            else:
                lower = previous[offset - 1]
                clauses.extend(([-literal, -lower, threshold], [lower, -threshold]))
            if offset == len(previous):
                clauses.append([literal, -threshold])
        if len(previous) == bound:
            clauses.append([-literal, -previous[-1]])
        previous = current

    last = lits[-1]
    clauses.extend(([previous[-1], last], [-last, -previous[-1]]))
    if bound > 1:
        clauses.append([previous[-1], previous[-2]])
    return clauses


def at_most_one(lits: list[int], encoding: str, pool: IDPool) -> list[list[int]]:
    if len(lits) <= 1:
        return []
    if encoding == "pairwise":
        return [[-a, -b] for a, b in combinations(lits, 2)]
    if encoding == "sequential":
        return CardEnc.atmost(lits, 1, vpool=pool, encoding=EncType.seqcounter).clauses
    if encoding == "binary":
        bits = [pool.id() for _ in range((len(lits) - 1).bit_length())]
        return [
            [-literal, bit if index & (1 << place) else -bit]
            for index, literal in enumerate(lits)
            for place, bit in enumerate(bits)
        ]
    if encoding == "commander":
        if len(lits) <= 3:
            return at_most_one(lits, "pairwise", pool)
        clauses = []
        leaders = []
        for start in range(0, len(lits), 3):
            block = lits[start:start + 3]
            leader = pool.id()
            leaders.append(leader)
            clauses.extend(at_most_one(block, "pairwise", pool))
            clauses.extend([-literal, leader] for literal in block)
        return clauses + at_most_one(leaders, "commander", pool)
    if encoding == "product":
        width = isqrt(len(lits) - 1) + 1
        rows = [pool.id() for _ in range((len(lits) + width - 1) // width)]
        columns = [pool.id() for _ in range(width)]
        clauses = at_most_one(rows, "pairwise", pool) + at_most_one(columns, "pairwise", pool)
        for index, literal in enumerate(lits):
            row, column = divmod(index, width)
            clauses.extend(([-literal, rows[row]], [-literal, columns[column]]))
        return clauses
    raise ValueError(f"unknown AMO encoding: {encoding}")


def assignment_id(instance: Instance, week: int, player: int, group: int) -> int:
    return (week * instance.n + player) * instance.g + group + 1


def build_cnf(
    instance: Instance, size: str = "nsc", amo: str = "pairwise",
    pairs: str = "direct", symmetry: bool = True,
) -> CNF:
    g, p, w, n = instance.g, instance.p, instance.w, instance.n
    pool = IDPool(start_from=w * n * g + 1)
    cnf = CNF()
    x = [[[assignment_id(instance, t, i, k) for k in range(g)]
          for i in range(n)] for t in range(w)]

    for week in x:
        for groups in week:
            cnf.append(groups)
            cnf.extend(at_most_one(groups, amo, pool))
        for group in range(g):
            members = [groups[group] for groups in week]
            if size == "nsc":
                cnf.extend(nsc_exact(members, p, pool))
            else:
                cnf.extend(CardEnc.equals(members, p, vpool=pool, encoding=CARDINALITY[size]).clauses)

    if p > 1:
        for a, b in combinations(range(n), 2):
            if pairs == "direct":
                for first, second in combinations(x, 2):
                    for k, m in product(range(g), repeat=2):
                        cnf.append([-first[a][k], -first[b][k], -second[a][m], -second[b][m]])
            else:
                meetings = []
                for week in x:
                    meet = pool.id()
                    meetings.append(meet)
                    for k in range(g):
                        cnf.append([-week[a][k], -week[b][k], meet])
                cnf.extend(at_most_one(meetings, amo, pool))
    if symmetry:
        cnf.extend([x[t][i][k]] for t, i, k in instance.fixed_assignments())
    return cnf


def decode_sat(instance: Instance, model: list[int]) -> Schedule:
    positives = {literal for literal in model if literal > 0}
    schedule: Schedule = []
    for t in range(instance.w):
        schedule.append([
            [i for i in range(instance.n) if assignment_id(instance, t, i, k) in positives]
            for k in range(instance.g)
        ])
    return schedule
