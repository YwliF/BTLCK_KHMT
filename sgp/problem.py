from dataclasses import dataclass
from itertools import combinations
from typing import Iterator, TypeAlias

Schedule: TypeAlias = list[list[list[int]]]


@dataclass(frozen=True)
class Instance:
    g: int
    p: int
    w: int

    def __post_init__(self) -> None:
        if any(type(value) is not int or value < 1 for value in (self.g, self.p, self.w)):
            raise ValueError("g, p and w must be positive integers")

    @property
    def n(self) -> int:
        return self.g * self.p

    @property
    def name(self) -> str:
        return f"{self.g}-{self.p}-{self.w}"

    def fixed_assignments(self) -> Iterator[tuple[int, int, int]]:
        """SB1 and SB2, in (week, player, group) order with zero-based indices."""
        for player in range(self.n):
            yield 0, player, player // self.p
        for week in range(1, self.w):
            for player in range(min(self.g, self.p)):
                yield week, player, player

    def decode(self, group_of: list[list[int]]) -> Schedule:
        schedule = [[[] for _ in range(self.g)] for _ in range(self.w)]
        for week, assignments in enumerate(group_of):
            for player, group in enumerate(assignments):
                if type(group) is not int or not 0 <= group < self.g:
                    raise ValueError("assignment contains an invalid group")
                schedule[week][group].append(player)
        return schedule


def validate(instance: Instance, schedule: object) -> str | None:
    """Return the first validation error, or None for a valid schedule."""
    if not isinstance(schedule, list) or len(schedule) != instance.w:
        return f"expected {instance.w} weeks"
    players = set(range(instance.n))
    met: dict[tuple[int, int], int] = {}
    for week_number, week in enumerate(schedule, 1):
        if not isinstance(week, list) or len(week) != instance.g:
            return f"week {week_number}: expected {instance.g} groups"
        seen: set[int] = set()
        for group_number, group in enumerate(week, 1):
            if not isinstance(group, list) or len(group) != instance.p:
                return f"week {week_number}, group {group_number}: expected {instance.p} players"
            for player in group:
                if type(player) is not int or player not in players:
                    return f"week {week_number}: invalid player {player!r}"
                if player in seen:
                    return f"week {week_number}: duplicate player {player}"
                seen.add(player)
            for pair in combinations(sorted(group), 2):
                if pair in met:
                    return f"pair {pair} meets in weeks {met[pair]} and {week_number}"
                met[pair] = week_number
        if seen != players:
            return f"week {week_number}: incomplete roster"
    return None
