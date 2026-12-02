"""Phase 2G-D: pure development-input generators, no oracle/candidate execution.

This module intentionally NEVER imports phase2f_oracles_v1, witness records,
existing seed_cases, execution harnesses, Docker, or LLM clients.

All generation is restricted to the registered bounded DEVELOPMENT domains.
The reference-random method is uniform over DECLARED grammar decisions, not
uniform over all possible valid arguments (notably planet strings).
"""
from __future__ import annotations

import copy
import random
import string
from typing import Any

TASKS = (
    "HumanEval/129", "HumanEval/69", "HumanEval/112", "HumanEval/90",
    "HumanEval/111", "HumanEval/74", "HumanEval/148", "HumanEval/150",
)
ALPHABET = string.ascii_letters + string.digits + " .,!?_-:;"
PLANETS = ("Mercury", "Venus", "Earth", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune")
# A finite, publicly declared support set for this baseline, NOT the full
# registered string domain and NOT a set of known fault witnesses.
PLANET_SAMPLING_OPTIONS = PLANETS + ("Pluto", "earth", "MERCURY", "")

BOUNDARY_CATEGORIES = {
    "HumanEval/129": ("revisit_required", "single_cell_path", "corner_minimum"),
    "HumanEval/69": ("multiple_qualifiers", "no_qualifier", "frequency_at_threshold"),
    "HumanEval/112": ("palindrome_after_deletion", "delete_all", "case_sensitive"),
    "HumanEval/90": ("duplicate_minimum", "all_equal", "negative_distinct"),
    "HumanEval/111": ("tied_maximum", "empty", "unique_maximum"),
    "HumanEval/74": ("equal_totals_distinct_lists", "empty_both", "different_totals"),
    "HumanEval/148": ("reversed_endpoints", "same_endpoint", "invalid_name"),
    "HumanEval/150": ("nonprime_zero_or_one", "perfect_square", "prime_and_distinct_branches"),
}


def is_valid(task: str, args: Any) -> bool:
    """Mirror the registered check_args bounded inputs; do not invoke oracles."""
    if task not in TASKS or not isinstance(args, list):
        return False
    if task == "HumanEval/129":
        if len(args) != 2:
            return False
        grid, k = args
        if not (isinstance(grid, list) and 2 <= len(grid) <= 4 and type(k) is int and 1 <= k <= 8):
            return False
        n = len(grid)
        if not all(isinstance(row, list) and len(row) == n for row in grid):
            return False
        items = [v for row in grid for v in row]
        return all(type(v) is int for v in items) and sorted(items) == list(range(1, n * n + 1))
    if task == "HumanEval/69":
        return (len(args) == 1 and isinstance(args[0], list) and
                1 <= len(args[0]) <= 60 and
                all(type(n) is int and 1 <= n <= 100 for n in args[0]))
    if task == "HumanEval/112":
        return (len(args) == 2 and all(isinstance(v, str) and len(v) <= 80 and
                all(c in ALPHABET for c in v) for v in args))
    if task == "HumanEval/90":
        return (len(args) == 1 and isinstance(args[0], list) and len(args[0]) <= 80 and
                all(type(n) is int and -100 <= n <= 100 for n in args[0]))
    if task == "HumanEval/111":
        if len(args) != 1 or not isinstance(args[0], str):
            return False
        s = args[0]
        return s == "" or (len(s.split(" ")) <= 80 and
                           all(len(t) == 1 and t in string.ascii_lowercase for t in s.split(" ")))
    if task == "HumanEval/74":
        return (len(args) == 2 and
                all(isinstance(ls, list) and len(ls) <= 20 and
                    all(isinstance(s, str) and len(s) <= 40 and
                        all(c in ALPHABET for c in s) for s in ls)
                    for ls in args))
    if task == "HumanEval/148":
        return len(args) == 2 and all(isinstance(v, str) and len(v) <= 30 for v in args)
    if task == "HumanEval/150":
        return (len(args) == 3 and all(type(v) is int for v in args) and
                0 <= args[0] <= 10000 and
                all(-1000 <= v <= 1000 for v in args[1:]))
    raise AssertionError("unreachable")


def _word(rng: random.Random, length: int, alphabet: str = ALPHABET) -> str:
    return "".join(rng.choice(alphabet) for _ in range(length))


def _grid(rng: random.Random, n: int):
    values = list(range(1, n * n + 1))
    rng.shuffle(values)
    return [values[i * n:(i + 1) * n] for i in range(n)]


def reference_random(task: str, rng: random.Random) -> list:
    """Sample one in-domain input by declared hierarchical grammar decisions.

    Uniformity is claimed ONLY per explicitly sampled choice, never over the
    entire registered domain, which includes an immense set of string inputs.
    """
    if task not in TASKS:
        raise KeyError(task)
    if task == "HumanEval/129":
        n = rng.randint(2, 4)
        args = [_grid(rng, n), rng.randint(1, 8)]
    elif task == "HumanEval/69":
        args = [[rng.randint(1, 100) for _ in range(rng.randint(1, 60))]]
    elif task == "HumanEval/112":
        args = [_word(rng, rng.randint(0, 80)), _word(rng, rng.randint(0, 80))]
    elif task == "HumanEval/90":
        args = [[rng.randint(-100, 100) for _ in range(rng.randint(0, 80))]]
    elif task == "HumanEval/111":
        args = [" ".join(rng.choice(string.ascii_lowercase)
                         for _ in range(rng.randint(0, 80)))]
    elif task == "HumanEval/74":
        def one_list():
            return [_word(rng, rng.randint(0, 40)) for _ in range(rng.randint(0, 20))]
        args = [one_list(), one_list()]
    elif task == "HumanEval/148":
        args = [rng.choice(PLANET_SAMPLING_OPTIONS), rng.choice(PLANET_SAMPLING_OPTIONS)]
    elif task == "HumanEval/150":
        args = [rng.randint(0, 10000), rng.randint(-1000, 1000), rng.randint(-1000, 1000)]
    else:
        raise AssertionError("unreachable")
    assert is_valid(task, args), f"reference_random invalid: {task}"
    return args


def _make_boundary(task: str, category: str, rng: random.Random) -> list:
    if task == "HumanEval/129":
        if category == "revisit_required":
            return [_grid(rng, 2), rng.randint(5, 8)]
        if category == "single_cell_path":
            return [_grid(rng, rng.randint(2, 4)), 1]
        if category == "corner_minimum":
            n = rng.randint(2, 4)
            grid = _grid(rng, n)
            r, c = next((r, c) for r in range(n) for c in range(n) if grid[r][c] == 1)
            cr, cc = rng.choice([(0, 0), (0, n-1), (n-1, 0), (n-1, n-1)])
            grid[r][c], grid[cr][cc] = grid[cr][cc], grid[r][c]
            return [grid, rng.randint(2, 8)]
    if task == "HumanEval/69":
        if category == "multiple_qualifiers":
            # Both 1 and 3 qualify. No predeclared exact witness is injected.
            values = [1] + [3] * 3
            rng.shuffle(values)
            return [values]
        if category == "no_qualifier":
            v = rng.randint(3, 100)
            return [[v, v]]
        if category == "frequency_at_threshold":
            v = rng.randint(2, 30)
            return [[v] * v]
    if task == "HumanEval/112":
        if category == "palindrome_after_deletion":
            half = _word(rng, rng.randint(1, 20))
            return [half + half[::-1], ""]
        if category == "delete_all":
            ch = rng.choice(ALPHABET)
            return [ch * rng.randint(1, 80), ch]
        if category == "case_sensitive":
            low = rng.choice(string.ascii_lowercase)
            return [low + low.upper() + low, low.upper()]
    if task == "HumanEval/90":
        if category == "duplicate_minimum":
            minimum = rng.randint(-100, 98)
            values = [minimum, minimum, rng.randint(minimum + 1, 100)]
            rng.shuffle(values)
            return [values]
        if category == "all_equal":
            return [[rng.randint(-100, 100)] * rng.randint(2, 80)]
        if category == "negative_distinct":
            return [[-rng.randint(2, 100), -1, 0]]
    if task == "HumanEval/111":
        if category == "tied_maximum":
            a, b = rng.sample(string.ascii_lowercase, 2)
            tokens = [a, a, b, b]
            rng.shuffle(tokens)
            return [" ".join(tokens)]
        if category == "empty":
            return [""]
        if category == "unique_maximum":
            a, b = rng.sample(string.ascii_lowercase, 2)
            tokens = [a] * rng.randint(3, 10) + [b]
            rng.shuffle(tokens)
            return [" ".join(tokens)]
    if task == "HumanEval/74":
        if category == "equal_totals_distinct_lists":
            a, b = rng.sample(ALPHABET, 2)
            length = rng.randint(1, 40)
            return [[a * length], [b * length]]
        if category == "empty_both":
            return [[], []]
        if category == "different_totals":
            a, b = rng.sample(ALPHABET, 2)
            return [[a * rng.randint(1, 10)], [b * rng.randint(11, 40)]]
    if task == "HumanEval/148":
        if category == "reversed_endpoints":
            far = rng.randint(1, 7)
            near = rng.randint(0, far - 1)
            return [PLANETS[far], PLANETS[near]]
        if category == "same_endpoint":
            planet = rng.choice(PLANETS)
            return [planet, planet]
        if category == "invalid_name":
            return [rng.choice(PLANETS), f"UnknownPlanet{rng.randint(0, 999999)}"]
    if task == "HumanEval/150":
        if category == "nonprime_zero_or_one":
            x = rng.randint(-1000, 999)
            return [rng.choice([0, 1]), x, x + 1]
        if category == "perfect_square":
            x = rng.randint(-1000, 999)
            return [rng.randint(2, 100) ** 2, x, x + 1]
        if category == "prime_and_distinct_branches":
            x = rng.randint(-1000, 999)
            return [rng.choice([2, 3, 5, 7, 11, 13, 17, 19, 23, 29]), x, x + 1]
    raise ValueError(f"Unknown boundary category: {task}/{category}")


def boundary_case(task: str, rng: random.Random, category: str | None = None) -> tuple[str, list]:
    if task not in BOUNDARY_CATEGORIES:
        raise KeyError(task)
    category = category or rng.choice(BOUNDARY_CATEGORIES[task])
    if category not in BOUNDARY_CATEGORIES[task]:
        raise ValueError(f"Unknown category: {category}")
    args = _make_boundary(task, category, rng)
    assert is_valid(task, args), f"Invalid boundary case: {task}/{category}"
    return category, args


def mutate_valid(task: str, args: list, rng: random.Random) -> list:
    """One type-aware validity-preserving mutation; deterministic for a given RNG.

    May yield the same value on rare proposals. The future search protocol
    must account for duplicates; this module does not evaluate candidates.
    """
    if not is_valid(task, args):
        raise ValueError(f"Cannot mutate invalid seed for {task}")
    result = copy.deepcopy(args)
    if task == "HumanEval/129":
        grid, k = result
        if rng.randrange(2):
            n = len(grid)
            a, b = rng.sample(range(n * n), 2)
            grid[a // n][a % n], grid[b // n][b % n] = grid[b // n][b % n], grid[a // n][a % n]
        else:
            result[1] = rng.randint(1, 8)
    elif task == "HumanEval/69":
        nums = result[0]
        action = rng.choice(["replace", "append", "remove"])
        if action == "append" and len(nums) < 60:
            nums.append(rng.randint(1, 100))
        elif action == "remove" and len(nums) > 1:
            nums.pop(rng.randrange(len(nums)))
        else:
            nums[rng.randrange(len(nums))] = rng.randint(1, 100)
    elif task == "HumanEval/112":
        index = rng.randrange(2)
        text = result[index]
        if not text:
            result[index] = rng.choice(ALPHABET)
        elif len(text) >= 80 or rng.randrange(2):
            pos = rng.randrange(len(text))
            result[index] = text[:pos] + rng.choice(ALPHABET) + text[pos + 1:]
        else:
            pos = rng.randint(0, len(text))
            result[index] = text[:pos] + rng.choice(ALPHABET) + text[pos:]
    elif task == "HumanEval/90":
        nums = result[0]
        if not nums or (len(nums) < 80 and rng.randrange(2)):
            nums.insert(rng.randint(0, len(nums)), rng.randint(-100, 100))
        else:
            nums[rng.randrange(len(nums))] = rng.randint(-100, 100)
    elif task == "HumanEval/111":
        tokens = result[0].split(" ") if result[0] else []
        if not tokens or (len(tokens) < 80 and rng.randrange(2)):
            tokens.insert(rng.randint(0, len(tokens)), rng.choice(string.ascii_lowercase))
        else:
            tokens[rng.randrange(len(tokens))] = rng.choice(string.ascii_lowercase)
        result[0] = " ".join(tokens)
    elif task == "HumanEval/74":
        which = rng.randrange(2)
        ls = result[which]
        if not ls or (len(ls) < 20 and rng.randrange(2)):
            ls.append(_word(rng, rng.randint(0, 40)))
        else:
            idx = rng.randrange(len(ls))
            ls[idx] = _word(rng, rng.randint(0, 40))
    elif task == "HumanEval/148":
        result[rng.randrange(2)] = rng.choice(PLANET_SAMPLING_OPTIONS)
    elif task == "HumanEval/150":
        pos = rng.randrange(3)
        if pos == 0:
            result[pos] = rng.randint(0, 10000)
        else:
            result[pos] = rng.randint(-1000, 1000)
    else:
        raise KeyError(task)
    assert is_valid(task, result), f"Invalid mutation: {task}"
    return result


def boundary_property(task: str, category: str, args: list) -> bool:
    """Check each proposed boundary label from input structure only."""
    if not is_valid(task, args):
        return False
    if task == "HumanEval/129":
        grid, k = args
        n = len(grid)
        if category == "revisit_required": return k > n*n
        if category == "single_cell_path": return k == 1
        if category == "corner_minimum": return grid[0][0] == 1 or grid[0][-1] == 1 or grid[-1][0] == 1 or grid[-1][-1] == 1
    if task == "HumanEval/69":
        from collections import Counter
        counts = Counter(args[0])
        qualifiers = [v for v, freq in counts.items() if freq >= v]
        if category == "multiple_qualifiers": return len(qualifiers) >= 2
        if category == "no_qualifier": return not qualifiers
        if category == "frequency_at_threshold": return any(freq == v for v, freq in counts.items())
    if task == "HumanEval/112":
        s, c = args
        reduced = "".join(ch for ch in s if ch not in c)
        if category == "palindrome_after_deletion": return bool(reduced) and reduced == reduced[::-1]
        if category == "delete_all": return bool(s) and reduced == ""
        if category == "case_sensitive": return len(s) >= 2 and any(ch.upper() in c for ch in s if ch.islower()) and bool(reduced)
    if task == "HumanEval/90":
        nums = args[0]
        if category == "duplicate_minimum": return len(set(nums)) >= 2 and nums.count(min(nums)) >= 2
        if category == "all_equal": return len(nums) >= 2 and len(set(nums)) == 1
        if category == "negative_distinct": return len(set(nums)) >= 2 and min(nums) < 0
    if task == "HumanEval/111":
        from collections import Counter
        s = args[0]
        counts = Counter(s.split(" ")) if s else Counter()
        if category == "tied_maximum": return len([v for v in counts.values() if v == max(counts.values())]) >= 2
        if category == "empty": return s == ""
        if category == "unique_maximum": return bool(counts) and list(counts.values()).count(max(counts.values())) == 1
    if task == "HumanEval/74":
        a, b = args
        sa, sb = sum(map(len, a)), sum(map(len, b))
        if category == "equal_totals_distinct_lists": return sa == sb and a != b
        if category == "empty_both": return not a and not b
        if category == "different_totals": return sa != sb
    if task == "HumanEval/148":
        a, b = args
        if category == "reversed_endpoints": return a in PLANETS and b in PLANETS and PLANETS.index(a) > PLANETS.index(b)
        if category == "same_endpoint": return a == b and a in PLANETS
        if category == "invalid_name": return a not in PLANETS or b not in PLANETS
    if task == "HumanEval/150":
        n, x, y = args
        if category == "nonprime_zero_or_one": return n in (0, 1) and x != y
        if category == "perfect_square": return n >= 4 and int(n**0.5)**2 == n and x != y
        if category == "prime_and_distinct_branches": return n in (2,3,5,7,11,13,17,19,23,29) and x != y
    raise ValueError(f"Unknown boundary property: {task}/{category}")
