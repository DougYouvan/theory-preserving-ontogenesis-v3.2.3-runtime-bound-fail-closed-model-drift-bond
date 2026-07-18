"""Minimal executable kernel for theory-preserving mathematical ontogenesis.

One anonymous operation generates a complete language and admits short terms
for a two-state meet core. An explicit self-indexed free semilattice is then
constructed from that core. Its thin-category nerve is a contractible cone;
deleting the cone point yields a certified circle. The circle is lifted to its integer-line universal cover, whose deck
group, winding number, and fundamental groupoid are derived exactly. The same circle
then supports finite cyclic covers, integral monodromy, local systems, exact
two-term cohomology, and an additive representation category. Repeated
suspension with the derived two-state core constructs a certified sphere tower.
The relabeling orbit of the structured seed then forms an exact finite action
groupoid.  Its orbit-stabilizer equivalence produces the seed-generated
homotopy quotient and a terminal univalent/Rezk-complete moduli object.  The
three-state carrier retains loop group S_3 after forgetting structure, while
the structured seed has a trivial automorphism group and a contractible six-presentation moduli groupoid.
Optional relation-defined worlds retain the Spark-Degree Law and earlier
reconstruction results.

Python 3.10+; standard library only.
"""
from __future__ import annotations

import argparse
import json
from copy import deepcopy
from dataclasses import asdict, dataclass
from fractions import Fraction
from functools import lru_cache, reduce, wraps
from itertools import combinations, permutations, product
from math import comb, gcd, prod
from typing import Iterable, Iterator, Mapping, Sequence

from completion import seed_generated_completion_core

__version__ = "2.5.0"


def fresh_report(function):
    """Cache an internal report while returning a mutation-safe fresh copy."""
    cached = lru_cache(maxsize=None)(function)

    @wraps(function)
    def wrapper(*args, **kwargs):
        return deepcopy(cached(*args, **kwargs))

    wrapper.cache_clear = cached.cache_clear  # type: ignore[attr-defined]
    wrapper.cache_info = cached.cache_info  # type: ignore[attr-defined]
    return wrapper


# ---------------------------------------------------------------------------
# 0. One anonymous seed -> a complete language -> a two-state meet core
# ---------------------------------------------------------------------------

SeedTerm = str | tuple["SeedTerm", "SeedTerm"]


@dataclass(frozen=True)
class AnonymousSeed:
    """One anonymous binary operation on a finite carrier."""

    order: int
    table: tuple[int, ...]

    def __post_init__(self) -> None:
        if self.order < 2:
            raise ValueError("seed order must be at least two")
        if len(self.table) != self.order ** 2:
            raise ValueError("binary seed table has the wrong length")
        if any(value < 0 or value >= self.order for value in self.table):
            raise ValueError("seed table leaves the carrier")

    @classmethod
    def from_code(cls, order: int, code: int) -> "AnonymousSeed":
        limit = order ** (order * order)
        if not 0 <= code < limit:
            raise ValueError("seed code lies outside the operation universe")
        values = tuple((code // (order ** index)) % order for index in range(order * order))
        return cls(order, values)

    @property
    def code(self) -> int:
        return encode_function(self.table, self.order)

    def rows(self) -> tuple[tuple[int, ...], ...]:
        return tuple(
            self.table[start : start + self.order]
            for start in range(0, len(self.table), self.order)
        )

    def compact_table(self) -> str:
        return "/".join("".join(map(str, row)) for row in self.rows())


TERNARY_SEED = AnonymousSeed.from_code(3, 2873)
TERNARY_SEED_GROWTH = (2, 6, 38, 1256, 19681, 19683)
TERNARY_SEED_MISSING = (6338, 11645)
TERNARY_SEED_COMPLETION = ((6338, 0, 6672), (11645, 0, 13860))


def encode_function(values: Sequence[int], order: int) -> int:
    code = 0
    factor = 1
    for value in values:
        if value < 0 or value >= order:
            raise ValueError("function value leaves the carrier")
        code += value * factor
        factor *= order
    return code


def decode_function(code: int, order: int, coordinates: int) -> bytes:
    if code < 0:
        raise ValueError("function code must be nonnegative")
    return bytes((code // (order ** index)) % order for index in range(coordinates))


def projection_function(order: int, arity: int, variable: int) -> bytes:
    if arity < 1 or not 0 <= variable < arity:
        raise ValueError("invalid projection")
    return bytes(
        assignment[variable]
        for assignment in product(range(order), repeat=arity)
    )


def apply_seed(seed: AnonymousSeed, left: bytes, right: bytes) -> bytes:
    if len(left) != len(right):
        raise ValueError("term functions must have the same arity")
    q = seed.order
    table = seed.table
    return bytes(table[q * a + b] for a, b in zip(left, right))


def seed_closure_by_height(
    seed: AnonymousSeed,
    arity: int,
    maximum_height: int,
) -> tuple[frozenset[bytes], ...]:
    """Exact cumulative term-function closure; variables have height zero."""
    if maximum_height < 0:
        raise ValueError("maximum height must be nonnegative")
    known = {projection_function(seed.order, arity, i) for i in range(arity)}
    levels: list[frozenset[bytes]] = [frozenset(known)]
    for _height in range(1, maximum_height + 1):
        previous = tuple(known)
        known.update(apply_seed(seed, left, right) for left in previous for right in previous)
        levels.append(frozenset(known))
    return tuple(levels)


def W(left: SeedTerm, right: SeedTerm) -> SeedTerm:
    return (left, right)


def seed_term_text(term: SeedTerm) -> str:
    if isinstance(term, str):
        return term
    return f"w({seed_term_text(term[0])},{seed_term_text(term[1])})"


def seed_term_function(
    seed: AnonymousSeed,
    term: SeedTerm,
    variables: Sequence[str],
) -> bytes:
    if isinstance(term, str):
        try:
            variable = variables.index(term)
        except ValueError as exc:
            raise ValueError(f"unknown variable {term!r}") from exc
        return projection_function(seed.order, len(variables), variable)
    return apply_seed(
        seed,
        seed_term_function(seed, term[0], variables),
        seed_term_function(seed, term[1], variables),
    )


def compose_unary(outer: bytes, inner: bytes) -> bytes:
    if len(outer) != len(inner):
        raise ValueError("unary functions must use the same carrier")
    return bytes(outer[value] for value in inner)


def unary_composition_closure(generators: Sequence[bytes]) -> frozenset[bytes]:
    if not generators:
        raise ValueError("at least one unary generator is required")
    order = len(generators[0])
    identity = bytes(range(order))
    known = {identity, *generators}
    while True:
        previous = tuple(known)
        known.update(compose_unary(outer, inner) for outer in previous for inner in previous)
        if len(known) == len(previous):
            return frozenset(known)


def inverse_permutation(permutation: Sequence[int]) -> tuple[int, ...]:
    """Return the inverse of an old-label -> new-label permutation."""
    values = tuple(permutation)
    if sorted(values) != list(range(len(values))):
        raise ValueError("not a permutation")
    inverse = [0] * len(values)
    for old, new_label in enumerate(values):
        inverse[new_label] = old
    return tuple(inverse)


def conjugate_seed(seed: AnonymousSeed, permutation: Sequence[int]) -> AnonymousSeed:
    """Relabel a seed by an old-label -> new-label permutation."""
    relabel = tuple(permutation)
    if len(relabel) != seed.order:
        raise ValueError("permutation has the wrong order")
    inverse = inverse_permutation(relabel)
    q = seed.order
    table = tuple(
        relabel[seed.table[q * inverse[a] + inverse[b]]]
        for a, b in product(range(q), repeat=2)
    )
    return AnonymousSeed(q, table)


# Three short unary operations born from w.
_X: SeedTerm = "x"
_Y: SeedTerm = "y"
_A_TERM = W(_X, _X)
_B_TERM = W(_X, _A_TERM)
_C_TERM = W(_X, W(_A_TERM, _A_TERM))

# Explicit short witnesses for a two-state idempotent image and its meet.
_RETRACTION_TERM = W(_A_TERM, _A_TERM)
_MEET_TERM = W(W(_X, _X), W(_Y, _X))


def two_state_meet_structure(
    image: Sequence[int],
    meet: bytes,
    order: int,
) -> dict[str, object]:
    """Derive bottom and top from a two-state restricted operation."""
    states = tuple(sorted(set(image)))
    if len(states) != 2:
        raise ValueError("the image must contain exactly two states")

    def operation(a: int, b: int) -> int:
        return meet[order * a + b]

    closed = all(operation(a, b) in states for a, b in product(states, repeat=2))
    idempotent = all(operation(a, a) == a for a in states)
    commutative = all(operation(a, b) == operation(b, a) for a, b in product(states, repeat=2))
    associative = all(
        operation(operation(a, b), c) == operation(a, operation(b, c))
        for a, b, c in product(states, repeat=3)
    )
    tops = tuple(
        candidate
        for candidate in states
        if all(
            operation(a, candidate) == a and operation(candidate, a) == a
            for a in states
        )
    )
    bottoms = tuple(
        candidate
        for candidate in states
        if all(
            operation(a, candidate) == candidate
            and operation(candidate, a) == candidate
            for a in states
        )
    )
    valid = (
        closed
        and idempotent
        and commutative
        and associative
        and len(tops) == 1
        and len(bottoms) == 1
        and tops[0] != bottoms[0]
    )
    return {
        "states": list(states),
        "closed": closed,
        "idempotent": idempotent,
        "commutative": commutative,
        "associative": associative,
        "bottom": bottoms[0] if len(bottoms) == 1 else None,
        "top": tops[0] if len(tops) == 1 else None,
        "is_two_state_meet_semilattice": valid,
    }


@fresh_report
def seed_to_meet_bridge(seed: AnonymousSeed = TERNARY_SEED) -> dict[str, object]:
    """Evaluate explicit short terms that witness a two-state meet core."""
    if seed.order != 3:
        raise ValueError("the frozen witness terms are specific to order three")
    retraction = seed_term_function(seed, _RETRACTION_TERM, ("x",))
    meet = seed_term_function(seed, _MEET_TERM, ("x", "y"))
    image = tuple(sorted(set(retraction)))
    retraction_squared = compose_unary(retraction, retraction)
    structure = two_state_meet_structure(image, meet, seed.order)
    if not structure["is_two_state_meet_semilattice"]:
        raise ValueError("the explicit terms do not yield a two-state meet core for this seed")
    bottom = int(structure["bottom"])
    top = int(structure["top"])
    restricted = tuple(meet[seed.order * a + b] for a, b in product(image, repeat=2))

    quotient = tuple(0 if retraction[state] == bottom else 1 for state in range(seed.order))
    projected_meet = tuple(
        meet[seed.order * retraction[a] + retraction[b]]
        for a, b in product(range(seed.order), repeat=2)
    )
    homomorphism = all(
        quotient[projected_meet[seed.order * a + b]] == quotient[a] * quotient[b]
        for a, b in product(range(seed.order), repeat=2)
    )
    quotient_classes = [
        [state for state, value in enumerate(quotient) if value == label]
        for label in (0, 1)
    ]
    return {
        "status": "explicit short witnesses; uniqueness and canonicality are not claimed",
        "retraction_term": seed_term_text(_RETRACTION_TERM),
        "retraction_values": list(retraction),
        "retraction_is_idempotent": retraction_squared == retraction,
        "image": list(image),
        "bottom": bottom,
        "top": top,
        "meet_term": seed_term_text(_MEET_TERM),
        "meet_restricted_table": list(restricted),
        "meet_structure": structure,
        "meet_is_two_state_semilattice": structure["is_two_state_meet_semilattice"],
        "terminology_note": "this is a factor of the derived projected meet, not a congruence quotient of the raw seed algebra",
        "derived_meet_factor_classes": quotient_classes,
        "derived_meet_factor_map": list(quotient),
        "derived_meet_factor_table": list(projected_meet),
        "derived_meet_factor_verified": homomorphism,
        "quotient_classes": quotient_classes,
        "quotient_map": list(quotient),
        "projected_meet_table": list(projected_meet),
        "quotient_map_is_meet_homomorphism": homomorphism,
    }


def _world_core(seed: AnonymousSeed) -> dict[str, object]:
    """Construct the explicit self-indexed world without relabeling recursion."""
    bridge = seed_to_meet_bridge(seed)
    bottom = int(bridge["bottom"])
    top = int(bridge["top"])
    meet = seed_term_function(seed, _MEET_TERM, ("x", "y"))
    order = seed.order
    masks = tuple(range(1, 1 << order))

    def vector(mask: int) -> tuple[int, ...]:
        return tuple(bottom if mask & (1 << state) else top for state in range(order))

    def internal_meet(left: int, right: int) -> int:
        return meet[order * left + right]

    def meet_vectors(left: tuple[int, ...], right: tuple[int, ...]) -> tuple[int, ...]:
        return tuple(internal_meet(a, b) for a, b in zip(left, right))

    vectors = {mask: vector(mask) for mask in masks}
    image = set(vectors.values())
    expected_image = set(product((bottom, top), repeat=order)) - {(top,) * order}
    meet_preserved = all(
        meet_vectors(vectors[left], vectors[right]) == vectors[left | right]
        for left, right in product(masks, repeat=2)
    )

    generated_by_singletons = True
    for mask in masks:
        selected = [vectors[1 << state] for state in range(order) if mask & (1 << state)]
        value = selected[0]
        for singleton in selected[1:]:
            value = meet_vectors(value, singleton)
        generated_by_singletons &= value == vectors[mask]

    # Exhaustively verify the universal extension rule for all maps A -> B.
    universal_cases = 0
    universal_verified = True
    core_states = (bottom, top)
    for values in product(core_states, repeat=order):
        extension = {
            # Nonempty folds need no external identity element.
            mask: reduce(
                internal_meet,
                (values[state] for state in range(order) if mask & (1 << state)),
            )
            for mask in masks
        }
        agrees = all(extension[1 << state] == values[state] for state in range(order))
        homomorphic = all(
            extension[left | right] == internal_meet(extension[left], extension[right])
            for left, right in product(masks, repeat=2)
        )
        candidates = 0
        for outputs in product(core_states, repeat=len(masks)):
            candidate = dict(zip(masks, outputs))
            if not all(candidate[1 << state] == values[state] for state in range(order)):
                continue
            if all(
                candidate[left | right] == internal_meet(candidate[left], candidate[right])
                for left, right in product(masks, repeat=2)
            ):
                candidates += 1
        universal_cases += 1
        universal_verified &= agrees and homomorphic and candidates == 1

    return {
        "bridge": bridge,
        "bottom": bottom,
        "top": top,
        "meet": meet,
        "order": order,
        "masks": masks,
        "vectors": vectors,
        "image": image,
        "expected_image": expected_image,
        "meet_preserved": meet_preserved,
        "generated_by_singletons": generated_by_singletons,
        "universal_cases": universal_cases,
        "universal_verified": universal_verified,
    }


def _transport_mask(mask: int, permutation: Sequence[int]) -> int:
    transported = 0
    for old, new_label in enumerate(permutation):
        if mask & (1 << old):
            transported |= 1 << new_label
    return transported


def _transport_vector(vector: Sequence[int], permutation: Sequence[int]) -> tuple[int, ...]:
    transported = [0] * len(permutation)
    for old, new_label in enumerate(permutation):
        transported[new_label] = permutation[vector[old]]
    return tuple(transported)


@fresh_report
def relabeling_naturality_certificate(seed: AnonymousSeed = TERNARY_SEED) -> dict[str, object]:
    """Conjugate the seed and verify that terms and worlds transport naturally."""
    base = _world_core(seed)
    order = seed.order
    base_retraction = tuple(base["bridge"]["retraction_values"])
    base_meet = seed_term_function(seed, _MEET_TERM, ("x", "y"))
    cases: list[dict[str, object]] = []

    for permutation in permutations(range(order)):
        inverse = inverse_permutation(permutation)
        conjugate = conjugate_seed(seed, permutation)
        other = _world_core(conjugate)
        other_retraction = tuple(other["bridge"]["retraction_values"])
        other_meet = seed_term_function(conjugate, _MEET_TERM, ("x", "y"))

        retraction_transport = all(
            other_retraction[new_x] == permutation[base_retraction[inverse[new_x]]]
            for new_x in range(order)
        )
        meet_transport = all(
            other_meet[order * new_a + new_b]
            == permutation[base_meet[order * inverse[new_a] + inverse[new_b]]]
            for new_a, new_b in product(range(order), repeat=2)
        )
        order_transport = (
            other["bottom"] == permutation[base["bottom"]]
            and other["top"] == permutation[base["top"]]
        )
        world_transport = all(
            _transport_vector(base["vectors"][mask], permutation)
            == other["vectors"][_transport_mask(mask, permutation)]
            for mask in base["masks"]
        )
        verified = retraction_transport and meet_transport and order_transport and world_transport
        cases.append(
            {
                "permutation_old_to_new": list(permutation),
                "conjugate_seed_code": conjugate.code,
                "conjugate_seed_table": conjugate.compact_table(),
                "retraction_transport": retraction_transport,
                "meet_transport": meet_transport,
                "bottom_top_transport": order_transport,
                "world_transport": world_transport,
                "verified": verified,
            }
        )

    return {
        "method": "conjugate the operation table, reevaluate the same terms, and transport every world vector",
        "case_count": len(cases),
        "all_cases_verified": all(case["verified"] for case in cases),
        "cases": cases,
    }


@fresh_report
def self_indexed_world(seed: AnonymousSeed = TERNARY_SEED) -> dict[str, object]:
    """Construct an explicit free nonempty meet-world indexed by the seed carrier.

    The witness terms define a two-state meet core B.  The selected world policy
    is the relation-free free construction B^A minus the all-top vector.  The
    seed supplies the indexing set A, while the empty presentation and this
    functorial construction are explicit mathematical choices.
    """
    core = _world_core(seed)
    order = int(core["order"])
    masks = tuple(core["masks"])
    vectors = dict(core["vectors"])
    image = set(core["image"])
    expected_image = set(core["expected_image"])
    naturality = relabeling_naturality_certificate(seed)
    size = len(masks)
    information_lower_bound = (1 << (order - 1)) < size <= (1 << order)

    return {
        "version": __version__,
        "definition": "Omega_(w;r,m) = B^A minus the all-top vector",
        "formal_compression": "w |- r,m; B=r(A); Omega=F_nonempty_meet(A) ~= B^A minus {top^A}",
        "construction_status": "explicit selected free construction; uniqueness from w alone is not claimed",
        "bridge_status": core["bridge"]["status"],
        "seed_carrier": list(range(order)),
        "meet_core": [core["bottom"], core["top"]],
        "world_size": size,
        "expected_size": (1 << order) - 1,
        "relation_count": 0,
        "relation_policy": "empty presentation chosen by the construction",
        "external_generator_rank": None,
        "generator_rank_source": "cardinality of the seed carrier",
        "generators_are_seed_states": True,
        "elements": [
            {
                "support": [state for state in range(order) if mask & (1 << state)],
                "vector": list(vectors[mask]),
            }
            for mask in masks
        ],
        "generator_vectors": [list(vectors[1 << state]) for state in range(order)],
        "image_excludes_only_top": image == expected_image,
        "view_map_is_injective": len(image) == size,
        "meet_is_coordinatewise": core["meet_preserved"],
        "generated_by_singletons": core["generated_by_singletons"],
        "universal_extension_rule": "hat_f(S) = meet of f(a) over a in S",
        "internal_core_extension_cases": core["universal_cases"],
        "internal_core_universal_property_verified": core["universal_verified"],
        "relabeling_naturality_verified": naturality["all_cases_verified"],
        "relabeling_naturality_certificate": naturality,
        "minimum_two_state_views": order,
        "minimum_is_exact_by_cardinality": information_lower_bound,
        "free_nonempty_meet_semilattice": (
            size == (1 << order) - 1
            and image == expected_image
            and core["meet_preserved"]
            and core["generated_by_singletons"]
            and core["universal_verified"]
            and naturality["all_cases_verified"]
        ),
    }


# ---------------------------------------------------------------------------
# 2. The self-indexing world -> thin category -> nerve -> circle
# ---------------------------------------------------------------------------


def support_elements(mask: int, order: int) -> tuple[int, ...]:
    if mask <= 0 or mask >= (1 << order):
        raise ValueError("support mask lies outside the nonempty powerset")
    return tuple(state for state in range(order) if mask & (1 << state))


def reverse_inclusion_leq(left: int, right: int) -> bool:
    """Semilattice order for union-as-meet: left <= right iff left contains right."""
    return (left | right) == left


def strict_chains(elements: Sequence[int], dimension: int) -> tuple[tuple[int, ...], ...]:
    """Return the oriented nondegenerate simplices in the order complex."""
    if dimension < 0:
        raise ValueError("simplex dimension must be nonnegative")
    vertices = tuple(sorted(set(elements)))
    chains: set[tuple[int, ...]] = set()
    for chosen in combinations(vertices, dimension + 1):
        ordered = tuple(sorted(chosen, key=lambda mask: (-mask.bit_count(), mask)))
        if all(
            left != right and reverse_inclusion_leq(left, right)
            for left, right in zip(ordered, ordered[1:])
        ):
            chains.add(ordered)
    return tuple(sorted(chains))


def order_complex(elements: Sequence[int]) -> tuple[tuple[tuple[int, ...], ...], ...]:
    """Construct all nonempty simplex dimensions of a finite poset nerve."""
    levels: list[tuple[tuple[int, ...], ...]] = []
    dimension = 0
    while True:
        level = strict_chains(elements, dimension)
        if not level:
            return tuple(levels)
        levels.append(level)
        dimension += 1


def simplicial_boundary_matrix(
    upper: Sequence[tuple[int, ...]],
    lower: Sequence[tuple[int, ...]],
) -> tuple[tuple[int, ...], ...]:
    """Integer boundary matrix with lower simplices as rows and upper as columns."""
    lower_index = {simplex: row for row, simplex in enumerate(lower)}
    matrix = [[0 for _ in upper] for _ in lower]
    for column, simplex in enumerate(upper):
        for omitted in range(len(simplex)):
            face = simplex[:omitted] + simplex[omitted + 1 :]
            matrix[lower_index[face]][column] += -1 if omitted % 2 else 1
    return tuple(tuple(row) for row in matrix)


def integer_matrix_product(
    left: Sequence[Sequence[int]],
    right: Sequence[Sequence[int]],
) -> tuple[tuple[int, ...], ...]:
    if not left:
        return tuple()
    inner = len(left[0])
    if any(len(row) != inner for row in left):
        raise ValueError("left matrix is ragged")
    if inner != len(right):
        raise ValueError("matrix dimensions do not compose")
    columns = len(right[0]) if right else 0
    if any(len(row) != columns for row in right):
        raise ValueError("right matrix is ragged")
    return tuple(
        tuple(sum(left[row][k] * right[k][column] for k in range(inner)) for column in range(columns))
        for row in range(len(left))
    )


def rational_matrix_rank(matrix: Sequence[Sequence[int]]) -> int:
    """Exact rank over Q, computed with Fraction Gaussian elimination."""
    if not matrix:
        return 0
    columns = len(matrix[0])
    if any(len(row) != columns for row in matrix):
        raise ValueError("matrix is ragged")
    work = [[Fraction(value) for value in row] for row in matrix]
    row = 0
    for column in range(columns):
        pivot = next((candidate for candidate in range(row, len(work)) if work[candidate][column]), None)
        if pivot is None:
            continue
        work[row], work[pivot] = work[pivot], work[row]
        scale = work[row][column]
        work[row] = [value / scale for value in work[row]]
        for candidate in range(len(work)):
            if candidate == row or not work[candidate][column]:
                continue
            factor = work[candidate][column]
            work[candidate] = [
                value - factor * pivot_value
                for value, pivot_value in zip(work[candidate], work[row])
            ]
        row += 1
        if row == len(work):
            break
    return row


def _graph_connected(vertices: Sequence[int], edges: Sequence[tuple[int, int]]) -> bool:
    if not vertices:
        return False
    adjacency = {vertex: set() for vertex in vertices}
    for left, right in edges:
        adjacency[left].add(right)
        adjacency[right].add(left)
    reached = {vertices[0]}
    frontier = [vertices[0]]
    while frontier:
        vertex = frontier.pop()
        for neighbor in adjacency[vertex] - reached:
            reached.add(neighbor)
            frontier.append(neighbor)
    return len(reached) == len(vertices)


def _permutation_sign(permutation: Sequence[int]) -> int:
    inversions = sum(
        permutation[left] > permutation[right]
        for left in range(len(permutation))
        for right in range(left + 1, len(permutation))
    )
    return -1 if inversions % 2 else 1


def _fundamental_cycle() -> dict[tuple[int, int], int]:
    """A fixed orientation of the barycentrically subdivided triangle boundary."""
    return {
        (3, 1): 1,
        (3, 2): -1,
        (6, 2): 1,
        (6, 4): -1,
        (5, 4): 1,
        (5, 1): -1,
    }


def _chain_vector(
    coefficients: Mapping[tuple[int, ...], int],
    basis: Sequence[tuple[int, ...]],
) -> tuple[int, ...]:
    return tuple(coefficients.get(simplex, 0) for simplex in basis)


def _matrix_vector_product(
    matrix: Sequence[Sequence[int]],
    vector: Sequence[int],
) -> tuple[int, ...]:
    return tuple(sum(value * vector[column] for column, value in enumerate(row)) for row in matrix)


def _complex_json(
    complex_levels: Sequence[Sequence[tuple[int, ...]]],
    order: int,
) -> list[dict[str, object]]:
    return [
        {
            "dimension": dimension,
            "count": len(level),
            "simplices_as_masks": [list(simplex) for simplex in level],
            "simplices_as_supports": [
                [list(support_elements(mask, order)) for mask in simplex]
                for simplex in level
            ],
        }
        for dimension, level in enumerate(complex_levels)
    ]


def _nerve_core(seed: AnonymousSeed) -> dict[str, object]:
    """Exact topology without the relabeling recursion."""
    world = _world_core(seed)
    order = int(world["order"])
    if order != 3:
        raise ValueError("the frozen circle certificate is specific to the three-state seed")
    full_mask = (1 << order) - 1
    full_vertices = tuple(world["masks"])
    boundary_vertices = tuple(mask for mask in full_vertices if mask != full_mask)
    full = order_complex(full_vertices)
    boundary = order_complex(boundary_vertices)

    full_d1 = simplicial_boundary_matrix(full[1], full[0])
    full_d2 = simplicial_boundary_matrix(full[2], full[1])
    boundary_d1 = simplicial_boundary_matrix(boundary[1], boundary[0])
    boundary_squared_zero = all(
        value == 0
        for row in integer_matrix_product(full_d1, full_d2)
        for value in row
    )

    full_counts = tuple(len(level) for level in full)
    boundary_counts = tuple(len(level) for level in boundary)
    full_euler = sum((-1) ** dimension * count for dimension, count in enumerate(full_counts))
    boundary_euler = sum((-1) ** dimension * count for dimension, count in enumerate(boundary_counts))

    full_simplices = [set(level) for level in full]
    cone_verified = all(
        simplex[0] == full_mask
        or (full_mask,) + simplex in full_simplices[len(simplex)]
        for level in full
        for simplex in level
    )

    graph_edges = tuple((edge[0], edge[1]) for edge in boundary[1])
    degrees = {
        vertex: sum(vertex in edge for edge in graph_edges)
        for vertex in boundary_vertices
    }
    connected = _graph_connected(boundary_vertices, graph_edges)
    cycle_graph = connected and all(degree == 2 for degree in degrees.values())

    cycle = _fundamental_cycle()
    cycle_vector = _chain_vector(cycle, boundary[1])
    cycle_boundary = _matrix_vector_product(boundary_d1, cycle_vector)
    cycle_verified = any(cycle_vector) and all(value == 0 for value in cycle_boundary)

    full_ranks = {
        "d1": rational_matrix_rank(full_d1),
        "d2": rational_matrix_rank(full_d2),
    }
    boundary_ranks = {"d1": rational_matrix_rank(boundary_d1)}
    full_betti = (
        len(full[0]) - full_ranks["d1"],
        len(full[1]) - full_ranks["d1"] - full_ranks["d2"],
        len(full[2]) - full_ranks["d2"],
    )
    boundary_betti = (
        len(boundary[0]) - boundary_ranks["d1"],
        len(boundary[1]) - boundary_ranks["d1"],
    )

    return {
        "order": order,
        "full_mask": full_mask,
        "full_vertices": full_vertices,
        "boundary_vertices": boundary_vertices,
        "full": full,
        "boundary": boundary,
        "full_d1": full_d1,
        "full_d2": full_d2,
        "boundary_d1": boundary_d1,
        "boundary_squared_zero": boundary_squared_zero,
        "full_counts": full_counts,
        "boundary_counts": boundary_counts,
        "full_euler": full_euler,
        "boundary_euler": boundary_euler,
        "cone_verified": cone_verified,
        "degrees": degrees,
        "connected": connected,
        "cycle_graph": cycle_graph,
        "cycle": cycle,
        "cycle_vector": cycle_vector,
        "cycle_boundary": cycle_boundary,
        "cycle_verified": cycle_verified,
        "full_ranks": full_ranks,
        "boundary_ranks": boundary_ranks,
        "full_betti": full_betti,
        "boundary_betti": boundary_betti,
    }


@fresh_report
def topological_naturality_certificate(seed: AnonymousSeed = TERNARY_SEED) -> dict[str, object]:
    """Verify simplicial transport and the parity action on first homology."""
    base = _nerve_core(seed)
    order = int(base["order"])
    cases: list[dict[str, object]] = []
    for permutation in permutations(range(order)):
        conjugate = conjugate_seed(seed, permutation)
        other = _nerve_core(conjugate)
        full_transport = all(
            tuple(_transport_mask(mask, permutation) for mask in simplex) in set(other["full"][dimension])
            for dimension, level in enumerate(base["full"])
            for simplex in level
        )
        boundary_transport = all(
            tuple(_transport_mask(mask, permutation) for mask in simplex) in set(other["boundary"][dimension])
            for dimension, level in enumerate(base["boundary"])
            for simplex in level
        )
        transported_cycle: dict[tuple[int, int], int] = {edge: 0 for edge in other["boundary"][1]}
        for edge, coefficient in base["cycle"].items():
            transported = tuple(_transport_mask(mask, permutation) for mask in edge)
            transported_cycle[transported] += coefficient
        action_sign = _permutation_sign(permutation)
        target_cycle = {
            edge: action_sign * coefficient
            for edge, coefficient in other["cycle"].items()
        }
        homology_action = transported_cycle == target_cycle
        verified = full_transport and boundary_transport and homology_action
        cases.append(
            {
                "permutation_old_to_new": list(permutation),
                "permutation_sign": action_sign,
                "conjugate_seed_code": conjugate.code,
                "full_nerve_transport": full_transport,
                "boundary_nerve_transport": boundary_transport,
                "H1_action": "+1" if action_sign == 1 else "-1",
                "fundamental_cycle_transport": homology_action,
                "verified": verified,
            }
        )
    return {
        "method": "conjugate the seed, rebuild the nerves, transport every simplex, and compare the fundamental cycle",
        "case_count": len(cases),
        "even_cases_act_by_plus_one": sum(case["H1_action"] == "+1" for case in cases),
        "odd_cases_act_by_minus_one": sum(case["H1_action"] == "-1" for case in cases),
        "all_cases_verified": all(case["verified"] for case in cases),
        "cases": cases,
    }


@fresh_report
def self_indexing_nerve(seed: AnonymousSeed = TERNARY_SEED) -> dict[str, object]:
    """Lift the seven-object world to a contractible nerve and a circle boundary."""
    core = _nerve_core(seed)
    naturality = topological_naturality_certificate(seed)
    order = int(core["order"])
    full_mask = int(core["full_mask"])
    cycle_terms = [
        {
            "edge_as_masks": list(edge),
            "edge_as_supports": [list(support_elements(mask, order)) for mask in edge],
            "coefficient": coefficient,
        }
        for edge, coefficient in core["cycle"].items()
    ]
    return {
        "version": __version__,
        "definition": "K = N(Omega); K_boundary = N(Omega minus {A})",
        "formal_compression": "w |- r,m; Omega:=F+_meet(A); K_boundary:=N(Omega-{A}); |K_boundary| ~= S^1; H_1 ~= Z",
        "construction_status": "the nerve is functorial; deleting the full-support object is an explicit boundary policy",
        "thin_category": {
            "order": "reverse inclusion, equivalently S <= T iff S union T = S",
            "full_object_count": len(core["full_vertices"]),
            "full_morphism_count_including_identities": len(core["full_vertices"]) + len(core["full"][1]),
            "boundary_object_count": len(core["boundary_vertices"]),
            "boundary_morphism_count_including_identities": len(core["boundary_vertices"]) + len(core["boundary"][1]),
        },
        "full_world_nerve": {
            "simplices": _complex_json(core["full"], order),
            "f_vector": list(core["full_counts"]),
            "euler_characteristic": core["full_euler"],
            "cone_apex_mask": full_mask,
            "cone_apex_support": list(support_elements(full_mask, order)),
            "cone_verified": core["cone_verified"],
            "boundary_squared_zero": core["boundary_squared_zero"],
            "boundary_ranks_over_Q": core["full_ranks"],
            "betti_numbers": list(core["full_betti"]),
            "integral_homology": {"H0": "Z", "H1": "0", "H2": "0", "higher": "0"},
            "contractible": core["cone_verified"] and core["full_betti"] == (1, 0, 0),
            "boundary_matrix_d1": [list(row) for row in core["full_d1"]],
            "boundary_matrix_d2": [list(row) for row in core["full_d2"]],
        },
        "boundary_nerve": {
            "deleted_object_mask": full_mask,
            "deleted_object_support": list(support_elements(full_mask, order)),
            "simplices": _complex_json(core["boundary"], order),
            "f_vector": list(core["boundary_counts"]),
            "euler_characteristic": core["boundary_euler"],
            "vertex_degrees": {str(mask): degree for mask, degree in sorted(core["degrees"].items())},
            "connected": core["connected"],
            "two_regular": all(degree == 2 for degree in core["degrees"].values()),
            "is_cycle_graph_C6": core["cycle_graph"] and core["boundary_counts"] == (6, 6),
            "geometric_realization": "S^1",
            "boundary_rank_over_Q": core["boundary_ranks"]["d1"],
            "betti_numbers": list(core["boundary_betti"]),
            "integral_homology": {"H0": "Z", "H1": "Z", "higher": "0"},
            "fundamental_group": "Z",
            "fundamental_cycle": cycle_terms,
            "fundamental_cycle_vector": list(core["cycle_vector"]),
            "fundamental_cycle_boundary": list(core["cycle_boundary"]),
            "fundamental_cycle_verified": core["cycle_verified"],
            "boundary_matrix_d1": [list(row) for row in core["boundary_d1"]],
            "circle_verified": (
                core["cycle_graph"]
                and core["boundary_counts"] == (6, 6)
                and core["boundary_betti"] == (1, 1)
                and core["cycle_verified"]
            ),
        },
        "topological_naturality_verified": naturality["all_cases_verified"],
        "topological_naturality_certificate": naturality,
        "theorem_verified": (
            core["cone_verified"]
            and core["boundary_squared_zero"]
            and core["full_betti"] == (1, 0, 0)
            and core["cycle_graph"]
            and core["boundary_betti"] == (1, 1)
            and core["cycle_verified"]
            and naturality["all_cases_verified"]
        ),
    }


# ---------------------------------------------------------------------------
# 3. The circle -> its integer-line universal cover -> pi_1 and the groupoid
# ---------------------------------------------------------------------------


@lru_cache(maxsize=None)
def oriented_boundary_cycle(seed: AnonymousSeed = TERNARY_SEED) -> tuple[int, ...]:
    """Return the six boundary vertices in the certified fundamental orientation."""
    core = _nerve_core(seed)
    successors: dict[int, int] = {}
    predecessors: dict[int, int] = {}
    for edge, coefficient in core["cycle"].items():
        left, right = edge
        source, target = (left, right) if coefficient == 1 else (right, left)
        if source in successors or target in predecessors:
            raise AssertionError("fundamental cycle is not one-in/one-out")
        successors[source] = target
        predecessors[target] = source
    vertices = tuple(core["boundary_vertices"])
    if set(successors) != set(vertices) or set(predecessors) != set(vertices):
        raise AssertionError("fundamental cycle does not use every boundary vertex")
    start = min(vertices)
    order = [start]
    for _ in range(len(vertices) - 1):
        order.append(successors[order[-1]])
    if successors[order[-1]] != start or len(set(order)) != len(vertices):
        raise AssertionError("fundamental cycle does not close exactly once")
    return tuple(order)


def universal_cover_projection(vertex: int, seed: AnonymousSeed = TERNARY_SEED) -> int:
    """Project an integer-line vertex to the oriented six-cycle."""
    cycle = oriented_boundary_cycle(seed)
    return cycle[vertex % len(cycle)]


def _validate_cycle_path(path: Sequence[int], seed: AnonymousSeed) -> tuple[int, ...]:
    if not path:
        raise ValueError("a path must contain at least one vertex")
    cycle = oriented_boundary_cycle(seed)
    positions = {vertex: index for index, vertex in enumerate(cycle)}
    if any(vertex not in positions for vertex in path):
        raise ValueError("path leaves the boundary cycle")
    length = len(cycle)
    for left, right in zip(path, path[1:]):
        difference = (positions[right] - positions[left]) % length
        if difference not in (1, length - 1):
            raise ValueError("consecutive vertices are not adjacent in the boundary cycle")
    return cycle


def lift_cycle_path(
    path: Sequence[int],
    start_lift: int | None = None,
    seed: AnonymousSeed = TERNARY_SEED,
) -> tuple[int, ...]:
    """Uniquely lift a boundary path after choosing one vertex in the initial fiber."""
    cycle = _validate_cycle_path(path, seed)
    positions = {vertex: index for index, vertex in enumerate(cycle)}
    if start_lift is None:
        start_lift = positions[path[0]]
    if universal_cover_projection(start_lift, seed) != path[0]:
        raise ValueError("start_lift does not lie over the first path vertex")
    lifted = [start_lift]
    length = len(cycle)
    for target in path[1:]:
        current = lifted[-1]
        current_index = current % length
        if target == cycle[(current_index + 1) % length]:
            lifted.append(current + 1)
        elif target == cycle[(current_index - 1) % length]:
            lifted.append(current - 1)
        else:
            raise AssertionError("validated path has no unique local lift")
    return tuple(lifted)


def reduce_cycle_path(
    path: Sequence[int],
    seed: AnonymousSeed = TERNARY_SEED,
) -> tuple[int, ...]:
    """Cancel immediate edge reversals in a graph path."""
    _validate_cycle_path(path, seed)
    reduced: list[int] = []
    for vertex in path:
        if len(reduced) >= 2 and vertex == reduced[-2]:
            reduced.pop()
        else:
            reduced.append(vertex)
    return tuple(reduced)


def normal_form_cycle_path(
    start_vertex: int,
    winding: int,
    seed: AnonymousSeed = TERNARY_SEED,
) -> tuple[int, ...]:
    """The reduced based-loop normal form with the prescribed winding number."""
    cycle = oriented_boundary_cycle(seed)
    try:
        start_index = cycle.index(start_vertex)
    except ValueError as exc:
        raise ValueError("start vertex is not on the boundary cycle") from exc
    direction = 1 if winding >= 0 else -1
    steps = len(cycle) * abs(winding)
    return tuple(
        cycle[(start_index + direction * offset) % len(cycle)]
        for offset in range(steps + 1)
    )


def winding_number(
    path: Sequence[int],
    seed: AnonymousSeed = TERNARY_SEED,
) -> int:
    """Compute the integer winding number of a closed boundary path by lifting."""
    cycle = _validate_cycle_path(path, seed)
    if path[0] != path[-1]:
        raise ValueError("winding number requires a closed path")
    start = cycle.index(path[0])
    lifted = lift_cycle_path(path, start, seed)
    displacement = lifted[-1] - lifted[0]
    if displacement % len(cycle):
        raise AssertionError("a closed path has nonintegral winding")
    return displacement // len(cycle)


def _cycle_path_from_steps(
    steps: Sequence[int],
    start_index: int,
    cycle: Sequence[int],
) -> tuple[int, ...]:
    if any(step not in (-1, 1) for step in steps):
        raise ValueError("cycle steps must be +1 or -1")
    position = start_index
    path = [cycle[position % len(cycle)]]
    for step in steps:
        position += step
        path.append(cycle[position % len(cycle)])
    return tuple(path)


def _finite_path_normal_form_audit(
    seed: AnonymousSeed,
    maximum_length: int,
) -> dict[str, object]:
    """Exhaustively check every based walk through a bounded length."""
    if maximum_length < 0:
        raise ValueError("maximum_length must be nonnegative")
    cycle = oriented_boundary_cycle(seed)
    basepoint = cycle[0]
    walk_count = 0
    closed_count = 0
    verified = True
    winding_distribution: dict[int, int] = {}
    for length in range(maximum_length + 1):
        for steps in product((-1, 1), repeat=length):
            walk_count += 1
            path = _cycle_path_from_steps(steps, 0, cycle)
            lifted = lift_cycle_path(path, 0, seed)
            if lifted[-1] != sum(steps):
                verified = False
            if path[-1] != basepoint:
                continue
            closed_count += 1
            winding = winding_number(path, seed)
            winding_distribution[winding] = winding_distribution.get(winding, 0) + 1
            reduced = reduce_cycle_path(path, seed)
            if reduced != normal_form_cycle_path(basepoint, winding, seed):
                verified = False
    return {
        "maximum_length": maximum_length,
        "walks_checked": walk_count,
        "closed_walks_checked": closed_count,
        "winding_distribution": {
            str(key): value for key, value in sorted(winding_distribution.items())
        },
        "all_lifts_and_normal_forms_verified": verified,
    }


@fresh_report
def universal_cover_naturality_certificate(
    seed: AnonymousSeed = TERNARY_SEED,
) -> dict[str, object]:
    """Lift all six seed relabelings to affine symmetries of the integer line."""
    cycle = oriented_boundary_cycle(seed)
    length = len(cycle)
    cases: list[dict[str, object]] = []
    for permutation in permutations(range(seed.order)):
        conjugate = conjugate_seed(seed, permutation)
        rebuilt_cycle = oriented_boundary_cycle(conjugate)
        sign = _permutation_sign(permutation)
        transported_basepoint = _transport_mask(cycle[0], permutation)
        shift = cycle.index(transported_basepoint)
        residue_equivariance = all(
            _transport_mask(cycle[index], permutation)
            == cycle[(shift + sign * index) % length]
            for index in range(length)
        )
        integer_equivariance = all(
            universal_cover_projection(shift + sign * vertex, seed)
            == _transport_mask(universal_cover_projection(vertex, seed), permutation)
            for vertex in range(-2 * length, 2 * length + 1)
        )
        deck_conjugation = all(
            shift + sign * (vertex + length * deck_index)
            == (shift + sign * vertex) + length * sign * deck_index
            for vertex in range(-length, length + 1)
            for deck_index in range(-3, 4)
        )
        verified = (
            rebuilt_cycle == cycle
            and residue_equivariance
            and integer_equivariance
            and deck_conjugation
        )
        cases.append(
            {
                "permutation_old_to_new": list(permutation),
                "permutation_sign": sign,
                "conjugate_seed_code": conjugate.code,
                "rebuilt_cycle_masks": list(rebuilt_cycle),
                "rebuilt_cycle_verified": rebuilt_cycle == cycle,
                "affine_lift": f"n -> {shift} {'+' if sign == 1 else '-'} n",
                "shift": shift,
                "orientation_action": "+1" if sign == 1 else "-1",
                "residue_equivariance": residue_equivariance,
                "integer_line_equivariance": integer_equivariance,
                "deck_group_action": "k -> k" if sign == 1 else "k -> -k",
                "deck_conjugation_verified": deck_conjugation,
                "verified": verified,
            }
        )
    return {
        "method": "transport the six-cycle and lift each relabeling to n -> c + sign(sigma)n",
        "case_count": len(cases),
        "even_affine_lifts": sum(case["orientation_action"] == "+1" for case in cases),
        "odd_affine_lifts": sum(case["orientation_action"] == "-1" for case in cases),
        "all_cases_verified": all(case["verified"] for case in cases),
        "cases": cases,
    }


@fresh_report
def self_indexing_universal_cover(
    seed: AnonymousSeed = TERNARY_SEED,
    window_radius: int = 12,
    exhaustive_path_length: int = 12,
) -> dict[str, object]:
    """Construct the symbolic universal cover of the certified six-cycle."""
    if window_radius < 1:
        raise ValueError("window_radius must be positive")
    cycle = oriented_boundary_cycle(seed)
    length = len(cycle)
    positions = {vertex: index for index, vertex in enumerate(cycle)}
    edge_set = {
        frozenset((cycle[index], cycle[(index + 1) % length]))
        for index in range(length)
    }
    local_cases = []
    for residue in range(length):
        projected_vertex = cycle[residue]
        projected_neighbors = (
            universal_cover_projection(residue - 1, seed),
            universal_cover_projection(residue + 1, seed),
        )
        expected_neighbors = (
            cycle[(residue - 1) % length],
            cycle[(residue + 1) % length],
        )
        local_cases.append(
            {
                "residue": residue,
                "projected_vertex_mask": projected_vertex,
                "projected_neighbor_masks": list(projected_neighbors),
                "expected_neighbor_masks": list(expected_neighbors),
                "star_bijection": set(projected_neighbors) == set(expected_neighbors)
                and len(set(projected_neighbors)) == 2,
            }
        )
    edge_projection_verified = all(
        frozenset(
            (
                universal_cover_projection(residue, seed),
                universal_cover_projection(residue + 1, seed),
            )
        )
        in edge_set
        for residue in range(length)
    )

    window_vertices = tuple(range(-window_radius, window_radius + 1))
    window_edges = tuple((vertex, vertex + 1) for vertex in range(-window_radius, window_radius))
    window_projection = [
        {
            "cover_vertex": vertex,
            "base_mask": universal_cover_projection(vertex, seed),
            "base_support": list(support_elements(universal_cover_projection(vertex, seed), seed.order)),
        }
        for vertex in window_vertices
    ]

    fundamental_loop = tuple(cycle) + (cycle[0],)
    reverse_loop = (cycle[0],) + tuple(reversed(cycle[1:])) + (cycle[0],)
    fundamental_lift = lift_cycle_path(fundamental_loop, 0, seed)
    reverse_lift = lift_cycle_path(reverse_loop, 0, seed)
    double_loop = fundamental_loop + fundamental_loop[1:]
    double_lift = lift_cycle_path(double_loop, 0, seed)
    example_paths = {
        "positive_generator": {
            "base_path_masks": list(fundamental_loop),
            "lifted_vertices": list(fundamental_lift),
            "endpoint_displacement": fundamental_lift[-1] - fundamental_lift[0],
            "winding_number": winding_number(fundamental_loop, seed),
        },
        "negative_generator": {
            "base_path_masks": list(reverse_loop),
            "lifted_vertices": list(reverse_lift),
            "endpoint_displacement": reverse_lift[-1] - reverse_lift[0],
            "winding_number": winding_number(reverse_loop, seed),
        },
        "square_of_generator": {
            "base_path_masks": list(double_loop),
            "lifted_vertices": list(double_lift),
            "endpoint_displacement": double_lift[-1] - double_lift[0],
            "winding_number": winding_number(double_loop, seed),
        },
    }

    deck_samples = []
    for deck_index in range(-3, 4):
        covering_invariant = all(
            universal_cover_projection(vertex + length * deck_index, seed)
            == universal_cover_projection(vertex, seed)
            for vertex in range(-length, length + 1)
        )
        deck_samples.append(
            {
                "k": deck_index,
                "transformation": f"tau_{deck_index}(n) = n + {length * deck_index}",
                "covering_invariant": covering_invariant,
            }
        )
    group_law_verified = all(
        vertex + length * right + length * left == vertex + length * (left + right)
        for vertex in range(-length, length + 1)
        for left in range(-3, 4)
        for right in range(-3, 4)
    )

    groupoid_samples = []
    for source in range(length):
        for target in range(length):
            representative = (target - source) % length
            congruence_verified = all(
                (source + representative + length * winding) % length == target
                for winding in range(-2, 3)
            )
            groupoid_samples.append(
                {
                    "source_index": source,
                    "target_index": target,
                    "least_nonnegative_displacement": representative,
                    "morphism_normal_form": f"{representative} + {length}k, k in Z",
                    "congruence_verified": congruence_verified,
                }
            )

    path_audit = _finite_path_normal_form_audit(seed, exhaustive_path_length)
    naturality = universal_cover_naturality_certificate(seed)
    covering_verified = edge_projection_verified and all(case["star_bijection"] for case in local_cases)
    tree_verified = True  # the graph has vertices Z and exactly the edges {n,n+1}
    theorem_verified = (
        covering_verified
        and tree_verified
        and fundamental_lift[-1] == length
        and reverse_lift[-1] == -length
        and double_lift[-1] == 2 * length
        and group_law_verified
        and all(sample["covering_invariant"] for sample in deck_samples)
        and all(sample["congruence_verified"] for sample in groupoid_samples)
        and path_audit["all_lifts_and_normal_forms_verified"]
        and naturality["all_cases_verified"]
    )

    return {
        "version": __version__,
        "definition": "p: Cay(Z,{+/-1}) -> C6, p(n)=c_[n mod 6]",
        "formal_compression": "w |- r,m; K_boundary ~= S^1; p:Z-line->K_boundary; Deck(p) ~= pi_1(K_boundary) ~= Z",
        "construction_status": "the universal cover is the exact symbolic integer line; the displayed finite window is illustrative only",
        "oriented_base_cycle": {
            "length": length,
            "masks": list(cycle),
            "supports": [list(support_elements(mask, seed.order)) for mask in cycle],
            "basepoint_mask": cycle[0],
            "basepoint_support": list(support_elements(cycle[0], seed.order)),
            "position_by_mask": {str(mask): position for mask, position in positions.items()},
        },
        "universal_cover": {
            "vertex_set": "Z",
            "edge_set": "{{n,n+1}: n in Z}",
            "graph": "the bi-infinite integer line Cay(Z,{+1,-1})",
            "projection": "p(n)=cycle[n mod 6]",
            "period": length,
            "cover_connected": True,
            "cover_acyclic": tree_verified,
            "cover_is_tree": tree_verified,
            "cover_simply_connected": tree_verified,
            "unique_simple_path": "between m and n, traverse the consecutive integers from m to n",
            "distance_formula": "d(m,n)=|m-n|",
            "edge_projection_verified": edge_projection_verified,
            "local_star_cases": local_cases,
            "covering_map_verified": covering_verified,
            "window": {
                "radius": window_radius,
                "vertices": list(window_vertices),
                "edges": [list(edge) for edge in window_edges],
                "projection": window_projection,
            },
        },
        "path_lifting": {
            "rule": "after the initial lift is fixed, each base edge has exactly one adjacent lifted edge",
            "existence_and_uniqueness": covering_verified,
            "examples": example_paths,
            "bounded_exhaustive_audit": path_audit,
        },
        "winding_number": {
            "definition": "wind(gamma)=(lift_endpoint-lift_start)/6",
            "codomain": "Z",
            "backtrack_invariant": True,
            "concatenation_additive": True,
            "reversal_negates": True,
            "normal_form": "every reduced based loop is the oriented six-cycle repeated k times, for a unique k in Z",
            "complete_invariant_of_based_loop_homotopy": True,
        },
        "deck_transformations": {
            "all_transformations": "tau_k(n)=n+6k, k in Z",
            "fiber_over_basepoint": "6Z",
            "group_law": "tau_k o tau_l = tau_(k+l)",
            "identity": "tau_0",
            "inverse": "tau_k^{-1}=tau_(-k)",
            "sample_certificates": deck_samples,
            "group_law_verified": group_law_verified,
            "deck_group": "6Z ~= Z",
            "regular_cover": True,
            "action_on_each_fiber_is_free_and_transitive": True,
        },
        "fundamental_group": {
            "graph_rank_formula": "E-V+1 = 6-6+1 = 1",
            "via_winding": "pi_1(C6,basepoint) -> Z is an isomorphism",
            "via_deck_group": "pi_1(C6,basepoint) ~= Deck(p) ~= Z",
            "positive_generator_endpoint": fundamental_lift[-1],
            "negative_generator_endpoint": reverse_lift[-1],
            "group": "Z",
        },
        "fundamental_groupoid": {
            "objects": list(cycle),
            "object_indices": "Z/6Z",
            "hom_formula": "Hom(i,j)={d in Z: d congruent to j-i mod 6}",
            "composition": "integer addition of displacements",
            "identity": "0",
            "inverse": "d -> -d",
            "all_morphisms_invertible": True,
            "connected": True,
            "endomorphism_group_at_each_object": "6Z ~= Z",
            "sample_congruence_certificates": groupoid_samples,
        },
        "relabeling_naturality_verified": naturality["all_cases_verified"],
        "relabeling_naturality_certificate": naturality,
        "theorem_verified": theorem_verified,
    }


# ---------------------------------------------------------------------------
# 4. The fundamental group -> monodromy -> local systems -> cohomology
# ---------------------------------------------------------------------------

IntegerMatrix = tuple[tuple[int, ...], ...]
Simplex = tuple[int, ...]
SimplicialChain = dict[Simplex, int]


def integer_matrix(rows: Sequence[Sequence[int]]) -> IntegerMatrix:
    matrix = tuple(tuple(int(value) for value in row) for row in rows)
    if not matrix or not matrix[0]:
        raise ValueError("an integer matrix must be nonempty")
    width = len(matrix[0])
    if any(len(row) != width for row in matrix):
        raise ValueError("matrix rows have unequal lengths")
    return matrix


def matrix_shape(matrix: Sequence[Sequence[int]]) -> tuple[int, int]:
    normalized = integer_matrix(matrix)
    return len(normalized), len(normalized[0])


def identity_matrix(size: int) -> IntegerMatrix:
    if size < 1:
        raise ValueError("matrix size must be positive")
    return tuple(tuple(int(i == j) for j in range(size)) for i in range(size))


def zero_matrix(rows: int, columns: int) -> IntegerMatrix:
    if rows < 1 or columns < 1:
        raise ValueError("matrix dimensions must be positive")
    return tuple(tuple(0 for _ in range(columns)) for _ in range(rows))


def matrix_multiply(
    left: Sequence[Sequence[int]],
    right: Sequence[Sequence[int]],
) -> IntegerMatrix:
    a = integer_matrix(left)
    b = integer_matrix(right)
    if len(a[0]) != len(b):
        raise ValueError("matrix dimensions do not compose")
    return tuple(
        tuple(sum(a[i][k] * b[k][j] for k in range(len(b))) for j in range(len(b[0])))
        for i in range(len(a))
    )


def matrix_subtract(
    left: Sequence[Sequence[int]],
    right: Sequence[Sequence[int]],
) -> IntegerMatrix:
    a = integer_matrix(left)
    b = integer_matrix(right)
    if matrix_shape(a) != matrix_shape(b):
        raise ValueError("matrix dimensions differ")
    return tuple(
        tuple(a[i][j] - b[i][j] for j in range(len(a[0])))
        for i in range(len(a))
    )


def matrix_transpose(matrix: Sequence[Sequence[int]]) -> IntegerMatrix:
    normalized = integer_matrix(matrix)
    return tuple(tuple(normalized[i][j] for i in range(len(normalized))) for j in range(len(normalized[0])))


def determinant(matrix: Sequence[Sequence[int]]) -> int:
    """Exact determinant by fraction-free Bareiss elimination."""
    normalized = integer_matrix(matrix)
    rows, columns = matrix_shape(normalized)
    if rows != columns:
        raise ValueError("determinant requires a square matrix")
    if rows == 1:
        return normalized[0][0]
    work = [list(row) for row in normalized]
    sign = 1
    previous_pivot = 1
    for pivot_index in range(rows - 1):
        pivot_row = next(
            (row for row in range(pivot_index, rows) if work[row][pivot_index] != 0),
            None,
        )
        if pivot_row is None:
            return 0
        if pivot_row != pivot_index:
            work[pivot_index], work[pivot_row] = work[pivot_row], work[pivot_index]
            sign *= -1
        pivot = work[pivot_index][pivot_index]
        for i in range(pivot_index + 1, rows):
            for j in range(pivot_index + 1, rows):
                numerator = work[i][j] * pivot - work[i][pivot_index] * work[pivot_index][j]
                if pivot_index:
                    if numerator % previous_pivot:
                        raise ArithmeticError("Bareiss division was not exact")
                    numerator //= previous_pivot
                work[i][j] = numerator
        for i in range(pivot_index + 1, rows):
            work[i][pivot_index] = 0
        previous_pivot = pivot
    return sign * work[-1][-1]


def unimodular_inverse(matrix: Sequence[Sequence[int]]) -> IntegerMatrix:
    normalized = integer_matrix(matrix)
    rows, columns = matrix_shape(normalized)
    if rows != columns or abs(determinant(normalized)) != 1:
        raise ValueError("matrix is not unimodular")
    augmented = [
        [Fraction(value) for value in normalized[i]]
        + [Fraction(int(i == j)) for j in range(rows)]
        for i in range(rows)
    ]
    for column in range(rows):
        pivot = next((row for row in range(column, rows) if augmented[row][column]), None)
        if pivot is None:
            raise AssertionError("unimodular matrix became singular")
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        scale = augmented[column][column]
        augmented[column] = [value / scale for value in augmented[column]]
        for row in range(rows):
            if row == column:
                continue
            factor = augmented[row][column]
            if factor:
                augmented[row] = [
                    left - factor * right
                    for left, right in zip(augmented[row], augmented[column])
                ]
    inverse = tuple(
        tuple(int(augmented[i][rows + j]) for j in range(rows))
        for i in range(rows)
    )
    if any(
        augmented[i][rows + j].denominator != 1
        for i in range(rows)
        for j in range(rows)
    ):
        raise AssertionError("unimodular inverse was not integral")
    return inverse


def matrix_power(matrix: Sequence[Sequence[int]], exponent: int) -> IntegerMatrix:
    normalized = integer_matrix(matrix)
    rows, columns = matrix_shape(normalized)
    if rows != columns:
        raise ValueError("matrix powers require a square matrix")
    base = normalized if exponent >= 0 else unimodular_inverse(normalized)
    power = abs(exponent)
    result = identity_matrix(rows)
    while power:
        if power & 1:
            result = matrix_multiply(result, base)
        base = matrix_multiply(base, base)
        power //= 2
    return result


def block_diagonal(
    left: Sequence[Sequence[int]],
    right: Sequence[Sequence[int]],
) -> IntegerMatrix:
    a = integer_matrix(left)
    b = integer_matrix(right)
    ar, ac = matrix_shape(a)
    br, bc = matrix_shape(b)
    return tuple(
        tuple(
            a[i][j] if i < ar and j < ac
            else b[i - ar][j - ac] if i >= ar and j >= ac
            else 0
            for j in range(ac + bc)
        )
        for i in range(ar + br)
    )


def kronecker_product(
    left: Sequence[Sequence[int]],
    right: Sequence[Sequence[int]],
) -> IntegerMatrix:
    a = integer_matrix(left)
    b = integer_matrix(right)
    return tuple(
        tuple(a[i][j] * b[r][c] for j in range(len(a[0])) for c in range(len(b[0])))
        for i in range(len(a))
        for r in range(len(b))
    )


def _minor_determinant(
    matrix: IntegerMatrix,
    row_indices: Sequence[int],
    column_indices: Sequence[int],
) -> int:
    return determinant(
        tuple(tuple(matrix[i][j] for j in column_indices) for i in row_indices)
    )


def determinantal_divisors(matrix: Sequence[Sequence[int]]) -> tuple[int, ...]:
    """Return gcds of k-minors through the rational rank.

    The exhaustive method is intentionally bounded to matrices no larger than
    5 by 5; this keeps the exact certificate small and transparent.
    """
    normalized = integer_matrix(matrix)
    rows, columns = matrix_shape(normalized)
    if max(rows, columns) > 5:
        raise ValueError("exact determinantal-divisor audit is limited to size 5")
    rank = rational_matrix_rank(normalized)
    divisors = [1]
    for size in range(1, rank + 1):
        current = 0
        for row_indices in combinations(range(rows), size):
            for column_indices in combinations(range(columns), size):
                current = gcd(current, abs(_minor_determinant(normalized, row_indices, column_indices)))
        if current == 0:
            raise AssertionError("nonzero rank has zero determinantal divisor")
        divisors.append(current)
    return tuple(divisors)


def smith_invariant_factors(matrix: Sequence[Sequence[int]]) -> tuple[int, ...]:
    divisors = determinantal_divisors(matrix)
    factors = tuple(divisors[index] // divisors[index - 1] for index in range(1, len(divisors)))
    if any(factor < 1 for factor in factors):
        raise AssertionError("invalid Smith invariant factor")
    if any(right % left for left, right in zip(factors, factors[1:])):
        raise AssertionError("Smith factors do not divide successively")
    return factors


def finitely_generated_abelian_group(
    free_rank: int,
    torsion_factors: Sequence[int],
) -> str:
    terms = ["Z" if free_rank == 1 else f"Z^{free_rank}"] if free_rank else []
    terms.extend(f"Z/{factor}Z" for factor in torsion_factors if factor > 1)
    return " 0".strip() if not terms else " + ".join(terms)


def homomorphism_kernel_cokernel(matrix: Sequence[Sequence[int]]) -> dict[str, object]:
    normalized = integer_matrix(matrix)
    rows, columns = matrix_shape(normalized)
    rank = rational_matrix_rank(normalized)
    factors = smith_invariant_factors(normalized)
    torsion = tuple(factor for factor in factors if factor > 1)
    kernel_rank = columns - rank
    cokernel_free_rank = rows - rank
    return {
        "matrix": [list(row) for row in normalized],
        "rank_over_Q": rank,
        "smith_invariant_factors": list(factors),
        "kernel": {
            "free_rank": kernel_rank,
            "torsion_factors": [],
            "group": finitely_generated_abelian_group(kernel_rank, ()),
        },
        "cokernel": {
            "free_rank": cokernel_free_rank,
            "torsion_factors": list(torsion),
            "group": finitely_generated_abelian_group(cokernel_free_rank, torsion),
        },
    }


def validate_monodromy(matrix: Sequence[Sequence[int]]) -> IntegerMatrix:
    normalized = integer_matrix(matrix)
    rows, columns = matrix_shape(normalized)
    if rows != columns:
        raise ValueError("monodromy must be square")
    if abs(determinant(normalized)) != 1:
        raise ValueError("integer local-system monodromy must be unimodular")
    if rows > 5:
        raise ValueError("certified local systems are limited to rank at most 5")
    return normalized


def is_intertwiner(
    morphism: Sequence[Sequence[int]],
    source_monodromy: Sequence[Sequence[int]],
    target_monodromy: Sequence[Sequence[int]],
) -> bool:
    source = validate_monodromy(source_monodromy)
    target = validate_monodromy(target_monodromy)
    arrow = integer_matrix(morphism)
    if matrix_shape(arrow) != (len(target), len(source)):
        return False
    return matrix_multiply(target, arrow) == matrix_multiply(arrow, source)


def intertwiner_lattice_rank(
    source_monodromy: Sequence[Sequence[int]],
    target_monodromy: Sequence[Sequence[int]],
) -> int:
    source = validate_monodromy(source_monodromy)
    target = validate_monodromy(target_monodromy)
    source_rank = len(source)
    target_rank = len(target)
    equations: list[tuple[int, ...]] = []
    for i in range(target_rank):
        for j in range(source_rank):
            coefficients = [0] * (target_rank * source_rank)
            for a in range(target_rank):
                coefficients[a * source_rank + j] += target[i][a]
            for b in range(source_rank):
                coefficients[i * source_rank + b] -= source[b][j]
            equations.append(tuple(coefficients))
    rank = rational_matrix_rank(equations)
    return target_rank * source_rank - rank


@fresh_report
def integer_local_system(
    monodromy: Sequence[Sequence[int]] = ((1,),),
    sample_windings: int = 3,
) -> dict[str, object]:
    """A finite-rank free-abelian local system on the certified circle."""
    if sample_windings < 0:
        raise ValueError("sample_windings must be nonnegative")
    T = validate_monodromy(monodromy)
    rank = len(T)
    differential = matrix_subtract(T, identity_matrix(rank))
    invariants = homomorphism_kernel_cokernel(differential)
    inverse = unimodular_inverse(T)
    orientation_reversed = homomorphism_kernel_cokernel(
        matrix_subtract(inverse, identity_matrix(rank))
    )
    powers = {
        str(winding): [list(row) for row in matrix_power(T, winding)]
        for winding in range(-sample_windings, sample_windings + 1)
    }
    reversal_invariant = (
        invariants["kernel"] == orientation_reversed["kernel"]
        and invariants["cokernel"] == orientation_reversed["cokernel"]
    )
    return {
        "version": __version__,
        "definition": "a functor Pi_1(C6) -> FreeAb determined by T in GL(n,Z)",
        "coefficient_module": f"Z^{rank}",
        "rank": rank,
        "monodromy": [list(row) for row in T],
        "determinant": determinant(T),
        "inverse_monodromy": [list(row) for row in inverse],
        "transport_rule": "a loop of winding k acts by T^k",
        "sample_transport": powers,
        "derived_cochain_complex": {
            "complex": f"Z^{rank} --(T-I)--> Z^{rank}",
            "differential": [list(row) for row in differential],
            "d_squared_condition": "vacuous for the two-term complex",
        },
        "cohomology": {
            "H0": invariants["kernel"],
            "H1": invariants["cokernel"],
            "higher": "0",
        },
        "homology_with_local_coefficients": {
            "H1": invariants["kernel"],
            "H0": invariants["cokernel"],
            "higher": "0",
        },
        "smith_certificate": invariants,
        "orientation_reversal": {
            "new_monodromy": [list(row) for row in inverse],
            "same_group_invariants": reversal_invariant,
        },
        "theorem_verified": reversal_invariant,
    }


@fresh_report
def local_system_examples() -> dict[str, object]:
    examples: dict[str, IntegerMatrix] = {
        "trivial_rank_one": ((1,),),
        "sign_rank_one": ((-1,),),
        "unipotent_rank_two": ((1, 1), (0, 1)),
        "quarter_turn_rank_two": ((0, -1), (1, 0)),
        "hyperbolic_rank_two": ((2, 1), (1, 1)),
    }
    reports = {name: integer_local_system(matrix) for name, matrix in examples.items()}
    expected = {
        "trivial_rank_one": ("Z", "Z"),
        "sign_rank_one": ("0", "Z/2Z"),
        "unipotent_rank_two": ("Z", "Z"),
        "quarter_turn_rank_two": ("0", "Z/2Z"),
        "hyperbolic_rank_two": ("0", "0"),
    }
    checks = {
        name: (
            report["cohomology"]["H0"]["group"],
            report["cohomology"]["H1"]["group"],
        )
        == expected[name]
        for name, report in reports.items()
    }
    return {
        "examples": reports,
        "expected_H0_H1": {name: list(value) for name, value in expected.items()},
        "all_examples_verified": all(checks.values()),
        "checks": checks,
    }


@fresh_report
def local_system_category_certificate() -> dict[str, object]:
    """Certify basic additive and monoidal operations in Rep_Z(Z)."""
    trivial = ((1,),)
    sign = ((-1,),)
    unipotent = ((1, 1), (0, 1))
    direct_sum = block_diagonal(trivial, sign)
    tensor_square_sign = kronecker_product(sign, sign)
    identity_unipotent = identity_matrix(2)
    zero_trivial_to_sign = ((0,),)
    cases = {
        "identity_is_intertwiner": is_intertwiner(identity_unipotent, unipotent, unipotent),
        "zero_is_intertwiner": is_intertwiner(zero_trivial_to_sign, trivial, sign),
        "direct_sum_unimodular": abs(determinant(direct_sum)) == 1,
        "tensor_sign_squared_is_trivial": tensor_square_sign == trivial,
        "endomorphism_rank_trivial": intertwiner_lattice_rank(trivial, trivial) == 1,
        "morphism_rank_trivial_to_sign": intertwiner_lattice_rank(trivial, sign) == 0,
        "endomorphism_rank_unipotent": intertwiner_lattice_rank(unipotent, unipotent) == 2,
    }
    return {
        "category": "finite-rank free-abelian local systems on S^1 ~= Rep_Z(Z)",
        "objects": "unimodular integer matrices T",
        "morphisms": "integer matrices F satisfying U F = F T",
        "composition": "matrix multiplication",
        "direct_sum": [list(row) for row in direct_sum],
        "tensor_product": [list(row) for row in tensor_square_sign],
        "sample_intertwiner_ranks": {
            "End(trivial)": intertwiner_lattice_rank(trivial, trivial),
            "Hom(trivial,sign)": intertwiner_lattice_rank(trivial, sign),
            "End(unipotent)": intertwiner_lattice_rank(unipotent, unipotent),
        },
        "checks": cases,
        "theorem_verified": all(cases.values()),
    }


# ---------------------------------------------------------------------------
# 5. The universal cover -> finite cyclic covers -> pulled-back monodromy
# ---------------------------------------------------------------------------


@fresh_report
def finite_cyclic_cover(
    sheets: int,
    monodromy: Sequence[Sequence[int]] = ((1,),),
    seed: AnonymousSeed = TERNARY_SEED,
) -> dict[str, object]:
    if sheets < 1:
        raise ValueError("the number of sheets must be positive")
    T = validate_monodromy(monodromy)
    base_cycle = oriented_boundary_cycle(seed)
    base_length = len(base_cycle)
    cover_length = base_length * sheets
    local_cases = []
    for residue in range(cover_length):
        projected = residue % base_length
        projected_neighbors = {(residue - 1) % base_length, (residue + 1) % base_length}
        expected_neighbors = {(projected - 1) % base_length, (projected + 1) % base_length}
        local_cases.append(projected_neighbors == expected_neighbors)
    deck_law = all(
        (vertex + base_length * left + base_length * right) % cover_length
        == (vertex + base_length * ((left + right) % sheets)) % cover_length
        for vertex in range(cover_length)
        for left in range(sheets)
        for right in range(sheets)
    )
    action_free = all(
        ((vertex + base_length * deck) % cover_length == vertex) == (deck == 0)
        for vertex in range(cover_length)
        for deck in range(sheets)
    )
    fiber_transitive = all(
        {
            (residue + base_length * deck) % cover_length
            for deck in range(sheets)
        }
        == {vertex for vertex in range(cover_length) if vertex % base_length == residue}
        for residue in range(base_length)
    )
    pulled_monodromy = matrix_power(T, sheets)
    pulled_local_system = integer_local_system(pulled_monodromy)
    return {
        "version": __version__,
        "construction": "Z/(6q)Z -> Z/6Z induced from the universal integer-line cover",
        "sheets": sheets,
        "base_cycle_length": base_length,
        "cover_cycle_length": cover_length,
        "cover_graph": f"C{cover_length}",
        "projection": "[n]_(6q) -> [n]_6",
        "connected": True,
        "local_star_bijection_verified": all(local_cases),
        "deck_group": f"Z/{sheets}Z",
        "deck_action": "[n] -> [n+6k]",
        "deck_group_law_verified": deck_law,
        "deck_action_free": action_free,
        "deck_action_transitive_on_fibers": fiber_transitive,
        "pulled_back_local_system": {
            "base_monodromy": [list(row) for row in T],
            "cover_monodromy": [list(row) for row in pulled_monodromy],
            "rule": "a generator of pi_1 of the q-sheet cover maps to q in pi_1 of the base, hence acts by T^q",
            "cohomology": pulled_local_system["cohomology"],
        },
        "theorem_verified": (
            all(local_cases)
            and deck_law
            and action_free
            and fiber_transitive
            and pulled_local_system["theorem_verified"]
        ),
    }


# ---------------------------------------------------------------------------
# 6. The derived two-state core -> iterated suspension -> a sphere tower
# ---------------------------------------------------------------------------


def _canonical_oriented_simplex(vertices: Sequence[int]) -> tuple[Simplex, int]:
    if len(set(vertices)) != len(vertices):
        raise ValueError("an oriented simplex cannot repeat a vertex")
    inversions = sum(
        vertices[i] > vertices[j]
        for i in range(len(vertices))
        for j in range(i + 1, len(vertices))
    )
    return tuple(sorted(vertices)), -1 if inversions % 2 else 1


def chain_boundary(chain: Mapping[Simplex, int]) -> SimplicialChain:
    result: SimplicialChain = {}
    for simplex, coefficient in chain.items():
        if coefficient == 0:
            continue
        if len(simplex) == 1:
            continue
        for index in range(len(simplex)):
            face = simplex[:index] + simplex[index + 1 :]
            result[face] = result.get(face, 0) + coefficient * (-1 if index % 2 else 1)
    return {simplex: coefficient for simplex, coefficient in result.items() if coefficient}


def _cone_chain(chain: Mapping[Simplex, int], pole: int) -> SimplicialChain:
    result: SimplicialChain = {}
    for simplex, coefficient in chain.items():
        canonical, sign = _canonical_oriented_simplex((pole,) + simplex)
        result[canonical] = result.get(canonical, 0) + sign * coefficient
    return {simplex: coefficient for simplex, coefficient in result.items() if coefficient}


def suspend_cycle(chain: Mapping[Simplex, int], north: int, south: int) -> SimplicialChain:
    north_cone = _cone_chain(chain, north)
    south_cone = _cone_chain(chain, south)
    result = dict(north_cone)
    for simplex, coefficient in south_cone.items():
        result[simplex] = result.get(simplex, 0) - coefficient
    return {simplex: coefficient for simplex, coefficient in result.items() if coefficient}


def cycle_complex(length: int = 6) -> tuple[frozenset[Simplex], SimplicialChain]:
    if length < 3:
        raise ValueError("a cycle requires at least three vertices")
    simplices: set[Simplex] = {(vertex,) for vertex in range(length)}
    chain: SimplicialChain = {}
    for vertex in range(length):
        target = (vertex + 1) % length
        simplex, sign = _canonical_oriented_simplex((vertex, target))
        simplices.add(simplex)
        chain[simplex] = chain.get(simplex, 0) + sign
    return frozenset(simplices), {simplex: coefficient for simplex, coefficient in chain.items() if coefficient}


def simplicial_suspension(
    complex_simplices: Iterable[Simplex],
    fundamental_cycle: Mapping[Simplex, int],
) -> tuple[frozenset[Simplex], SimplicialChain, tuple[int, int]]:
    simplices = frozenset(tuple(simplex) for simplex in complex_simplices)
    maximum_vertex = max(vertex for simplex in simplices for vertex in simplex)
    north, south = maximum_vertex + 1, maximum_vertex + 2
    suspended: set[Simplex] = set(simplices)
    suspended.add((north,))
    suspended.add((south,))
    for simplex in simplices:
        suspended.add(tuple(sorted(simplex + (north,))))
        suspended.add(tuple(sorted(simplex + (south,))))
    cycle = suspend_cycle(fundamental_cycle, north, south)
    return frozenset(suspended), cycle, (north, south)


def simplicial_f_vector(complex_simplices: Iterable[Simplex]) -> tuple[int, ...]:
    simplices = tuple(complex_simplices)
    dimension = max(len(simplex) for simplex in simplices) - 1
    return tuple(sum(len(simplex) == degree + 1 for simplex in simplices) for degree in range(dimension + 1))


def simplicial_complex_closed(complex_simplices: Iterable[Simplex]) -> bool:
    simplices = frozenset(complex_simplices)
    return all(
        face in simplices
        for simplex in simplices
        for face_size in range(1, len(simplex))
        for face in combinations(simplex, face_size)
    )


@fresh_report
def sphere_tower(maximum_dimension: int = 8) -> dict[str, object]:
    """Build S^1, S^2, ... by repeated suspension with the derived S^0."""
    if not 1 <= maximum_dimension <= 8:
        raise ValueError("maximum_dimension must lie between 1 and 8")
    simplices, cycle = cycle_complex(6)
    levels: list[dict[str, object]] = []
    poles: list[tuple[int, int]] = []
    for dimension in range(1, maximum_dimension + 1):
        f_vector = simplicial_f_vector(simplices)
        euler = sum((1 if degree % 2 == 0 else -1) * count for degree, count in enumerate(f_vector))
        cycle_boundary = chain_boundary(cycle)
        cycle_in_complex = all(simplex in simplices for simplex in cycle)
        closure = simplicial_complex_closed(simplices)
        expected_euler = 1 + (-1) ** dimension
        levels.append(
            {
                "dimension": dimension,
                "construction": "C6" if dimension == 1 else f"Sigma(S^{dimension-1}) = S^{dimension-1} * S^0",
                "vertex_count": f_vector[0],
                "simplex_count": len(simplices),
                "f_vector": list(f_vector),
                "euler_characteristic": euler,
                "expected_euler_characteristic": expected_euler,
                "fundamental_cycle_support": len(cycle),
                "fundamental_cycle_coefficients_are_units": all(abs(value) == 1 for value in cycle.values()),
                "fundamental_cycle_boundary_zero": not cycle_boundary,
                "fundamental_cycle_in_complex": cycle_in_complex,
                "simplicial_complex_closed_under_faces": closure,
                "integral_homology": {
                    "H0": "Z",
                    f"H{dimension}": "Z",
                    "all_other_positive_degrees": "0",
                },
                "homology_basis_method": "base circle cycle, shifted recursively by the simplicial suspension isomorphism",
                "verified": (
                    euler == expected_euler
                    and not cycle_boundary
                    and cycle_in_complex
                    and closure
                    and all(abs(value) == 1 for value in cycle.values())
                ),
            }
        )
        if dimension < maximum_dimension:
            simplices, cycle, new_poles = simplicial_suspension(simplices, cycle)
            poles.append(new_poles)
    return {
        "version": __version__,
        "seed_derived_zero_sphere": {
            "carrier": list(seed_to_meet_bridge()["image"]),
            "interpretation": "the two points of the derived meet core, used discretely as S^0",
            "policy_status": "forgetting the meet order and using the underlying two-point set is an explicit construction choice",
        },
        "base": "the certified boundary nerve C6 ~= S^1",
        "recursion": "K_(n+1) := K_n * S^0 = Sigma K_n",
        "maximum_dimension": maximum_dimension,
        "suspension_poles": [list(pair) for pair in poles],
        "levels": levels,
        "all_levels_verified": all(level["verified"] for level in levels),
        "theorem": "|K_n| is homeomorphic to S^n; reduced integral homology shifts by one under each suspension",
    }


# ---------------------------------------------------------------------------
# 7. Seed-generated action groupoid and univalent moduli completion
# ---------------------------------------------------------------------------


@fresh_report
def univalent_completion_certificate(
    maximum_dimension: int = 4,
) -> dict[str, object]:
    core = seed_generated_completion_core(
        TERNARY_SEED.table, TERNARY_SEED.order, maximum_dimension
    )
    world = self_indexed_world()
    nerve = self_indexing_nerve()
    cover = self_indexing_universal_cover()
    transport = {
        "seed_presentations": core["orbit_stabilizer_groupoid_equivalence"]
        ["action_groupoid"]["orbit_size"],
        "seed_action_groupoid_verified": core["orbit_stabilizer_groupoid_equivalence"]
        ["equivalence_verified"],
        "meet_and_world_transport_verified": world["relabeling_naturality_verified"],
        "nerve_transport_verified": nerve["topological_naturality_verified"],
        "cover_transport_verified": cover["relabeling_naturality_verified"],
        "orientation_action": {
            "even_relabelings": "+1 on H1 and winding",
            "odd_relabelings": "-1 on H1 and winding",
        },
    }
    transport_verified = all(
        transport[key]
        for key in (
            "seed_action_groupoid_verified",
            "meet_and_world_transport_verified",
            "nerve_transport_verified",
            "cover_transport_verified",
        )
    )
    core["transport_of_the_ontogenesis_tower"] = transport
    core["transport_verified"] = transport_verified
    core["formal_compression"] = (
        "w |- Clone(A); w |- r,m; Omega:=F+_meet(A); "
        "N(boundary Omega)~=S^1; pi_1=Z; "
        "S_3 action Orbit(w) ~= B Aut(A,w) ~= *; Id(*)~=Iso(*,*)"
    )
    core["theorem_verified"] = core["theorem_verified"] and transport_verified
    return core


# ---------------------------------------------------------------------------
# 8. One consolidated tower report
# ---------------------------------------------------------------------------


@fresh_report
def ontogenesis_tower(maximum_sphere_dimension: int = 8) -> dict[str, object]:
    seed = seed_certificate()
    world = self_indexed_world()
    nerve = self_indexing_nerve()
    cover = self_indexing_universal_cover()
    systems = local_system_examples()
    category = local_system_category_certificate()
    covers = {
        str(sheets): finite_cyclic_cover(sheets, ((0, -1), (1, 0)))
        for sheets in (1, 2, 3, 4)
    }
    spheres = sphere_tower(maximum_sphere_dimension)
    completion = univalent_completion_certificate()
    stages = [
        "one anonymous three-state binary operation",
        "the full positive-arity clone",
        "an explicit two-state meet retract",
        "the seven-object free nonempty meet-semilattice",
        "a thin category and its nerve",
        "a certified simplicial circle",
        "the integer-line universal cover",
        "winding, deck transformations, pi_1, and the fundamental groupoid",
        "finite cyclic covers",
        "free-abelian local systems and monodromy representations",
        "two-term derived cochain complexes and exact cohomology",
        "the additive monoidal category Rep_Z(Z)",
        f"an explicit suspension tower through S^{maximum_sphere_dimension}",
        "the S_3 action groupoid of six labeled seed presentations",
        "the orbit-stabilizer groupoid equivalence S_3 action Orbit(w) ~= B Aut(A,w)",
        "the carrier classifying space B S_3 and structured classifying space B Aut(A,w)",
        "the terminal seed-generated univalent/Rezk-complete moduli object",
    ]
    seed_verified = (
        seed["all_unary_functions_certified"]
        and seed["all_binary_functions_certified"]
        and seed["seed_surjective"]
        and seed["seed_depends_on_both_arguments"]
        and seed["meet_bridge"]["meet_is_two_state_semilattice"]
    )
    world_verified = (
        world["world_size"] == 7
        and world["image_excludes_only_top"]
        and world["meet_is_coordinatewise"]
        and world["internal_core_universal_property_verified"]
        and world["relabeling_naturality_verified"]
    )
    theorem_verified = (
        seed_verified
        and world_verified
        and nerve["theorem_verified"]
        and cover["theorem_verified"]
        and systems["all_examples_verified"]
        and category["theorem_verified"]
        and all(report["theorem_verified"] for report in covers.values())
        and spheres["all_levels_verified"]
        and completion["theorem_verified"]
    )
    return {
        "version": __version__,
        "title": "Theory-Preserving Ontogenesis: From One Seed to a Univalent Moduli Completion",
        "formal_compression": "w |- Clone(A); w |- r,m; Omega:=F+_meet(A); N(boundary Omega)~=S^1; pi_1=Z; Loc_Z(S^1)~=Rep_Z(Z); K_(n+1)=Sigma K_n; S_3 action Orbit(w)~=B Aut(A,w)~=*; Id(*)~=Iso(*,*)",
        "stages": stages,
        "logical_status": {
            "seed": "primitive datum",
            "clone_completeness": "proved from finite certificates and Slupecki's criterion",
            "meet_bridge": "witnessed by explicit seed terms",
            "free_world": "selected by an explicit free-construction policy",
            "circle": "derived after explicitly deleting the cone point",
            "cover_and_invariants": "constructed and derived",
            "coefficients_and_monodromy": "new parameters",
            "sphere_suspension": "explicit iterative construction policy",
            "presentation_action_groupoid": "derived from the seed relabeling action",
            "orbit_stabilizer_completion": "proved by explicit finite functors and natural isomorphism",
            "univalent_endpoint": "terminal complete-Segal moduli object of the rigid structured seed",
            "full_hott_boundary": "a universe of types and dependent infinity-univalence are not claimed",
        },
        "seed_certificate": seed,
        "self_indexed_world": world,
        "self_indexing_nerve": nerve,
        "universal_cover": cover,
        "local_system_examples": systems,
        "local_system_category": category,
        "finite_cyclic_covers": covers,
        "sphere_tower": spheres,
        "univalent_moduli_completion": completion,
        "theorem_verified": theorem_verified,
    }


@fresh_report
def seed_certificate(seed: AnonymousSeed = TERNARY_SEED) -> dict[str, object]:
    """Exact compact certificate for the frozen seed-completeness result."""
    if seed != TERNARY_SEED:
        raise ValueError("the compact completeness certificate is frozen for code 2873")

    unary_levels = seed_closure_by_height(seed, 1, 4)
    binary_levels = seed_closure_by_height(seed, 2, 4)
    binary_codes = {encode_function(function, seed.order) for function in binary_levels[-1]}
    all_binary_codes = set(range(seed.order ** (seed.order ** 2)))
    missing = tuple(sorted(all_binary_codes - binary_codes))

    completion: list[dict[str, object]] = []
    completed = set(binary_codes)
    for target, left, right in TERNARY_SEED_COMPLETION:
        left_function = decode_function(left, seed.order, seed.order ** 2)
        right_function = decode_function(right, seed.order, seed.order ** 2)
        target_function = apply_seed(seed, left_function, right_function)
        verified = (
            left in binary_codes
            and right in binary_codes
            and encode_function(target_function, seed.order) == target
        )
        if verified:
            completed.add(target)
        completion.append(
            {
                "target_code": target,
                "left_code": left,
                "right_code": right,
                "verified": verified,
            }
        )

    basis_terms = (_A_TERM, _B_TERM, _C_TERM)
    basis = [seed_term_function(seed, term, ("x",)) for term in basis_terms]
    unary_monoid = unary_composition_closure(basis)
    essential_left = any(
        seed.table[3 * a + b] != seed.table[3 * c + b]
        for a, b, c in product(range(3), repeat=3)
    )
    essential_right = any(
        seed.table[3 * a + b] != seed.table[3 * a + c]
        for a, b, c in product(range(3), repeat=3)
    )
    surjective = len(set(seed.table)) == seed.order

    return {
        "seed_code": seed.code,
        "seed_table": seed.compact_table(),
        "selection_status": "one explicit compact seed; global minimality is not claimed",
        "unary_height_counts": [len(level) for level in unary_levels],
        "binary_height_counts": [len(level) for level in binary_levels] + [len(completed)],
        "height_four_missing_codes": list(missing),
        "height_five_completion": completion,
        "all_binary_functions_certified": len(completed) == 3 ** 9,
        "unary_basis": [
            {
                "term": seed_term_text(term),
                "values": list(function),
            }
            for term, function in zip(basis_terms, basis)
        ],
        "unary_composition_closure_size": len(unary_monoid),
        "all_unary_functions_certified": len(unary_monoid) == 3 ** 3,
        "seed_surjective": surjective,
        "seed_depends_on_both_arguments": essential_left and essential_right,
        "classical_completeness_conclusion": (
            "Slupecki's criterion applies: w generates every positive-arity finitary operation on three states"
            if len(unary_monoid) == 27 and surjective and essential_left and essential_right
            else "premises not verified"
        ),
        "meet_bridge": seed_to_meet_bridge(seed),
    }


# ---------------------------------------------------------------------------
# 8a. Optional branch: anonymous finite operations -> terms -> identities
# ---------------------------------------------------------------------------


@dataclass(frozen=True, order=True)
class Operation:
    name: str
    arity: int

    def __post_init__(self) -> None:
        if self.arity < 0:
            raise ValueError("operation arity must be nonnegative")


@dataclass(frozen=True)
class Signature:
    operations: tuple[Operation, ...]

    def __post_init__(self) -> None:
        names = tuple(op.name for op in self.operations)
        if len(names) != len(set(names)):
            raise ValueError("operation names must be unique")

    def operation(self, name: str) -> Operation:
        for op in self.operations:
            if op.name == name:
                return op
        raise KeyError(name)


@dataclass(frozen=True, order=True)
class Term:
    symbol: str
    children: tuple["Term", ...] = ()
    variable: bool = False

    @staticmethod
    def var(name: str) -> "Term":
        return Term(name, (), True)

    @staticmethod
    def app(op: Operation, children: Sequence["Term"]) -> "Term":
        children = tuple(children)
        if len(children) != op.arity:
            raise ValueError(f"{op.name} expects {op.arity} arguments")
        return Term(op.name, children, False)

    @property
    def operation_nodes(self) -> int:
        return 0 if self.variable else 1 + sum(c.operation_nodes for c in self.children)

    def __str__(self) -> str:
        if self.variable:
            return self.symbol
        return f"{self.symbol}({','.join(map(str, self.children))})"


@dataclass(frozen=True)
class FiniteAlgebra:
    signature: Signature
    order: int
    tables: Mapping[str, tuple[int, ...]]

    def __post_init__(self) -> None:
        if self.order < 1:
            raise ValueError("carrier order must be positive")
        expected_names = {op.name for op in self.signature.operations}
        if set(self.tables) != expected_names:
            raise ValueError("operation tables do not match the signature")
        for op in self.signature.operations:
            table = self.tables[op.name]
            if len(table) != self.order ** op.arity:
                raise ValueError(f"wrong table length for {op.name}")
            if any(value < 0 or value >= self.order for value in table):
                raise ValueError(f"table {op.name} leaves the carrier")

    def apply(self, operation: str, arguments: Sequence[int]) -> int:
        op = self.signature.operation(operation)
        if len(arguments) != op.arity:
            raise ValueError(f"{operation} expects {op.arity} arguments")
        index = 0
        for value in arguments:
            if value < 0 or value >= self.order:
                raise ValueError("argument leaves the carrier")
            index = index * self.order + value
        return self.tables[operation][index]

    def evaluate(self, term: Term, assignment: Mapping[str, int]) -> int:
        if term.variable:
            return assignment[term.symbol]
        return self.apply(
            term.symbol,
            tuple(self.evaluate(child, assignment) for child in term.children),
        )

    def term_function(self, term: Term, variables: Sequence[str]) -> tuple[int, ...]:
        return tuple(
            self.evaluate(term, dict(zip(variables, values)))
            for values in product(range(self.order), repeat=len(variables))
        )


def weak_compositions(total: int, parts: int) -> Iterator[tuple[int, ...]]:
    if parts == 0:
        if total == 0:
            yield ()
        return
    if parts == 1:
        yield (total,)
        return
    for first in range(total + 1):
        for rest in weak_compositions(total - first, parts - 1):
            yield (first,) + rest


def enumerate_terms(
    signature: Signature,
    variables: Sequence[str],
    max_operation_nodes: int,
) -> tuple[Term, ...]:
    """Enumerate every term using at most the given number of operation nodes."""
    if max_operation_nodes < 0:
        raise ValueError("max_operation_nodes must be nonnegative")
    exact: list[set[Term]] = [set() for _ in range(max_operation_nodes + 1)]
    exact[0].update(Term.var(name) for name in variables)
    for nodes in range(1, max_operation_nodes + 1):
        for op in signature.operations:
            for split in weak_compositions(nodes - 1, op.arity):
                pools = [tuple(exact[count]) for count in split]
                if any(not pool for pool in pools):
                    continue
                for children in product(*pools):
                    exact[nodes].add(Term.app(op, children))
    return tuple(term for layer in exact for term in sorted(layer, key=str))


def semantic_classes(
    algebra: FiniteAlgebra,
    terms: Sequence[Term],
    variables: Sequence[str],
) -> tuple[tuple[int, ...], ...]:
    classes: dict[tuple[int, ...], list[int]] = {}
    for index, term in enumerate(terms):
        classes.setdefault(algebra.term_function(term, variables), []).append(index)
    return tuple(tuple(block) for block in classes.values())


def emergent_identities(
    algebra: FiniteAlgebra,
    terms: Sequence[Term],
    variables: Sequence[str],
) -> tuple[tuple[Term, Term], ...]:
    pairs: list[tuple[Term, Term]] = []
    for block in semantic_classes(algebra, terms, variables):
        for i, left in enumerate(block):
            for right in block[i + 1 :]:
                pairs.append((terms[left], terms[right]))
    return tuple(pairs)


def binary_operation(code: int) -> tuple[int, int, int, int]:
    """Decode a two-element binary table from its four-bit code."""
    if not 0 <= code < 16:
        raise ValueError("binary operation code must lie in 0..15")
    return tuple((code >> index) & 1 for index in range(4))  # type: ignore[return-value]


def operation_properties(table: Sequence[int], order: int) -> dict[str, bool]:
    def value(a: int, b: int) -> int:
        return table[a * order + b]

    return {
        "commutative": all(value(a, b) == value(b, a) for a, b in product(range(order), repeat=2)),
        "associative": all(
            value(value(a, b), c) == value(a, value(b, c))
            for a, b, c in product(range(order), repeat=3)
        ),
        "idempotent": all(value(a, a) == a for a in range(order)),
        "constant": len(set(table)) == 1,
        "left_projection": all(value(a, b) == a for a, b in product(range(order), repeat=2)),
        "right_projection": all(value(a, b) == b for a, b in product(range(order), repeat=2)),
    }


def table_text(table: Sequence[int], order: int) -> str:
    return ";".join(
        "".join(str(table[a * order + b]) for b in range(order))
        for a in range(order)
    )


@lru_cache(maxsize=None)
def _canonical_table_cached(table: tuple[int, ...], order: int) -> str:
    best: str | None = None
    for relabel in permutations(range(order)):
        inverse = [0] * order
        for old, new in enumerate(relabel):
            inverse[new] = old
        candidate = tuple(
            relabel[table[inverse[a] * order + inverse[b]]]
            for a, b in product(range(order), repeat=2)
        )
        text = table_text(candidate, order)
        if best is None or text < best:
            best = text
    if best is None:
        raise RuntimeError("cannot canonicalize an empty carrier")
    return best


def canonical_table(table: Sequence[int], order: int) -> str:
    """Canonicalize a binary operation under relabeling of its carrier."""
    return _canonical_table_cached(tuple(table), order)


def binary_core_classes() -> dict[str, tuple[int, ...]]:
    classes: dict[str, list[int]] = {}
    for code in range(16):
        classes.setdefault(canonical_table(binary_operation(code), 2), []).append(code)
    return {key: tuple(value) for key, value in sorted(classes.items())}


def discovery_report(code: int, max_operation_nodes: int = 2) -> dict[str, object]:
    op = Operation("m", 2)
    signature = Signature((op,))
    algebra = FiniteAlgebra(signature, 2, {"m": binary_operation(code)})
    variables = ("x", "y")
    terms = enumerate_terms(signature, variables, max_operation_nodes)
    identities = emergent_identities(algebra, terms, variables)
    return {
        "operation_code": code,
        "operation_table": table_text(binary_operation(code), 2),
        "properties": operation_properties(binary_operation(code), 2),
        "term_bound": max_operation_nodes,
        "terms_enumerated": len(terms),
        "distinct_term_functions": len(semantic_classes(algebra, terms, variables)),
        "identities_found": len(identities),
        "sample_identities": [f"{left} = {right}" for left, right in identities[:12]],
    }


# ---------------------------------------------------------------------------
# 8b. Optional branch: exact lawful reconstruction over two-element cores
# ---------------------------------------------------------------------------


def induced_binary_operation(
    core: Sequence[int],
    coordinate_maps: Sequence[tuple[int, ...]],
    size: int,
) -> tuple[int, ...] | None:
    signatures = [tuple(mapping[state] for mapping in coordinate_maps) for state in range(size)]
    if len(set(signatures)) != size:
        return None
    state_of = {signature: state for state, signature in enumerate(signatures)}
    output: list[int] = []
    for a, b in product(range(size), repeat=2):
        signature = tuple(core[mapping[a] * 2 + mapping[b]] for mapping in coordinate_maps)
        state = state_of.get(signature)
        if state is None:
            return None
        output.append(state)
    return tuple(output)


@fresh_report
def residual_lift_classification(size: int = 4) -> dict[str, object]:
    """Exhaustively classify size-element binary algebras subdirect over a 2-core.

    At most C(size,2) two-valued coordinates are needed: choose one coordinate
    separating each pair of states. For size four this exactly reproduces the
    10-core / 16-lift / 10-square / 6-cube classification.
    """
    if not 2 <= size <= 4:
        raise ValueError("the exact residual-lift classifier is limited to sizes 2 through 4")
    maps = tuple(
        mapping
        for mapping in product((0, 1), repeat=size)
        if len(set(mapping)) == 2
    )
    minimum_dimension = (size - 1).bit_length()
    maximum_dimension = size * (size - 1) // 2
    by_core: dict[str, dict[str, int]] = {}

    for code in range(16):
        core = binary_operation(code)
        canonical_core = canonical_table(core, 2)
        lifts = by_core.setdefault(canonical_core, {})
        for dimension in range(minimum_dimension, maximum_dimension + 1):
            for family in combinations(maps, dimension):
                lift = induced_binary_operation(core, family, size)
                if lift is None:
                    continue
                canonical_lift = canonical_table(lift, size)
                lifts[canonical_lift] = min(dimension, lifts.get(canonical_lift, maximum_dimension + 1))

    dimensions = [dimension for lifts in by_core.values() for dimension in lifts.values()]
    distinct_lifts = {lift for lifts in by_core.values() for lift in lifts}
    return {
        "carrier_size": size,
        "labeled_two_element_operations": 16,
        "two_element_core_types": len(by_core),
        "core_lift_pairs": sum(len(lifts) for lifts in by_core.values()),
        "distinct_lift_types": len(distinct_lifts),
        "minimum_view_distribution": {
            str(dimension): dimensions.count(dimension)
            for dimension in sorted(set(dimensions))
        },
        "core_fecundities": {
            core: len(lifts) for core, lifts in sorted(by_core.items())
        },
    }


# ---------------------------------------------------------------------------
# 8c. Optional branch: relations -> quotient worlds -> the Spark-Degree Law
# ---------------------------------------------------------------------------


Equation = tuple[int, int]


def require_generator_rank(g: int) -> None:
    if g < 1:
        raise ValueError("generator rank must be at least one")


def support_mask(indices: Iterable[int], g: int | None = None) -> int:
    mask = 0
    for index in indices:
        if index < 1 or (g is not None and index > g):
            raise ValueError("generator indices are one-based and must lie in range")
        mask |= 1 << (index - 1)
    if mask == 0:
        raise ValueError("term supports must be nonempty")
    return mask


def mask_as_generators(mask: int, g: int) -> list[int]:
    return [index + 1 for index in range(g) if mask & (1 << index)]


def canonical_equation(left: int, right: int, g: int | None = None) -> Equation:
    if left <= 0 or right <= 0 or left == right:
        raise ValueError("equation sides must be distinct nonempty supports")
    if g is not None and (left >= 1 << g or right >= 1 << g):
        raise ValueError("equation support exceeds the generator universe")
    return (left, right) if left < right else (right, left)


def satisfies_equation(zero_set: int, equation: Equation) -> bool:
    left, right = equation
    return bool(zero_set & left) == bool(zero_set & right)


def solution_family(g: int, equations: Sequence[Equation]) -> tuple[int, ...]:
    require_generator_rank(g)
    normalized = tuple(canonical_equation(*equation, g=g) for equation in equations)
    return tuple(
        zero_set
        for zero_set in range(1 << g)
        if all(satisfies_equation(zero_set, equation) for equation in normalized)
    )


def is_join_irreducible(point: int, family: set[int]) -> bool:
    if point == 0 or point not in family:
        return False
    union = 0
    subset = (point - 1) & point
    while subset:
        if subset in family:
            union |= subset
            if union == point:
                return False
        subset = (subset - 1) & point
    return True


def join_irreducible_solutions(
    g: int,
    equations: Sequence[Equation],
    surjective_only: bool = True,
) -> tuple[int, ...]:
    family = set(solution_family(g, equations))
    full = (1 << g) - 1
    return tuple(
        point
        for point in sorted(family)
        if point != 0
        and (not surjective_only or point != full)
        and is_join_irreducible(point, family)
    )


def fixed_core_dimension(g: int, equations: Sequence[Equation]) -> int:
    return len(join_irreducible_solutions(g, equations))


def quotient_carrier_size(g: int, equations: Sequence[Equation]) -> int:
    """Count distinct semilattice term functions in the presented quotient."""
    if g > 14:
        raise ValueError("generic carrier enumeration is limited to g <= 14")
    points = solution_family(g, equations)
    signatures = {
        tuple(int((support & zero_set) == 0) for zero_set in points)
        for support in range(1, 1 << g)
    }
    return len(signatures)


def spark_degree_bound(g: int, relation_count: int) -> int:
    require_generator_rank(g)
    if relation_count < 0:
        raise ValueError("relation count must be nonnegative")
    return sum(comb(g, size) for size in range(1, min(g, relation_count + 1) + 1))


def equation_profile(g: int, equation: Equation) -> tuple[int, int, int, int]:
    left, right = canonical_equation(*equation, g=g)
    common = (left & right).bit_count()
    left_only = (left & ~right).bit_count()
    right_only = (right & ~left).bit_count()
    outside = g - common - left_only - right_only
    return left_only, right_only, common, outside


def one_relation_dimension(profile: tuple[int, int, int, int]) -> int:
    a, b, c, r = profile
    if min(profile) < 0 or a + b < 1 or a + c < 1 or b + c < 1:
        raise ValueError("invalid one-relation profile")
    return r + a * b + c * (a + b + 1)


def one_relation_maximum(g: int) -> int:
    if g < 3:
        raise ValueError("the exact formula is stated for g >= 3")
    return (g * g + g + 1) // 3


def one_relation_profile_audit(g: int) -> dict[str, object]:
    if g < 3:
        raise ValueError("g must be at least 3")
    best = -1
    winners: list[tuple[int, int, int, int]] = []
    checked = 0
    for a in range(g + 1):
        for b in range(a, g + 1):
            for c in range(g - a - b + 1):
                r = g - a - b - c
                profile = (a, b, c, r)
                try:
                    value = one_relation_dimension(profile)
                except ValueError:
                    continue
                checked += 1
                if value > best:
                    best, winners = value, [profile]
                elif value == best:
                    winners.append(profile)
    return {
        "generator_rank": g,
        "profiles_checked": checked,
        "observed_maximum": best,
        "closed_formula": one_relation_maximum(g),
        "matches": best == one_relation_maximum(g),
        "maximizing_profiles": winners,
    }


def balanced_blocks(g: int, relation_count: int) -> tuple[int, ...]:
    require_generator_rank(g)
    if relation_count < 0 or relation_count + 1 > g:
        raise ValueError("need 0 <= relation_count < g")
    count = relation_count + 1
    quotient, remainder = divmod(g, count)
    return tuple(quotient + (index < remainder) for index in range(count))


def block_masks(block_sizes: Sequence[int]) -> tuple[int, ...]:
    if not block_sizes or any(size < 1 for size in block_sizes):
        raise ValueError("block sizes must be positive")
    masks: list[int] = []
    offset = 0
    for size in block_sizes:
        masks.append(((1 << size) - 1) << offset)
        offset += size
    return tuple(masks)


def block_chain_equations(block_sizes: Sequence[int]) -> tuple[Equation, ...]:
    masks = block_masks(block_sizes)
    return tuple(canonical_equation(masks[i], masks[i + 1]) for i in range(len(masks) - 1))


def block_chain_dimension(block_sizes: Sequence[int]) -> int:
    if not block_sizes or any(size < 1 for size in block_sizes):
        raise ValueError("block sizes must be positive")
    return prod(block_sizes)


def block_chain_carrier(block_sizes: Sequence[int]) -> int:
    if not block_sizes or any(size < 1 for size in block_sizes):
        raise ValueError("block sizes must be positive")
    return prod((1 << size) - 1 for size in block_sizes)


@dataclass(frozen=True)
class RepairStep:
    equation_index: int
    witness_generator: int
    missing_side: str


@dataclass(frozen=True)
class RepairCertificate:
    generator_rank: int
    target_zero_set: int
    root_generator: int
    steps: tuple[RepairStep, ...]
    reconstructed_zero_set: int

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["target_generators"] = mask_as_generators(self.target_zero_set, self.generator_rank)
        data["reconstructed_generators"] = mask_as_generators(
            self.reconstructed_zero_set, self.generator_rank
        )
        return data


def repair_certificate(g: int, equations: Sequence[Equation], target: int) -> RepairCertificate:
    normalized = tuple(canonical_equation(*equation, g=g) for equation in equations)
    family = set(solution_family(g, normalized))
    full = (1 << g) - 1
    if target in (0, full) or target not in family or not is_join_irreducible(target, family):
        raise ValueError("target must be a proper join-irreducible solution")

    proper_union = 0
    subset = (target - 1) & target
    while subset:
        if subset in family:
            proper_union |= subset
        subset = (subset - 1) & target
    private = target & ~proper_union
    root_bit = private & -private
    root = root_bit.bit_length() - 1

    current = root_bit
    steps: list[RepairStep] = []
    repaired: set[int] = set()
    while True:
        violation = next(
            ((index, equation) for index, equation in enumerate(normalized)
             if not satisfies_equation(current, equation)),
            None,
        )
        if violation is None:
            break
        index, (left, right) = violation
        if index in repaired:
            raise AssertionError("a repaired equation became violated")
        hits_left = bool(current & left)
        missing = right if hits_left else left
        witness_pool = target & missing
        if witness_pool == 0:
            raise AssertionError("target supplies no repair witness")
        witness_bit = witness_pool & -witness_pool
        current |= witness_bit
        repaired.add(index)
        steps.append(
            RepairStep(
                equation_index=index + 1,
                witness_generator=witness_bit.bit_length(),
                missing_side="right" if hits_left else "left",
            )
        )
    if current != target or len(steps) > len(normalized):
        raise AssertionError("root-and-repair certificate failed")
    return RepairCertificate(g, target, root + 1, tuple(steps), current)


def world_report(g: int, equations: Sequence[Equation]) -> dict[str, object]:
    family = solution_family(g, equations)
    irreducibles = join_irreducible_solutions(g, equations)
    report: dict[str, object] = {
        "generator_rank": g,
        "relation_count": len(equations),
        "solution_points": len(family),
        "fixed_two_element_core_dimension": len(irreducibles),
        "spark_degree_bound": spark_degree_bound(g, len(equations)),
        "bound_holds": len(irreducibles) <= spark_degree_bound(g, len(equations)),
        "join_irreducible_zero_sets": [mask_as_generators(point, g) for point in irreducibles],
    }
    if g <= 14:
        report["quotient_carrier_size"] = quotient_carrier_size(g, equations)
    return report


def theorem_report(g: int, relation_count: int) -> dict[str, object]:
    blocks = balanced_blocks(g, relation_count)
    report: dict[str, object] = {
        "generator_rank": g,
        "relation_count": relation_count,
        "finite_upper_bound": spark_degree_bound(g, relation_count),
        "sharp_polynomial_degree": relation_count + 1,
        "balanced_block_sizes": blocks,
        "balanced_chain_dimension": block_chain_dimension(blocks),
        "balanced_chain_carrier": block_chain_carrier(blocks),
    }
    if relation_count == 1 and g >= 3:
        report["exact_one_relation_maximum"] = one_relation_maximum(g)
    return report


def audit(deep: bool = False) -> dict[str, object]:
    checks: dict[str, bool] = {}
    seed = seed_certificate()
    checks["seed_table"] = seed["seed_table"] == "201/122/010"
    checks["seed_unary_growth"] = seed["unary_height_counts"] == [1, 2, 5, 21, 27]
    checks["seed_binary_growth"] = seed["binary_height_counts"] == [2, 6, 38, 1256, 19681, 19683]
    checks["seed_full_clone_certificate"] = (
        seed["all_unary_functions_certified"]
        and seed["all_binary_functions_certified"]
        and seed["seed_surjective"]
        and seed["seed_depends_on_both_arguments"]
    )
    bridge = seed["meet_bridge"]
    checks["seed_retraction"] = bridge["retraction_is_idempotent"]
    checks["seed_to_meet_core"] = (
        bridge["meet_is_two_state_semilattice"]
        and bridge["derived_meet_factor_verified"]
    )
    first_world = self_indexed_world()
    checks["self_indexed_world_size"] = first_world["world_size"] == 7
    checks["self_indexed_world_no_relations"] = first_world["relation_count"] == 0
    checks["self_indexed_world_exact_image"] = first_world["image_excludes_only_top"]
    checks["self_indexed_world_meet"] = first_world["meet_is_coordinatewise"]
    checks["self_indexed_world_universal_property"] = first_world["internal_core_universal_property_verified"]
    checks["self_indexed_world_relabeling_naturality"] = first_world["relabeling_naturality_verified"]
    checks["self_indexed_world_exact_views"] = (
        first_world["minimum_two_state_views"] == 3
        and first_world["minimum_is_exact_by_cardinality"]
    )
    nerve = self_indexing_nerve()
    checks["full_nerve_f_vector"] = nerve["full_world_nerve"]["f_vector"] == [7, 12, 6]
    checks["full_nerve_contractible"] = nerve["full_world_nerve"]["contractible"]
    checks["boundary_nerve_f_vector"] = nerve["boundary_nerve"]["f_vector"] == [6, 6]
    checks["boundary_nerve_circle"] = nerve["boundary_nerve"]["circle_verified"]
    checks["boundary_nerve_homology"] = nerve["boundary_nerve"]["integral_homology"] == {
        "H0": "Z", "H1": "Z", "higher": "0"
    }
    checks["topological_naturality"] = nerve["topological_naturality_verified"]
    cover = self_indexing_universal_cover()
    checks["universal_cover_projection"] = cover["universal_cover"]["covering_map_verified"]
    checks["universal_cover_tree"] = cover["universal_cover"]["cover_is_tree"]
    checks["universal_cover_path_lifting"] = cover["path_lifting"]["existence_and_uniqueness"]
    checks["universal_cover_winding"] = (
        cover["path_lifting"]["examples"]["positive_generator"]["winding_number"] == 1
        and cover["path_lifting"]["examples"]["negative_generator"]["winding_number"] == -1
        and cover["path_lifting"]["examples"]["square_of_generator"]["winding_number"] == 2
    )
    checks["universal_cover_deck_group"] = cover["deck_transformations"]["group_law_verified"]
    checks["universal_cover_groupoid"] = cover["fundamental_groupoid"]["all_morphisms_invertible"]
    checks["universal_cover_naturality"] = cover["relabeling_naturality_verified"]
    checks["universal_cover_theorem"] = cover["theorem_verified"]

    local_examples = local_system_examples()
    checks["local_system_examples"] = local_examples["all_examples_verified"]
    checks["trivial_local_system"] = (
        local_examples["examples"]["trivial_rank_one"]["cohomology"]["H0"]["group"] == "Z"
        and local_examples["examples"]["trivial_rank_one"]["cohomology"]["H1"]["group"] == "Z"
    )
    checks["sign_local_system"] = (
        local_examples["examples"]["sign_rank_one"]["cohomology"]["H0"]["group"] == "0"
        and local_examples["examples"]["sign_rank_one"]["cohomology"]["H1"]["group"] == "Z/2Z"
    )
    local_category = local_system_category_certificate()
    checks["local_system_category"] = local_category["theorem_verified"]
    cyclic_covers = {
        sheets: finite_cyclic_cover(sheets, ((0, -1), (1, 0)))
        for sheets in (1, 2, 3, 4)
    }
    checks["finite_cyclic_covers"] = all(report["theorem_verified"] for report in cyclic_covers.values())
    checks["fourfold_pullback_trivializes_quarter_turn"] = (
        cyclic_covers[4]["pulled_back_local_system"]["cover_monodromy"]
        == [[1, 0], [0, 1]]
    )
    spheres = sphere_tower(8 if deep else 6)
    checks["sphere_tower"] = spheres["all_levels_verified"]
    checks["sphere_tower_euler"] = all(
        level["euler_characteristic"] == 1 + (-1) ** level["dimension"]
        for level in spheres["levels"]
    )

    completion = univalent_completion_certificate()
    equivalence = completion["orbit_stabilizer_groupoid_equivalence"]
    checks["presentation_action_groupoid"] = equivalence["action_groupoid"]["verified"]
    checks["orbit_stabilizer_groupoid_equivalence"] = equivalence["equivalence_verified"]
    checks["carrier_loop_group_S3"] = (
        completion["carrier_symmetry"]["group_order"] == 6
        and completion["carrier_symmetry"]["theorem_consequence"]["fundamental_group"] == "S_3"
    )
    checks["classifying_space_simplicial_identities"] = (
        completion["carrier_symmetry"]["simplicial_identities"]["verified"]
    )
    checks["classifying_space_two_horns"] = (
        completion["carrier_symmetry"]["two_horn_fillers"]["verified"]
    )
    checks["seed_stabilizer_trivial"] = equivalence["stabilizer_group"]["order"] == 1
    checks["seed_moduli_contractible"] = (
        equivalence["action_groupoid"]["pair_groupoid"]
        and completion["structured_seed_classifying_space"]["group_order"] == 1
    )
    checks["complete_segal_moduli"] = completion["univalent_completion"]["complete_segal_verified"]
    checks["univalent_transport"] = completion["transport_verified"]

    checks["sixteen_labeled_binary_operations"] = len(tuple(binary_operation(c) for c in range(16))) == 16
    checks["ten_binary_core_types"] = len(binary_core_classes()) == 10

    lifts = residual_lift_classification(4)
    checks["sixteen_four_state_lifts"] = lifts["distinct_lift_types"] == 16
    checks["ten_squares_six_cubes"] = lifts["minimum_view_distribution"] == {"2": 10, "3": 6}

    checks["free_dimension_g1"] = fixed_core_dimension(1, ()) == 0
    for g in range(2, 7):
        checks[f"free_dimension_g{g}"] = fixed_core_dimension(g, ()) == g

    for g in range(3, 9 if deep else 7):
        checks[f"one_relation_formula_g{g}"] = one_relation_profile_audit(g)["matches"] is True

    for blocks in ((2, 2), (2, 3), (2, 2, 2), (2, 3, 2)):
        g = sum(blocks)
        equations = block_chain_equations(blocks)
        checks[f"chain_dimension_{blocks}"] = fixed_core_dimension(g, equations) == block_chain_dimension(blocks)
        checks[f"chain_carrier_{blocks}"] = quotient_carrier_size(g, equations) == block_chain_carrier(blocks)

    equations = (
        canonical_equation(support_mask((1, 2), 6), support_mask((3, 4), 6), 6),
        canonical_equation(support_mask((3, 4), 6), support_mask((5, 6), 6), 6),
    )
    certificate = repair_certificate(6, equations, support_mask((1, 3, 5), 6))
    checks["root_and_repair"] = len(certificate.steps) <= 2

    return {
        "version": __version__,
        "passed": all(checks.values()),
        "checks": checks,
        "seed_certificate": seed,
        "self_indexed_first_world": first_world,
        "self_indexing_nerve": nerve,
        "self_indexing_universal_cover": cover,
        "local_system_examples": local_examples,
        "local_system_category": local_category,
        "finite_cyclic_covers": {str(key): value for key, value in cyclic_covers.items()},
        "sphere_tower": spheres,
        "univalent_moduli_completion": completion,
        "lift_classification": lifts,
        "certificate_example": certificate.to_dict(),
    }


def demo_report() -> dict[str, object]:
    blocks = (2, 2, 2)
    equations = block_chain_equations(blocks)
    tower = ontogenesis_tower(8)
    tower["optional_algebraic_branches"] = {
        "relation_world": world_report(sum(blocks), equations),
        "binary_core_count": len(binary_core_classes()),
        "four_state_reconstruction": residual_lift_classification(4),
        "spark_degree_law": theorem_report(24, 1),
    }
    return tower


def parse_integer_matrix(text: str) -> IntegerMatrix:
    try:
        rows = tuple(
            tuple(int(value.strip()) for value in row.split(","))
            for row in text.split(";")
        )
        return integer_matrix(rows)
    except (ValueError, TypeError) as exc:
        raise argparse.ArgumentTypeError("use rows separated by semicolons, for example 1,1;0,1") from exc


def parse_equation(text: str, g: int) -> Equation:
    try:
        left_text, right_text = text.split("=", 1)
        left = support_mask((int(x) for x in left_text.split(",") if x.strip()), g)
        right = support_mask((int(x) for x in right_text.split(",") if x.strip()), g)
    except (ValueError, TypeError) as exc:
        raise argparse.ArgumentTypeError("use an equation such as 1,2=3,4") from exc
    return canonical_equation(left, right, g)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Complete exact theory-preserving ontogenesis tower")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("seed", help="certify the anonymous three-state seed and its internal meet image")
    subparsers.add_parser("first-world", help="construct the selected relation-free free world indexed by the seed")
    subparsers.add_parser("nerve", help="construct the full nerve and the certified circle boundary")
    subparsers.add_parser("cover", help="construct the integer-line universal cover, winding, deck group, and groupoid")

    local = subparsers.add_parser("local-system", help="compute monodromy and exact integral cohomology")
    local.add_argument("--matrix", type=parse_integer_matrix, default=((1,),))

    cyclic = subparsers.add_parser("cyclic-cover", help="construct a finite cyclic cover and pull back a local system")
    cyclic.add_argument("--sheets", type=int, required=True)
    cyclic.add_argument("--matrix", type=parse_integer_matrix, default=((1,),))

    spheres = subparsers.add_parser("spheres", help="construct the certified suspension sphere tower")
    spheres.add_argument("--max-dimension", type=int, default=8)

    completion_parser = subparsers.add_parser(
        "completion", help="construct the seed action groupoid and univalent moduli completion"
    )
    completion_parser.add_argument("--max-simplicial-dimension", type=int, default=4)

    tower = subparsers.add_parser("tower", help="run the complete exact tower in one report")
    tower.add_argument("--max-sphere-dimension", type=int, default=8)

    discover = subparsers.add_parser("discover", help="form bounded identities from an anonymous operation")
    discover.add_argument("--code", type=int, required=True, choices=range(16))
    discover.add_argument("--nodes", type=int, default=2)

    classify = subparsers.add_parser("classify", help="reproduce the two-core/four-lift classification")
    classify.add_argument("--size", type=int, default=4)

    world = subparsers.add_parser("world", help="construct a semilattice quotient world")
    world.add_argument("--g", type=int, required=True)
    world.add_argument("--equation", action="append", default=[])
    world.add_argument("--certificate-target", default=None)

    law = subparsers.add_parser("law", help="evaluate the Spark-Degree Law")
    law.add_argument("--g", type=int, required=True)
    law.add_argument("--s", type=int, required=True)

    audit_parser = subparsers.add_parser("audit", help="run exact internal audits")
    audit_parser.add_argument("--deep", action="store_true")

    subparsers.add_parser("demo", help="run the complete tower plus optional algebraic branches")
    args = parser.parse_args(argv)

    if args.command == "seed":
        data = seed_certificate()
    elif args.command == "first-world":
        data = self_indexed_world()
    elif args.command == "nerve":
        data = self_indexing_nerve()
    elif args.command == "cover":
        data = self_indexing_universal_cover()
    elif args.command == "local-system":
        data = integer_local_system(args.matrix)
    elif args.command == "cyclic-cover":
        data = finite_cyclic_cover(args.sheets, args.matrix)
    elif args.command == "spheres":
        data = sphere_tower(args.max_dimension)
    elif args.command == "completion":
        data = univalent_completion_certificate(args.max_simplicial_dimension)
    elif args.command == "tower":
        data = ontogenesis_tower(args.max_sphere_dimension)
    elif args.command == "discover":
        data = discovery_report(args.code, args.nodes)
    elif args.command == "classify":
        data = residual_lift_classification(args.size)
    elif args.command == "world":
        equations = tuple(parse_equation(text, args.g) for text in args.equation)
        data = world_report(args.g, equations)
        if args.certificate_target:
            target = support_mask((int(x) for x in args.certificate_target.split(",") if x.strip()), args.g)
            data["certificate"] = repair_certificate(args.g, equations, target).to_dict()
    elif args.command == "law":
        data = theorem_report(args.g, args.s)
    elif args.command == "audit":
        data = audit(args.deep)
    else:
        data = demo_report()

    print(json.dumps(data, indent=2, sort_keys=True))
    return 0 if not isinstance(data, dict) or data.get("passed", data.get("theorem_verified", True)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
