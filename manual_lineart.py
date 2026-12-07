#! python3
"""
manual_lineart.py - IKEA-style line art from Rhino geometry (Rhino 8).

What it does
  1. Takes selected objects (breps, extrusions, meshes, SubD, block instances
     from STEP imports - nested blocks are handled).
  2. Runs Rhino's Make2D engine (HiddenLineDrawing) from the current view, or
     from every named view whose name starts with VIEW_PREFIX.
  3. Keeps only visible lines, drops tangent edges/seams, classifies the rest
     into OUTLINE (silhouettes, boundaries) vs DETAIL (creases).
  4. Joins fragments, deletes short leftovers, simplifies curves.
  5. Puts results on LineArt::Outline (thick) and LineArt::Detail (thin),
     each view laid out side by side.

Run: Rhino 8 > ScriptEditor > open this file > Run   (or _RunPythonScript)
Then select the result and File > Export Selected (.svg / .ai / .pdf / .dxf).
"""
import Rhino
import Rhino.Geometry as rg
import Rhino.DocObjects as rd
import scriptcontext as sc
import rhinoscriptsyntax as rs

# ---------------- settings ----------------
MIN_LENGTH      = 0.0     # drop joined curves shorter than this (model units)
KEEP_CREASES    = True    # False = outlines only (most minimal look)
MIN_CREASE_LEN  = 3.0     # creases shorter than this are dropped (small features)
OUTLINE_WEIGHT  = 0.70    # print width, mm
DETAIL_WEIGHT   = 0.25    # print width, mm
VIEW_PREFIX     = "MAN_"  # named views starting with this are batch-processed
SPACING         = 1.2     # gap between drawings, as a multiple of drawing width
LAYER_ROOT      = "LineArt"
# ------------------------------------------

ST = rg.SilhouetteType
VISIBLE = rg.HiddenLineDrawingSegment.Visibility.Visible
OUTLINE_TYPES = [ST.Boundary, ST.Projecting, ST.TangentProjects]


def add_geometry(params, rh_obj, xform):
    """Add an object to the HLD parameters, recursing into block instances."""
    if isinstance(rh_obj, rd.InstanceObject):
        x = xform * rh_obj.InstanceXform
        for child in rh_obj.InstanceDefinition.GetObjects():
            add_geometry(params, child, x)
        return
    geom = rh_obj.Geometry
    if isinstance(geom, rg.Extrusion):
        geom = geom.ToBrep()
    if isinstance(geom, (rg.Brep, rg.Mesh, rg.SubD)):
        params.AddGeometry(geom, xform, None)


def classify(seg):
    """Return 'outline', 'detail' or None (discard)."""
    if seg.SegmentVisibility != VISIBLE or seg.ParentCurve is None:
        return None
    st = seg.ParentCurve.SilhouetteType
    if any(st.HasFlag(t) for t in OUTLINE_TYPES):
        return "outline"
    if st.HasFlag(ST.Crease):
        return "detail" if KEEP_CREASES else None
    return None  # tangent edges, seams, section cuts, etc.


def clean(curves, min_len, tol):
    out = []
    if not curves:
        return out
    for c in rg.Curve.JoinCurves(curves, tol * 10):
        if c.GetLength() < min_len:
            continue
        s = c.Simplify(rg.CurveSimplifyOptions.All, tol, sc.doc.ModelAngleToleranceRadians)
        out.append(s if s else c)
    return out


def make_layer(name, weight):
    if not rs.IsLayer(LAYER_ROOT):
        rs.AddLayer(LAYER_ROOT)
    full = LAYER_ROOT + "::" + name
    if not rs.IsLayer(full):
        rs.AddLayer(name, parent=LAYER_ROOT)
    rs.LayerPrintWidth(full, weight)
    return sc.doc.Layers.FindByFullPath(full, -1)


def draw(objs, vp_info, x_offset, tol):
    params = rg.HiddenLineDrawingParameters()
    params.AbsoluteTolerance = tol
    params.IncludeTangentEdges = False
    params.IncludeTangentSeams = False
    params.IncludeHiddenCurves = False
    params.Flatten = True
    params.SetViewport(vp_info)
    for o in objs:
        add_geometry(params, o, rg.Transform.Identity)

    hld = rg.HiddenLineDrawing.Compute(params, True)
    if hld is None:
        return 0.0, [], []

    box = hld.BoundingBox(True)
    flatten = rg.Transform.Translation(x_offset - box.Min.X, -box.Min.Y, 0) * \
        rg.Transform.PlanarProjection(rg.Plane.WorldXY)

    buckets = {"outline": [], "detail": []}
    for seg in hld.Segments:
        kind = classify(seg)
        if kind is None or seg.CurveGeometry is None:
            continue
        c = seg.CurveGeometry.DuplicateCurve()
        c.Transform(flatten)
        buckets[kind].append(c)

    outline = clean(buckets["outline"], MIN_LENGTH, tol)
    detail = clean(buckets["detail"], max(MIN_LENGTH, MIN_CREASE_LEN), tol)
    return box.Max.X - box.Min.X, outline, detail


def main():
    ids = rs.GetObjects("Select objects to illustrate", preselect=True,
                        filter=8 | 16 | 32 | 4096 | 262144 | 1073741824)
    if not ids:
        return
    objs = [rs.coercerhinoobject(i) for i in ids]
    tol = sc.doc.ModelAbsoluteTolerance

    views = [(v.Name, v.Viewport) for v in sc.doc.NamedViews
             if v.Name.startswith(VIEW_PREFIX)]
    if not views:
        views = [("current", rd.ViewportInfo(sc.doc.Views.ActiveView.ActiveViewport))]

    out_layer = make_layer("Outline", OUTLINE_WEIGHT)
    det_layer = make_layer("Detail", DETAIL_WEIGHT)

    rs.EnableRedraw(False)
    x = 0.0
    total = 0
    for name, vp in views:
        width, outline, detail = draw(objs, vp, x, tol)
        group = sc.doc.Groups.Add("LineArt_" + name)
        for crvs, layer in ((outline, out_layer), (detail, det_layer)):
            attr = rd.ObjectAttributes()
            attr.LayerIndex = layer
            attr.AddToGroup(group)
            for c in crvs:
                sc.doc.Objects.AddCurve(c, attr)
        total += len(outline) + len(detail)
        x += width * SPACING if width else 0
        print("{}: {} outline, {} detail curves".format(name, len(outline), len(detail)))
    rs.EnableRedraw(True)
    print("Done - {} curves on layer '{}'.".format(total, LAYER_ROOT))


if __name__ == "__main__":
    main()
