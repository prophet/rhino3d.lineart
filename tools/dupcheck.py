#! python3
"""Report curves that overlap another LineArt curve along most of their length."""
import scriptcontext as sc, Rhino.Geometry as rg
tol = sc.doc.ModelAbsoluteTolerance * 10
cs = []
for o in sc.doc.Objects:
    p = sc.doc.Layers[o.Attributes.LayerIndex].FullPath
    if p in ("LineArt::Outline", "LineArt::Detail"):
        cs.append((p.split("::")[1], o.Geometry))
bad = 0
for i, (la, a) in enumerate(cs):
    ts = a.DivideByCount(10, True) or []
    pts = [a.PointAt(t) for t in ts]
    for j, (lb, b) in enumerate(cs):
        if i == j: continue
        near = sum(1 for p in pts if b.ClosestPoint(p, tol)[0])
        if near >= 0.5 * len(pts) and near > 2:
            bad += 1; print("overlap: %s #%d (len %.2f) on %s #%d, %d/%d samples" % (la, i, a.GetLength(), lb, j, near, len(pts)))
print("curves", len(cs), "overlaps", bad)
