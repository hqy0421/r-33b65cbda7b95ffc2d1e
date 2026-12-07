"""Weight-range pen substitutions.

A pen rule keeps the original glyph as the identity of a text slot (the
Unicode mapping and the directed kerning pairs still name that glyph) while,
inside a closed weight interval, the slot is drawn with a different glyph's
outline and metrics -- the designer's chosen alternate pen.

Two rules targeting the same original glyph must not have overlapping
intervals, and intervals that touch at an endpoint are also ambiguous: at the
shared weight either setting would claim the slot.  Such a pair is rejected
while rules are validated (project load and the editor).  Resolution of an
unvalidated rule set raises :class:`PenConflict` instead of ever applying two
pens to one slot.
"""

from dataclasses import dataclass, asdict
from math import isfinite

from .fields import array, real

PEN_RULES_KEY = "pen_rules"
MAX_PEN_RULES = 64


class PenConflict(ValueError):
    """Two pen settings claim the same glyph at the same weight."""


@dataclass(frozen=True)
class PenRule:
    """One weight-range substitution for one original glyph.

    ``glyph`` is the original glyph key that text lookup and kerning use;
    ``alternate`` is the chosen pen glyph whose outlines and advance are used
    while ``low <= weight <= high``.  Both bounds are inclusive.
    """

    id: str
    glyph: str
    alternate: str
    low: float
    high: float

    def covers(self, weight: float) -> bool:
        return self.low <= weight <= self.high

    def overlaps(self, other: "PenRule") -> bool:
        """Closed-interval overlap; touching endpoints count as overlap."""
        return max(self.low, other.low) <= min(self.high, other.high)

    def boundary(self, other: "PenRule") -> tuple[float, float]:
        """The shared weight span claimed by both rules (lo, hi)."""
        return max(self.low, other.low), min(self.high, other.high)

    def data(self) -> dict:
        return asdict(self)


# Descriptive aliases used by the workshop surfaces and external checks.
PenSetting = PenRule
WeightRangeRule = PenRule
ShapeRule = PenRule


@dataclass(frozen=True)
class PenSelection:
    """Which pen a single slot adopts at a weight."""

    original: str
    pen: str
    rule: PenRule | None

    @property
    def substituted(self) -> bool:
        return self.rule is not None and self.pen != self.original


def rule_name(value, title):
    """A glyph/rule name with the same rules as project object names."""
    if not isinstance(value, str) or not value.strip() or value.strip() != value:
        raise ValueError(f"{title} must be a nonempty name without surrounding spaces.")
    if any(ord(ch) < 32 or 0xD800 <= ord(ch) <= 0xDFFF or ord(ch) in (0xFFFE, 0xFFFF)
           for ch in value):
        raise ValueError(f"{title} cannot contain control characters or invalid Unicode.")
    if len(value) > 64:
        raise ValueError(f"{title} must be at most 64 characters.")
    return value


def parse_pen_rule(raw: dict, glyphs: dict | None = None) -> PenRule:
    if not isinstance(raw, dict) or set(raw) != {"id", "glyph", "alternate", "low", "high"}:
        raise ValueError("Pen rule requires: id, glyph, alternate, low, high.")
    rule_id = rule_name(raw["id"], "Pen rule name")
    target = rule_name(raw["glyph"], "Original glyph")
    alternate = rule_name(raw["alternate"], "Alternate pen")
    low = real(raw["low"], "Pen range start", 0, 1)
    high = real(raw["high"], "Pen range end", 0, 1)
    if low > high:
        raise ValueError(f"Pen rule {rule_id}: range start must not be after its end.")
    if glyphs is not None:
        if target not in glyphs:
            raise ValueError(f"Pen rule {rule_id}: no original glyph named {target}.")
        if alternate not in glyphs:
            raise ValueError(f"Pen rule {rule_id}: no alternate pen named {alternate}.")
        if target == alternate:
            raise ValueError(f"Pen rule {rule_id}: the alternate pen must differ from {target}.")
    return PenRule(rule_id, target, alternate, low, high)


def parse_pen_rules(raw, glyphs: dict | None = None) -> tuple[PenRule, ...]:
    items = array(raw, "Pen rules", MAX_PEN_RULES)
    rules = tuple(parse_pen_rule(item, glyphs) for item in items)
    return validate_pen_rules(rules, glyphs)


def rules_to_data(rules) -> list[dict]:
    return [rule.data() for rule in rules]


def pen_conflict_pairs(rules) -> list[tuple[PenRule, PenRule, float, float]]:
    """Return every conflicting pair as (rule_a, rule_b, shared_low, shared_high)."""
    conflicts = []
    ordered = tuple(rules)
    for i, left in enumerate(ordered):
        for right in ordered[i + 1:]:
            if left.glyph == right.glyph and left.overlaps(right):
                lo, hi = left.boundary(right)
                conflicts.append((left, right, lo, hi))
    return conflicts


def validate_pen_rules(rules, glyphs: dict | None = None) -> tuple[PenRule, ...]:
    """Validate names, references and mutual exclusivity of weight ranges.

    Raises ``ValueError`` (with a :class:`PenConflict` for range clashes) for
    any configuration where two settings could claim one glyph slot.
    """
    rules = tuple(rules)
    seen = set()
    for rule in rules:
        if not isinstance(rule, PenRule):
            raise ValueError("Pen rules must be PenRule values.")
        if rule.id in seen:
            raise ValueError(f"Duplicate pen rule name: {rule.id}")
        seen.add(rule.id)
        if not (isfinite(rule.low) and isfinite(rule.high)
                and 0 <= rule.low <= 1 and 0 <= rule.high <= 1 and rule.low <= rule.high):
            raise ValueError(f"Pen rule {rule.id}: weight range must stay within 0 to 1.")
        if glyphs is not None:
            if rule.glyph not in glyphs:
                raise ValueError(f"Pen rule {rule.id}: no original glyph named {rule.glyph}.")
            if rule.alternate not in glyphs:
                raise ValueError(f"Pen rule {rule.id}: no alternate pen named {rule.alternate}.")
            if rule.glyph == rule.alternate:
                raise ValueError(f"Pen rule {rule.id}: the alternate pen must differ from {rule.glyph}.")
    for left, right, lo, hi in pen_conflict_pairs(rules):
        span = f"{lo:g}" if lo == hi else f"{lo:g}–{hi:g}"
        raise PenConflict(
            f"Pen rules {left.id} and {right.id} both set {left.glyph} over weight "
            f"{span}: the boundary is ambiguous and the two settings cannot both apply. "
            "Give the two ranges a gap (or move the shared endpoint) so each weight has one pen."
        )
    return rules


def resolve_pen(rules, glyph: str, weight: float) -> PenSelection:
    """Choose the unique adopted pen for ``glyph`` at ``weight``.

    The original glyph key is always the slot identity; the returned ``pen``
    is the glyph actually drawn and measured.  Raises :class:`PenConflict` if
    more than one validated-style rule matches (the caller should have
    validated the set first).
    """
    matches = [rule for rule in rules
               if rule.glyph == glyph and rule.covers(weight)]
    if len(matches) > 1:
        ids = ", ".join(rule.id for rule in matches)
        raise PenConflict(
            f"Weight {weight:g} matches pen rules {ids} for {glyph}; "
            "ambiguous boundary settings cannot both be adopted."
        )
    rule = matches[0] if matches else None
    return PenSelection(glyph, rule.alternate if rule else glyph, rule)


# Friendly aliases for callers that prefer the verb phrasing.
choose_pen = resolve_pen
select_pen = resolve_pen
adopt_pen = resolve_pen


def pen_for_project(project, glyph: str, weight: float) -> PenSelection:
    return resolve_pen(getattr(project, PEN_RULES_KEY, ()), glyph, weight)


def pen_for_char(project, char: str, weight: float) -> PenSelection | None:
    """Resolve the pen adopted by a Unicode character slot at a weight.

    Character-to-glyph mapping is unchanged by pen rules: the rule targets
    the original glyph key that owns the character.
    """
    lookup = {glyph.char: key for key, glyph in project.glyphs.items() if glyph.char is not None}
    key = lookup.get(char)
    if key is None:
        return None
    return pen_for_project(project, key, weight)


def slot_pen_report(proof) -> tuple[dict, ...]:
    """Query which pen every placement of a laid-out proof adopted."""
    return tuple({
        "index": placement.index,
        "char": placement.char,
        "glyph": placement.key,
        "pen": placement.pen or placement.key,
        "pen_rule": placement.pen_rule,
        "substituted": bool(placement.pen_rule),
        "advance": placement.advance,
    } for placement in proof.placements)
