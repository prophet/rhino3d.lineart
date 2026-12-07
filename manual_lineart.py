#! python3
"""
manual_lineart.py - IKEA-style line art from Rhino geometry (Rhino 8 / 9).

What it does
  1. Takes selected objects (breps, extrusions, meshes, SubD, block instances
     from STEP imports - nested blocks are handled). With AUTO_SELECT and
     nothing selected, takes every visible model object.
  2. Runs Rhino's Make2D engine (HiddenLineDrawing) from the current view, or
     from every named view whose name starts with VIEW_PREFIX. The frustum is
     widened to fit the model, so nothing is clipped by the window size.
  3. Keeps only visible lines and classifies them (see OUTLINE_TYPES):
     OUTLINE = silhouettes of curved surfaces, creases on the silhouette,
     boundaries; DETAIL = interior creases (+ tangent edges if TANGENT_EDGES).
     Seams and section cuts are never drawn.
  4. Joins fragments, deletes short leftovers and doubled (overlapping)
     curves, simplifies curves.
  5. Puts results on LineArt::Outline (thick) and LineArt::Detail (thin),
     each view laid out side by side.

Run: ScriptEditor > open this file > Run   (or _RunPythonScript)
     Headless: rhinocode command "_-RunPythonScript \"C:\\path\\manual_lineart.py\""
     (on Rhino 9.1 `rhinocode script <path>` returns 0 but runs nothing).
Then select the result and File > Export Selected (.svg / .ai / .pdf / .dxf).
"""
import time
from collections import Counter

import Rhino
import Rhino.Geometry as rg
import Rhino.DocObjects as rd
import scriptcontext as sc
import rhinoscriptsyntax as rs

# ---------------- settings ----------------
# Lengths are FRACTIONS OF THE DRAWING'S DIAGONAL, so they behave the same in
# mm, cm or inch models (0.003 of a 125 cm drawing = 0.38 cm; on an A4 page
# that is ~1 mm).
MIN_LENGTH      = 0.003   # drop any joined curve shorter than this (fragments)
KEEP_CREASES    = True    # False = outlines only (most minimal look)
TANGENT_EDGES   = False   # True = also draw smooth edges (fillet meets flat face,
                          # the straight lines along a rounded crank web) as detail
MIN_CREASE_LEN  = 0.003   # detail lines shorter than this are dropped; raise
                          # (e.g. 0.02) to hide small features like chamfers
OUTLINE_WEIGHT  = 0.70    # print width, mm
DETAIL_WEIGHT   = 0.25    # print width, mm
VIEW_PREFIX     = "MAN_"  # named views starting with this are batch-processed
SPACING         = 1.2     # gap between drawings, as a multiple of drawing width
LAYER_ROOT      = "LineArt"
AUTO_SELECT     = True    # nothing preselected -> use every model object (no prompt;
                          # needed when run headless via `rhinocode script`)
CLEAR_PREVIOUS  = True    # delete objects on LineArt::* layers before drawing
DEBUG           = False   # print segment counts per SilhouetteType/visibility and
                          # bake discarded visible segments to LineArt::Debug_Discarded
DEBUG_COLOR     = (255, 0, 255)  # magenta, so discarded lines stand out
# ------------------------------------------

ST = rg.SilhouetteType
VISIBLE = rg.HiddenLineDrawingSegment.Visibility.Visible
# Make2D silhouette types (verified in Rhino 9 on a STEP model):
#   Projecting / TangentProjects / Tangent - outline of a curved surface where it
#       turns away from the viewer (cylinder sides). Tangent is the common one.
#   Crease   - a sharp edge that is ON the silhouette (one face toward, one away).
#   Boundary - naked edge of an open surface.
#   NonSilhouetteCrease  - a sharp edge inside the shape: the classic "detail" line.
#   NonSilhouetteTangent - smooth (G1) edge, e.g. fillet meets flat face.
#   NonSilhouetteSeam    - closed-surface seam; never drawn.
#   SectionCut           - cut by the view frustum / clipping plane; never drawn.
OUTLINE_TYPES = [ST.Boundary, ST.Projecting, ST.TangentProjects, ST.Tangent, ST.Crease]
DETAIL_TYPES = [ST.NonSilhouetteCrease]

STATS = Counter()  # debug counters, reset per view


def collect(rh_obj, xform, out, depth=0):
    """Gather (geometry, world xform) pairs, recursing into block instances."""
    if isinstance(rh_obj, rd.InstanceObject):
        STATS["input: block instance (depth {})".format(depth)] += 1
        x = xform * rh_obj.InstanceXform
        for child in rh_obj.InstanceDefinition.GetObjects():
            collect(child, x, out, depth + 1)
        return
    geom = rh_obj.Geometry
    if isinstance(geom, rg.Extrusion):
        geom = geom.ToBrep()
    if isinstance(geom, (rg.Brep, rg.Mesh, rg.SubD)):
        out.append((geom, xform))
        STATS["input: {}".format(type(geom).__name__)] += 1
    else:
        STATS["input: SKIPPED {}".format(type(geom).__name__)] += 1


def fit_frustum(vp_info, bbox, margin=1.05):
    """Copy of vp_info whose frustum contains bbox; camera is not moved.

    Make2D clips at the viewport frustum, so a model wider than the window
    came out cut off (as SectionCut segments). Keeps the aspect ratio."""
    vp = rd.ViewportInfo(vp_info)
    to_cam = vp.GetXform(rd.CoordinateSystem.World, rd.CoordinateSystem.Camera)
    pts = [to_cam * p for p in bbox.GetCorners()]
    ok, l, r, b, t, n, f = vp.GetFrustum()
    depths = [-p.Z for p in pts]  # camera looks down -Z
    if vp.IsPerspectiveProjection:
        if min(depths) <= 0:
            return vp  # model behind the camera; leave it to the user's view
        new_n = min(n, 0.9 * min(depths))
        k = new_n / n
        l, r, b, t, n = l * k, r * k, b * k, t * k, new_n
        xs = [p.X * n / d for p, d in zip(pts, depths)]
        ys = [p.Y * n / d for p, d in zip(pts, depths)]
    else:
        n = min(n, min(depths) - 0.05 * (max(depths) - min(depths) + 1.0))
        xs = [p.X for p in pts]
        ys = [p.Y for p in pts]
    f = max(f, 1.1 * max(depths))
    cx, cy = (l + r) / 2, (b + t) / 2
    hw = max((r - l) / 2, margin * max(abs(x - cx) for x in xs))
    hh = max((t - b) / 2, margin * max(abs(y - cy) for y in ys))
    aspect = (r - l) / (t - b)
    hw, hh = max(hw, hh * aspect), max(hh, hw / aspect)
    vp.SetFrustum(cx - hw, cx + hw, cy - hh, cy + hh, n, f)
    return vp


def classify(seg):
    """Return 'outline', 'detail' or None (discard)."""
    if seg.SegmentVisibility != VISIBLE or seg.ParentCurve is None:
        return None
    st = seg.ParentCurve.SilhouetteType
    if any(st.HasFlag(t) for t in OUTLINE_TYPES):
        return "outline"
    if any(st.HasFlag(t) for t in DETAIL_TYPES):
        return "detail" if KEEP_CREASES else None
    if st.HasFlag(ST.NonSilhouetteTangent):
        return "detail" if TANGENT_EDGES else None
    return None  # tangent edges, seams, section cuts, etc.


def clean(curves, min_len, tol, label="", dropped=None):
    out = []
    if not curves:
        return out
    joined = rg.Curve.JoinCurves(curves, tol * 10)
    STATS["{}: {} segments -> {} joined".format(label, len(curves), len(joined))] += 1
    for c in joined:
        if c.GetLength() < min_len:
            STATS["{}: dropped, shorter than {:.3g}".format(label, min_len)] += 1
            if dropped is not None:
                c.SetUserString("why", "{} < {:.3g}".format(label, min_len))
                dropped.append(c)
            continue
        s = c.Simplify(rg.CurveSimplifyOptions.All, tol, sc.doc.ModelAngleToleranceRadians)
        if s and abs(s.GetLength() - c.GetLength()) > tol * 10:
            STATS["{}: Simplify changed length by > 10*tol".format(label)] += 1
        out.append(s if s else c)
    return out


def remove_overlaps(keep, candidates, tol, label, dropped=None, samples=10):
    """Drop curves in `candidates` that lie entirely along a longer curve in
    `keep` (or in `candidates` itself). Make2D reports an edge shared by two
    touching parts once per part, which prints as a doubled line."""
    pool = sorted(keep + candidates, key=lambda c: -c.GetLength())
    boxes = {id(c): c.GetBoundingBox(False) for c in pool}
    for b in boxes.values():
        b.Inflate(tol)
    removed = set()
    for c in candidates:
        bc, lc = boxes[id(c)], c.GetLength()
        pts = [c.PointAt(t) for t in (c.DivideByCount(samples, True) or [])]
        for other in pool:  # longest first
            if other.GetLength() < lc:
                break
            # an identical pair: whichever is checked first goes, the other stays
            if other is c or id(other) in removed:
                continue
            bo = boxes[id(other)]
            if not (bo.Contains(bc.Min) and bo.Contains(bc.Max)):
                continue
            if all(other.ClosestPoint(p, tol)[0] for p in pts):
                removed.add(id(c))
                STATS["{}: dropped, overlaps a longer curve".format(label)] += 1
                if dropped is not None:
                    c.SetUserString("why", "{} overlap".format(label))
                    dropped.append(c)
                break
    return [c for c in candidates if id(c) not in removed]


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
    # In DEBUG, also compute what the filters would drop so it can be counted.
    # classify() still discards these, so the drawn result is unchanged.
    params.IncludeTangentEdges = DEBUG or TANGENT_EDGES
    params.IncludeTangentSeams = DEBUG
    params.IncludeHiddenCurves = DEBUG
    params.Flatten = True
    geoms = []
    for o in objs:
        collect(o, rg.Transform.Identity, geoms)
    bbox = rg.BoundingBox.Empty
    for g, x in geoms:
        bbox.Union(g.GetBoundingBox(x))
    params.SetViewport(fit_frustum(vp_info, bbox))
    for g, x in geoms:
        if not params.AddGeometry(g, x, None):
            STATS["input: AddGeometry FAILED ({})".format(type(g).__name__)] += 1

    hld = rg.HiddenLineDrawing.Compute(params, True)
    if hld is None:
        STATS["HiddenLineDrawing.Compute returned None"] += 1
        return 0.0, [], [], []

    box = hld.BoundingBox(False)  # visible lines only; same in DEBUG
    diag = (box.Diagonal.X ** 2 + box.Diagonal.Y ** 2) ** 0.5  # 2D; Z is view depth
    flatten = rg.Transform.Translation(x_offset - box.Min.X, -box.Min.Y, 0) * \
        rg.Transform.PlanarProjection(rg.Plane.WorldXY)

    buckets = {"outline": [], "detail": []}
    discarded = []
    for seg in hld.Segments:
        kind = classify(seg)
        if DEBUG:
            st = seg.ParentCurve.SilhouetteType if seg.ParentCurve else None
            STATS["seg: {:<9} {:<40} -> {}".format(
                str(seg.SegmentVisibility), str(st), kind or "DISCARD")] += 1
        if seg.CurveGeometry is None:
            STATS["seg: no CurveGeometry"] += 1
            continue
        if kind is None:
            if DEBUG and seg.SegmentVisibility == VISIBLE:
                c = seg.CurveGeometry.DuplicateCurve()
                c.Transform(flatten)
                c.SetUserString("why", str(st))
                discarded.append(c)
            continue
        c = seg.CurveGeometry.DuplicateCurve()
        c.Transform(flatten)
        buckets[kind].append(c)

    outline = clean(buckets["outline"], MIN_LENGTH * diag, tol, "outline", discarded)
    detail = clean(buckets["detail"], max(MIN_LENGTH, MIN_CREASE_LEN) * diag, tol, "detail", discarded)
    otol = tol * 10  # same tolerance JoinCurves used
    outline = remove_overlaps([], outline, otol, "outline", discarded)
    detail = remove_overlaps(outline, detail, otol, "detail", discarded)
    return box.Max.X - box.Min.X, outline, detail, discarded


def is_lineart(rh_obj):
    path = sc.doc.Layers[rh_obj.Attributes.LayerIndex].FullPath
    return path == LAYER_ROOT or path.startswith(LAYER_ROOT + "::")


def clear_previous():
    """Delete objects on LineArt::* layers only - never touches the model."""
    n = 0
    for o in list(sc.doc.Objects):
        if is_lineart(o):
            sc.doc.Objects.Delete(o, True)
            n += 1
    if n:
        print("Cleared {} previous LineArt objects.".format(n))


def pick_objects():
    filt = 8 | 16 | 32 | 4096 | 262144 | 1073741824
    if AUTO_SELECT and not rs.SelectedObjects():
        settings = rd.ObjectEnumeratorSettings()
        settings.NormalObjects = True
        settings.LockedObjects = True
        settings.HiddenObjects = False
        settings.ObjectTypeFilter = rd.ObjectType(filt)
        return [o for o in sc.doc.Objects.GetObjectList(settings) if not is_lineart(o)]
    ids = rs.GetObjects("Select objects to illustrate", preselect=True, filter=filt)
    return [rs.coercerhinoobject(i) for i in ids] if ids else []


def main():
    t0 = time.time()
    if CLEAR_PREVIOUS:
        clear_previous()
    objs = pick_objects()
    if not objs:
        print("Nothing to illustrate.")
        return
    tol = sc.doc.ModelAbsoluteTolerance
    print("{} input objects, tolerance {}".format(len(objs), tol))

    views = [(v.Name, v.Viewport) for v in sc.doc.NamedViews
             if v.Name.startswith(VIEW_PREFIX)]
    if not views:
        views = [("current", rd.ViewportInfo(sc.doc.Views.ActiveView.ActiveViewport))]

    out_layer = make_layer("Outline", OUTLINE_WEIGHT)
    det_layer = make_layer("Detail", DETAIL_WEIGHT)
    dbg_layer = None
    if DEBUG:
        dbg_layer = make_layer("Debug_Discarded", 0.1)
        rs.LayerColor(LAYER_ROOT + "::Debug_Discarded", DEBUG_COLOR)

    rs.EnableRedraw(False)
    x = 0.0
    total = 0
    for name, vp in views:
        STATS.clear()
        tv = time.time()
        width, outline, detail, discarded = draw(objs, vp, x, tol)
        group = sc.doc.Groups.Add("LineArt_" + name)
        layers = [(outline, out_layer), (detail, det_layer)]
        if DEBUG:
            layers.append((discarded, dbg_layer))
        for crvs, layer in layers:
            attr = rd.ObjectAttributes()
            attr.LayerIndex = layer
            attr.AddToGroup(group)
            for c in crvs:
                attr.Name = c.GetUserString("why") or ""
                sc.doc.Objects.AddCurve(c, attr)
        total += len(outline) + len(detail)
        x += width * SPACING if width else 0
        print("{}: {} outline, {} detail curves{} - {:.1f}s".format(
            name, len(outline), len(detail),
            ", {} discarded on Debug layer".format(len(discarded)) if DEBUG else "",
            time.time() - tv))
        if DEBUG:
            for k in sorted(STATS):
                print("    {:6d}  {}".format(STATS[k], k))
    rs.EnableRedraw(True)
    print("Done - {} curves on layer '{}' in {:.1f}s.".format(
        total, LAYER_ROOT, time.time() - t0))


if __name__ == "__main__":
    main()
