"""Lay out actual outline instances at design-unit origins."""

from dataclasses import dataclass

from glyphsplice.design.pens import resolve_pen
from glyphsplice.instances.renderer import Instance, InstanceGlyph, Unavailable


@dataclass(frozen=True)
class Placement:
    char: str
    index: int
    key: str | None
    x: float
    y: float
    advance: float
    kern: float
    shape: InstanceGlyph | None
    problem: str | None
    # The pen actually drawn and measured for this slot.  ``key`` stays the
    # original glyph identity used by Unicode lookup and directed kerning;
    # ``pen`` is the chosen alternate glyph when a weight rule is active.
    pen: str | None = None
    pen_rule: str | None = None


@dataclass(frozen=True)
class Proof:
    text: str
    weight: float
    units: int
    width: float
    line_count: int
    placements: tuple[Placement, ...]


def layout(instance: Instance, text: str) -> Proof:
    project = instance.project
    rules = getattr(project, "pen_rules", ())
    lookup = {glyph.char: key for key, glyph in project.glyphs.items() if glyph.char is not None}
    placements = []
    width = x = 0.0
    line = 0
    previous = None

    for index, char in enumerate(text):
        if char == "\n":
            width = max(width, x)
            line += 1
            x = 0.0
            previous = None
            continue
        key = lookup.get(char)
        shape = problem = None
        kern = 0.0
        pen_key = key
        pen_rule_id = None
        if key is None:
            advance = project.units / 2
            problem = f"No glyph at U+{ord(char):04X}."
        else:
            # The slot identity (key) is the original glyph: kerning pairs
            # and character lookup keep recognizing that glyph.  The drawn
            # pen and its advance come from the active weight-range setting.
            selection = resolve_pen(rules, key, instance.weight)
            pen_key = selection.pen
            pen_rule_id = selection.rule.id if selection.rule is not None else None
            advance = instance.advance(pen_key)
            if previous is not None:
                kern = instance.kern(previous, key)
            try:
                shape = instance.resolve(pen_key)
            except Unavailable as error:
                problem = str(error)
        x += kern
        placements.append(Placement(char, index, key, x, -line * project.units * 1.3,
                                    advance, kern, shape, problem,
                                    pen=pen_key, pen_rule=pen_rule_id))
        x += advance
        previous = key

    return Proof(text, instance.weight, project.units, max(width, x), line + 1, tuple(placements))
