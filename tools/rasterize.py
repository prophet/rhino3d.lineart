#! python3
"""Rasterize LineArt::* curves to la_clean.png / la_debug.png in the work dir (no viewport changes).
In la_debug.png discarded lines are colored by reason (see WHY)."""
# Draw LineArt::* curves to PNGs with System.Drawing (no viewport changes).
import System, Rhino.Geometry as rg, scriptcontext as sc
from System.Drawing import Bitmap, Graphics, Pen, Color, PointF
from System.Drawing.Drawing2D import SmoothingMode, LineCap
import os
D = os.path.dirname(os.path.abspath(__file__))  # work dir (rhino_run.sh)
crvs = []
for o in sc.doc.Objects:
    p = sc.doc.Layers[o.Attributes.LayerIndex].FullPath
    if p.startswith("LineArt::") and isinstance(o.Geometry, rg.Curve):
        pl = o.Geometry.ToPolyline(0, 0, 0.02, 0, 0, 0.001, 0, 0, True)
        pts = list(pl.ToPolyline()) if pl else [o.Geometry.PointAtStart, o.Geometry.PointAtEnd]
        crvs.append((p.split("::")[1], pts, o.Attributes.Name or ""))
bb = rg.BoundingBox([q for _, pts, _n in crvs for q in pts])
W, H, m = 1600, 1100, 30
s = min((W - 2*m) / max(bb.Max.X - bb.Min.X, 1e-9), (H - 2*m) / max(bb.Max.Y - bb.Min.Y, 1e-9))
def tp(q): return PointF(float(m + (q.X - bb.Min.X) * s), float(H - m - (q.Y - bb.Min.Y) * s))
style = {"Outline": (Color.Black, 3.0), "Detail": (Color.Black, 1.1), "Debug_Discarded": (Color.Magenta, 1.4)}
WHY = {"NonSilhouetteTangent": Color.Orange, "NonSilhouetteCrease": Color.Blue, "NonSilhouetteSeam": Color.Cyan,
       "SectionCut": Color.Green, "<": Color.Red, "Tangent": Color.Magenta}
WHY = dict(sorted(WHY.items(), key=lambda kv: -len(kv[0])))  # match longest first
def render(name, layers, order):
    bmp = Bitmap(W, H); g = Graphics.FromImage(bmp); g.SmoothingMode = SmoothingMode.AntiAlias; g.Clear(Color.White)
    for lay in order:
        if lay not in layers: continue
        col, w = style[lay]; pen = Pen(col, float(w)); pen.StartCap = pen.EndCap = LineCap.Round
        for l, pts, why in crvs:
            if l != lay or len(pts) < 2: continue
            p2 = pen
            if lay == "Debug_Discarded":
                k = next((k for k in WHY if k in why), None)
                p2 = Pen(WHY.get(k, Color.Gray), 2.0)
            g.DrawLines(p2, System.Array[PointF]([tp(q) for q in pts]))
    bmp.Save(os.path.join(D, name + ".png")); g.Dispose(); bmp.Dispose()
render("la_clean", ["Outline", "Detail"], ["Detail", "Outline"])
render("la_debug", ["Outline", "Detail", "Debug_Discarded"], ["Debug_Discarded", "Detail", "Outline"])
print("curves", len(crvs), "->", os.path.join(D, "la_clean.png"), "and la_debug.png")
