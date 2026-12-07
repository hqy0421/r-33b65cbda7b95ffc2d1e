"""Weight-range pen substitutions: range selection, boundary exclusivity,
actual-pen advances, original glyph identity for lookup/kerning, and
queryable pen adoption in proofs and SVG exports."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from xml.etree import ElementTree as ET

from glyphsplice.design.project import SAMPLE, load, save, Project
from glyphsplice.design.pens import (
    PenConflict,
    PenRule,
    resolve_pen,
    slot_pen_report,
    validate_pen_rules,
)
from glyphsplice.inspection import coverage
from glyphsplice.instance import Instance
from glyphsplice.outlines.curves import Contour, Node
from glyphsplice.proof import layout
from glyphsplice.proofing import vector as export
from glyphsplice.proofing.press_svg import sheet_svg
from glyphsplice.proofing.specimens import defaults, typeset


SVG_NS = {"s": "http://www.w3.org/2000/svg"}


def box_glyph(key, char, advance_light, advance_heavy, width=120):
    """A tiny valid two-master glyph made of one square contour."""
    from glyphsplice.design.project import Glyph, Master

    def master(advance):
        points = ((0, 0), (width, 0), (width, 200), (0, 200))
        nodes = tuple(Node(f"p{i + 1}", point) for i, point in enumerate(points))
        return Master(advance, [Contour("box", nodes)], {}, [])

    return Glyph(key, char, {"Light": master(advance_light), "Heavy": master(advance_heavy)})


def mini_project(rules=()):
    glyphs = {
        "A": box_glyph("A", "A", 600, 640),
        "V": box_glyph("V", "V", 610, 671, width=100),
        "Aopen": box_glyph("Aopen", None, 650, 690),
        "Awide": box_glyph("Awide", None, 700, 740, width=160),
        "Valt": box_glyph("Valt", None, 590, 630, width=90),
    }
    kerning = {("A", "V"): (-70.0, -110.0)}
    return Project("Mini", 1000, ("Light", "Heavy"), glyphs, kerning, "AV", tuple(rules))


class PenRuleModelTests(unittest.TestCase):
    def setUp(self):
        self.font = load(SAMPLE)

    def test_closed_range_selects_alternate_inside_and_original_outside(self):
        rule = PenRule("a-light-open", "A", "Aopen", 0.0, 0.4)
        self.assertTrue(rule.covers(0.0) and rule.covers(0.4))
        self.assertFalse(rule.covers(0.4001))
        self.assertEqual(resolve_pen((rule,), "A", 0.2).pen, "Aopen")
        self.assertEqual(resolve_pen((rule,), "A", 0.4).pen, "Aopen")
        self.assertEqual(resolve_pen((rule,), "A", 0.5).pen, "A")
        selection = resolve_pen((rule,), "A", 0.2)
        self.assertTrue(selection.substituted)
        self.assertIsNone(resolve_pen((rule,), "V", 0.2).rule)

    def test_overlapping_and_touching_boundaries_are_rejected(self):
        mini = mini_project()
        overlapping = (PenRule("r1", "A", "Aopen", 0.0, 0.6),
                       PenRule("r2", "A", "Awide", 0.4, 1.0))
        with self.assertRaises(PenConflict):
            validate_pen_rules(overlapping, mini.glyphs)
        touching = (PenRule("r1", "A", "Aopen", 0.0, 0.5),
                    PenRule("r2", "A", "Awide", 0.5, 1.0))
        with self.assertRaisesRegex(PenConflict, "ambiguous"):
            validate_pen_rules(touching, mini.glyphs)
        with self.assertRaises(PenConflict):
            Project("Mini", 1000, ("Light", "Heavy"), mini.glyphs, {}, "A", touching)
        with self.assertRaises(PenConflict):
            resolve_pen(touching, "A", 0.5)

    def test_ranges_with_a_gap_and_rules_for_other_glyphs_are_valid(self):
        rules = (PenRule("light-a", "A", "Aopen", 0.0, 0.49),
                 PenRule("heavy-a", "A", "Aopen", 0.51, 1.0),
                 PenRule("light-v", "V", "Aopen", 0.0, 1.0))
        validated = validate_pen_rules(rules, self.font.glyphs)
        self.assertEqual(len(validated), 3)
        self.assertEqual(resolve_pen(rules, "A", 0.5).pen, "A")
        self.assertEqual(resolve_pen(rules, "A", 0.49).rule.id, "light-a")
        self.assertEqual(resolve_pen(rules, "A", 0.51).rule.id, "heavy-a")

    def test_duplicate_ids_and_unknown_glyphs_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate pen rule"):
            validate_pen_rules((PenRule("x", "A", "Aopen", 0, 1),
                               PenRule("x", "A", "Aopen", 0, 1)), self.font.glyphs)
        with self.assertRaisesRegex(ValueError, "no original glyph"):
            validate_pen_rules((PenRule("x", "Nope", "Aopen", 0, 1),), self.font.glyphs)
        with self.assertRaisesRegex(ValueError, "no alternate pen"):
            validate_pen_rules((PenRule("x", "A", "Nope", 0, 1),), self.font.glyphs)
        with self.assertRaisesRegex(ValueError, "differ"):
            validate_pen_rules((PenRule("x", "A", "A", 0, 1),), self.font.glyphs)

    def test_project_json_round_trip_and_conflicting_document_rejected(self):
        project = mini_project((PenRule("a-open", "A", "Aopen", 0.0, 0.4),))
        with TemporaryDirectory() as directory:
            path = Path(directory) / "pen.json"
            save(project, path)
            loaded = load(path)
            self.assertEqual(loaded, project)
            raw = json.loads(path.read_text(encoding="utf-8"))
            raw["pen_rules"].append({"id": "a-other", "glyph": "A", "alternate": "Awide",
                                      "low": 0.4, "high": 1.0})
            conflict_path = Path(directory) / "conflict.json"
            conflict_path.write_text(json.dumps(raw), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "ambiguous"):
                load(conflict_path)


class LayoutPenIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.font = load(SAMPLE)
        self.rule = PenRule("a-light-open", "A", "Aopen", 0.0, 0.4)
        self.font.pen_rules = validate_pen_rules((self.rule,), self.font.glyphs)

    def test_layout_draws_alternate_with_its_advance_but_original_kerning(self):
        proof = layout(Instance(self.font, 0.2), "AV")
        a, v = proof.placements
        # Slot identity stays the original A for character mapping and pairs.
        self.assertEqual(a.key, "A")
        self.assertEqual(a.pen, "Aopen")
        self.assertEqual(a.pen_rule, "a-light-open")
        self.assertAlmostEqual(a.advance, 656.0)  # Aopen Light 648 / Heavy 688 at .2
        self.assertEqual(a.shape, Instance(self.font, 0.2).resolve("Aopen"))
        # Kerning is the directed A -> V pair interpolated at the weight.
        self.assertAlmostEqual(v.kern, -78.0)   # -70 .. -110 at .2
        self.assertEqual(v.key, "V")
        self.assertEqual(v.pen, "V")
        # V origin = A's actual-pen advance plus the original A/V kern.
        self.assertAlmostEqual(v.x, 656.0 - 78.0)
        report = slot_pen_report(proof)
        self.assertEqual(report[0]["pen"], "Aopen")
        self.assertTrue(report[0]["substituted"])
        self.assertFalse(report[1]["substituted"])

    def test_outside_range_uses_original_metrics_and_position(self):
        proof = layout(Instance(self.font, 0.5), "AV")
        a, v = proof.placements
        self.assertEqual((a.key, a.pen, a.pen_rule), ("A", "A", None))
        self.assertAlmostEqual(a.advance, 640.0)
        self.assertAlmostEqual(v.x, 550.0)  # unchanged baseline behaviour

    def test_coverage_still_names_original_glyph_and_pair(self):
        result = coverage.specimen(self.font, 0.2, "AV")
        character = next(row for row in result["characters"] if row.value == "A")
        self.assertEqual(character.glyph, "A")
        self.assertEqual(character.pens, ("Aopen",))
        self.assertEqual(character.pen_rules, ("a-light-open",))
        self.assertEqual([(row.left, row.right) for row in result["pairs"]], [("A", "V")])
        self.assertAlmostEqual(result["pairs"][0].adjustment, -78.0)

    def test_unruled_project_keeps_original_placement_fields(self):
        plain = load(SAMPLE)
        proof = layout(Instance(plain, 0.5), "AVO?")
        self.assertEqual([(p.key, p.pen, p.pen_rule) for p in proof.placements[:3]],
                         [("A", "A", None), ("V", "V", None), ("O", "O", None)])

    def test_project_and_char_query_entries(self):
        project = mini_project((PenRule("a-open", "A", "Aopen", 0.0, 0.4),))
        selection = project.pen_at("A", 0.2)
        self.assertEqual(selection.pen, "Aopen")
        self.assertIsNone(project.pen_at("A", 0.5).rule)
        from glyphsplice.pens import pen_for_char
        self.assertEqual(pen_for_char(project, "A", 0.2).pen, "Aopen")
        self.assertIsNone(pen_for_char(project, "?", 0.2))
        from glyphsplice.proof import resolve_pen as proof_resolve
        self.assertEqual(proof_resolve(project.pen_rules, "A", 0.1).pen, "Aopen")


class ExportPenMarkersTests(unittest.TestCase):
    def setUp(self):
        self.font = load(SAMPLE)
        self.rule = PenRule("a-light-open", "A", "Aopen", 0.0, 0.4)
        self.font.pen_rules = validate_pen_rules((self.rule,), self.font.glyphs)
        self.proof = layout(Instance(self.font, 0.2), "AV")

    def test_studio_svg_records_adopted_pen_on_group_and_path(self):
        root = ET.fromstring(export.svg(self.proof))
        groups = root.findall("s:g", SVG_NS)
        a_group = next(group for group in groups if group.get("data-glyph") == "A")
        self.assertEqual(a_group.get("data-pen"), "Aopen")
        self.assertEqual(a_group.get("data-pen-rule"), "a-light-open")
        path = a_group.find("s:path", SVG_NS)
        self.assertEqual(path.get("data-pen"), "Aopen")
        self.assertEqual(path.get("data-pen-rule"), "a-light-open")
        title = a_group.find("s:title", SVG_NS)
        self.assertIsNotNone(title)
        self.assertIn("Aopen", title.text)
        self.assertIn("a-light-open", title.text)
        # The exported outline is the chosen pen's outline.
        from glyphsplice.geometry import svg_path
        self.assertEqual(path.get("d"), svg_path(self.proof.placements[0].shape.contours))
        # The unsubstituted V group carries the original pen marker only.
        v_group = next(group for group in groups if group.get("data-glyph") == "V")
        self.assertEqual(v_group.get("data-pen"), "V")
        self.assertEqual(v_group.get("data-pen-rule"), "")

    def test_press_sheet_svg_records_adopted_pen(self):
        config = replace(defaults(self.font), weights=(0.2,), body="AV")
        sheet = typeset(self.font, config)
        root = ET.fromstring(sheet_svg(sheet))
        marked = [path for path in root.findall(".//{*}path")
                  if path.get("data-pen") == "Aopen"]
        self.assertEqual(len(marked), 1)
        self.assertEqual(marked[0].get("data-glyph"), "A")
        self.assertEqual(marked[0].get("data-pen-rule"), "a-light-open")
        titles = [title.text for title in root.findall(".//{*}title") if title.text]
        self.assertTrue(any("a-light-open" in text for text in titles))


if __name__ == "__main__":
    unittest.main()
