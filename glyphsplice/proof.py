"""Public compatibility entry for proof."""

from glyphsplice.proofing.placement import Placement, Proof, layout
from glyphsplice.design.pens import (
    PenConflict,
    PenRule,
    PenSelection,
    choose_pen,
    pen_for_char,
    pen_for_project,
    resolve_pen,
    slot_pen_report,
)
