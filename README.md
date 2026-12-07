# GlyphSplice

GlyphSplice is a desktop workbench for proofreading a two-master variable type design. Relay Sans is a synthetic specimen drawn from cubic outlines included in this repository. The specimen is laid out from those outlines, advances and kerning values in font units.

## Start

Use Python 3.10 or newer with Tk 8.6. There are no pip packages. On Debian-based environments, install the distribution's `python3-tk` alongside its Python. Run from the repository root.

```sh
python3 -B -m glyphsplice
python3 -B -m glyphsplice /path/to/project.json
python3 -B -m unittest discover -s tests -v
```

## Make a proof

1. Choose **A** and **Light**. Drag a square to move the node. Click a node to show its two control handles. Drag either handle to reshape the adjacent segment. The filled specimen updates when the edit is committed on release.
2. Edit **Advance** or the **A / V** pair in **Metrics**. Move the weight slider to see their interpolated effects. Click a letter in the specimen for its actual origin, advance and pair adjustment.
3. Choose **Aacute** and switch to **Anchors**. Move the `top` diamond or enter its coordinates and apply them. The attached accent follows. The **Components** tab edits named references with one anchor on the owner and one on the source.
4. Double-click the `NODE_ORDER` issue for **Q**. On **Heavy**, select the north node of the outside ring, then choose **Set contour start**. Q now renders between the masters. The **circumflex** source lacks an `origin` in Heavy. Add it at (0, 0) in **Anchors** to restore **Â** in the instance.
5. Use **Save** to save your copy and **Export SVG** to write the displayed specimen. SVG contains outline paths, actual glyph origins and markers for unavailable slots. Project saves retain both editable masters and the specimen text.

The editor supports one linear weight axis, Unicode scalar-to-glyph lookup, explicit hard line breaks and directed glyph-pair kerning. Contour and node identities govern interior correspondence. Endpoints can be proofed independently. The issue list covers contour compatibility, degenerate signed area, missing attachment references and component cycles. GlyphSplice exports vector proofs for inspection.

## Weight-range pen forms

Small-size proofing often shows that the Light **A** opening closes up, while the typesetting team still addresses the slot as the original `A`. The **Weight pens** tab (button beside the Glyph selector) lets you bind a chosen alternate pen glyph to an original glyph over a closed weight interval:

1. Add or draw the other pen as an ordinary project glyph with no Unicode character — Relay Sans ships `Aopen`, an A with a larger counter and more open aperture, ready to choose.
2. In **Weight pens**, set **Original glyph** to `A`, **Chosen pen** to `Aopen`, and the **Range start/end %** (for the light end, e.g. `0`–`40`). **Apply rule** stores the setting in the project (`pen_rules` in the JSON, saved with **Save**).
3. Inside the range the specimen, press sheets and exports draw the chosen pen; outside it the original glyph is used. The range bounds are inclusive, so a rule covers its endpoints.
4. Two rules for the same original glyph may not overlap, and ranges that only touch at an endpoint are treated as ambiguous: validation rejects the pair (at load, Apply and Delete-commit) with the conflicting rule names and weight. The resolver also refuses to pick two pens for one slot rather than stacking them.

Composition keeps the slot's original identity: character lookup and directed kerning pairs still name the original glyph (so the `A / V` pair keeps applying to the substituted A), while the placement's origin advance is the interpolated advance of the actual adopted pen. Every channel reports the adoption:

- the live proof's **Weight pens → Adopted pen** table lists `Pos / Char / Original / Adopted pen / Rule` per slot, and clicking a specimen letter shows `pen … via rule …` in the status line; substituted letters carry an amber `◆` marker;
- the Press room **Characters and pairs** table has a **Pen** column, the slot detail line names the pen and rule, and **Export characters CSV** includes `pens` and `pen_rules`;
- **Export specimen SVG** and **Export page SVG** write `data-glyph` (original), `data-pen` (actually drawn), `data-pen-rule` and a `<title>` describing the adoption on each group/path.

The query API lives in `glyphsplice.design.pens` (`PenRule`, `resolve_pen`, `pen_for_char`, `slot_pen_report`; also exported from `glyphsplice.pens` and `glyphsplice.proof`). `Placement.pen` / `Placement.pen_rule` carry the answer for every laid-out slot.

## Press room

Open **Press room** in the main toolbar to set a specimen at several weights on one physical sheet. The page and exported SVG share the same glyph outlines, positions and fit calculation. The tile list reports its actual point size and unresolved slots, and the SVG includes a 20 mm check line. Print at 100% before measuring.

Outline metrics reports the actual cubic bounds at several positions on the weight axis. Characters and pairs lists occurrences in the current editor text and the directed pairs it exercises. Component paths shows which source masters supply an attachment. Ink bands approximates outline coverage using the proof's even–odd fill and can compare resolutions before exporting a reading.

The readiness check evaluates required characters, usable print size, and overhang limits against current specimen settings or a saved press case. Use **Use settings in case** to bind the composed settings to a case. A case saves its settings and observations in a separate local file. It can export a printable handoff. The font masters, original project format and original studio export remain available throughout.
