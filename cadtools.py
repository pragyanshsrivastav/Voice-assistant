import os
import modes
from modes import OUT, _safe

_cq_mod = None


def _cq():
    """Import CadQuery lazily so startup stays fast."""
    global _cq_mod
    if _cq_mod is None:
        import cadquery
        _cq_mod = cadquery
    return _cq_mod


def _export(result, name, summary):
    cq = _cq()
    base = _safe(name, "part")
    step = OUT / "cad" / f"{base}.step"
    stl = OUT / "cad" / f"{base}.stl"
    cq.exporters.export(result, str(step))
    cq.exporters.export(result, str(stl))
    os.startfile(stl)
    return f"Built {base}: {summary}. Saved STEP and STL in {OUT / 'cad'}"


def make_plate(length: float, width: float, thickness: float,
               hole_diameter: float = 0, hole_inset: float = 5,
               corner_radius: float = 0, name: str = "plate") -> str:
    """Build a rectangular plate, optionally with four corner holes and rounded corners.

    Args:
        length: Plate length in mm (X direction).
        width: Plate width in mm (Y direction).
        thickness: Plate thickness in mm.
        hole_diameter: Diameter of the four corner holes in mm. 0 means no holes.
        hole_inset: Distance in mm from each plate edge to the hole centres.
        corner_radius: Radius in mm for rounding the four plate corners. 0 means sharp.
        name: Short file name for the part.
    """
    length, width, thickness = float(length), float(width), float(thickness)
    hole_diameter, hole_inset = float(hole_diameter), float(hole_inset)
    corner_radius = float(corner_radius)
    if min(length, width, thickness) <= 0:
        return "Error: length, width and thickness must be positive."
    cq = _cq()
    r = cq.Workplane("XY").box(length, width, thickness)
    if corner_radius > 0:
        if corner_radius >= min(length, width) / 2:
            return "Error: corner radius is too large for this plate."
        r = r.edges("|Z").fillet(corner_radius)
    if hole_diameter > 0:
        dx, dy = length - 2 * hole_inset, width - 2 * hole_inset
        if dx <= 0 or dy <= 0:
            return "Error: hole inset is too large for this plate."
        if hole_diameter / 2 >= hole_inset:
            return ("Error: holes would break the plate edge. Use a smaller "
                    "hole diameter or a larger inset.")
        r = (r.faces(">Z").workplane()
             .rect(dx, dy, forConstruction=True).vertices().hole(hole_diameter))
    holes = f", four {hole_diameter:g} mm holes {hole_inset:g} mm from the edges" if hole_diameter > 0 else ""
    return _export(r, name, f"plate {length:g} x {width:g} x {thickness:g} mm{holes}")


def make_disc(diameter: float, thickness: float, center_hole_diameter: float = 0,
              bolt_hole_count: int = 0, bolt_hole_diameter: float = 0,
              bolt_circle_diameter: float = 0, name: str = "disc") -> str:
    """Build a round disc or flange, optionally with a centre hole and a ring of bolt holes.

    Args:
        diameter: Outer diameter in mm.
        thickness: Thickness in mm.
        center_hole_diameter: Diameter of the centre hole in mm. 0 means none.
        bolt_hole_count: Number of bolt holes spaced evenly around a circle. 0 means none.
        bolt_hole_diameter: Diameter of each bolt hole in mm.
        bolt_circle_diameter: Diameter of the circle the bolt holes sit on, in mm.
        name: Short file name for the part.
    """
    diameter, thickness = float(diameter), float(thickness)
    center_hole_diameter = float(center_hole_diameter)
    n = int(round(float(bolt_hole_count)))
    bd, bcd = float(bolt_hole_diameter), float(bolt_circle_diameter)
    if min(diameter, thickness) <= 0:
        return "Error: diameter and thickness must be positive."
    if center_hole_diameter >= diameter:
        return "Error: centre hole must be smaller than the disc."
    if n > 0:
        if bd <= 0 or bcd <= 0:
            return "Error: bolt holes need a bolt hole diameter and a bolt circle diameter."
        if bcd / 2 + bd / 2 >= diameter / 2:
            return "Error: bolt holes would break the outer edge."
        if center_hole_diameter > 0 and bcd / 2 - bd / 2 <= center_hole_diameter / 2:
            return "Error: bolt holes would overlap the centre hole."
    cq = _cq()
    r = cq.Workplane("XY").circle(diameter / 2).extrude(thickness)
    if center_hole_diameter > 0:
        r = r.faces(">Z").workplane().hole(center_hole_diameter)
    if n > 0:
        r = r.faces(">Z").workplane().polarArray(bcd / 2, 0, 360, n).hole(bd)
    desc = f"disc {diameter:g} mm diameter, {thickness:g} mm thick"
    if center_hole_diameter > 0:
        desc += f", {center_hole_diameter:g} mm centre hole"
    if n > 0:
        desc += f", {n} bolt holes of {bd:g} mm on a {bcd:g} mm circle"
    return _export(r, name, desc)


def make_box(length: float, width: float, height: float,
             wall_thickness: float = 0, name: str = "box") -> str:
    """Build a solid block, or a hollow open-top box (tray or enclosure) if a wall thickness is given.

    Args:
        length: Length in mm (X direction).
        width: Width in mm (Y direction).
        height: Height in mm.
        wall_thickness: Wall thickness in mm for a hollow open-top box. 0 means solid.
        name: Short file name for the part.
    """
    length, width, height = float(length), float(width), float(height)
    wall = float(wall_thickness)
    if min(length, width, height) <= 0:
        return "Error: length, width and height must be positive."
    if wall > 0 and 2 * wall >= min(length, width, height):
        return "Error: wall thickness is too large for this box."
    cq = _cq()
    r = cq.Workplane("XY").box(length, width, height)
    if wall > 0:
        r = r.faces(">Z").shell(-wall)
    kind = f"hollow open-top box, {wall:g} mm walls" if wall > 0 else "solid block"
    return _export(r, name, f"{kind} {length:g} x {width:g} x {height:g} mm")


ALL = [make_plate, make_disc, make_box]

CAD_PROMPT = (
    "You build 3D parts by calling tools. Dimensions are in millimetres. "
    "Use make_plate for plates (with optional corner holes or rounded corners), "
    "make_disc for round parts and flanges, and make_box for blocks and hollow "
    "boxes. Fill in the numbers the user gave and leave other settings at their "
    "defaults. If a needed size is missing, ask for it. If no tool fits the "
    "shape, tell the user to say 'freeform mode'. After a part is built, "
    "state its dimensions in plain text. Reply in English unless the user "
    "writes in another language.")

FREEFORM_PROMPT = (
    "You are a CAD assistant using CadQuery, in millimetres. Reply with one "
    "short sentence stating the dimensions you chose, then ONE complete code "
    "block in ```python fences, and nothing else. The first line of the code "
    "must be a comment '# name: short_part_name', then 'import cadquery as cq', "
    "and the final solid must be assigned to `result`. Use only the "
    "cq.Workplane API (box, cylinder, circle, rect, extrude, hole, cboreHole, "
    "cutBlind, fillet, chamfer, faces, edges, vertices, workplane, translate). "
    "Never combine solids with * or +. If the user gives no hole positions, "
    "put holes 5 mm in from the corners. Reply in English unless the user "
    "writes in another language.\n\n"
    "Example: plate 50x30x5 with four 5 mm holes\n"
    "```python\n"
    "# name: plate_with_holes\n"
    "import cadquery as cq\n"
    "result = (cq.Workplane('XY').box(50, 30, 5)\n"
    "          .faces('>Z').workplane()\n"
    "          .rect(40, 20, forConstruction=True).vertices()\n"
    "          .hole(5))\n"
    "```\n\n"
    "Example: disc 60 mm diameter, 8 mm thick, 20 mm centre hole\n"
    "```python\n"
    "# name: disc_with_hole\n"
    "import cadquery as cq\n"
    "result = (cq.Workplane('XY').circle(30).extrude(8)\n"
    "          .faces('>Z').workplane().hole(20))\n"
    "```")

# Register the two CAD levels
modes.MODES["cad"] = dict(model="qwen2.5:7b", tools=ALL, prompt=CAD_PROMPT)
modes.MODES["freeform"] = dict(model="qwen2.5-coder:7b", tools=[], run_code=True,
                               prompt=FREEFORM_PROMPT)