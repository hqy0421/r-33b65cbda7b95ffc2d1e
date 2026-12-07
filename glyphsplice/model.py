"""Public compatibility entry for model."""

from glyphsplice.design.project import COORD_LIMIT, SAMPLE, Component, Glyph, Master, Project, load, name, number, point, read_master, save, unique
from glyphsplice.design.pens import (
    PenConflict,
    PenRule,
    PenSelection,
    choose_pen,
    parse_pen_rule,
    parse_pen_rules,
    resolve_pen,
    validate_pen_rules,
)
