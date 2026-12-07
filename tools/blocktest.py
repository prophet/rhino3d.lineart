#! python3
"""Nested-block regression test in a HEADLESS doc (the open document is not modified):
the same geometry drawn flat and as rotated nested blocks must give the same line art."""
# Nested-block test in a HEADLESS doc: the user's document is not modified.
import runpy, math, Rhino, Rhino.Geometry as rg, Rhino.DocObjects as rd, scriptcontext as sc
import os
M = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "manual_lineart.py"), run_name="lineart")
M["DEBUG"] = False
src = [o.Geometry.Duplicate() for o in sc.doc.Objects
       if isinstance(o.Geometry, rg.Brep) and not M["is_lineart"](o)]
hd = Rhino.RhinoDoc.CreateHeadless(None)
c = rg.BoundingBox([g.GetBoundingBox(True).Center for g in src]).Center
R = rg.Transform.Rotation(0.7, rg.Vector3d(1, 2, 3), rg.Point3d.Origin)
ok, Rinv = R.TryGetInverse()
Tm, Tc = rg.Transform.Translation(-rg.Vector3d(c)), rg.Transform.Translation(rg.Vector3d(c))
defg = []
for g in src:
    g2 = g.Duplicate(); g2.Transform(Rinv * Tm); defg.append(g2)
half = len(defg) // 2
inner = hd.InstanceDefinitions.Add("inner", "", rg.Point3d.Origin, defg[:half])
innerId = hd.InstanceDefinitions[inner].Id
outer_geo = [rg.InstanceReferenceGeometry(innerId, R)]
# second half: same net placement but as plain breps in outer def (mix of levels)
for g in defg[half:]:
    g2 = g.Duplicate(); g2.Transform(R); outer_geo.append(g2)
outer = hd.InstanceDefinitions.Add("outer", "", rg.Point3d.Origin, outer_geo)
hd.Objects.AddInstanceObject(outer, Tc)
flat = [hd.Objects.FindId(hd.Objects.AddBrep(g)) for g in src]  # reference, separate list
blk = [o for o in hd.Objects if isinstance(o, rd.InstanceObject)]
tol = sc.doc.ModelAbsoluteTolerance
for label, vpi in (("perspective", rd.ViewportInfo(sc.doc.Views.ActiveView.ActiveViewport)), ("parallel", None)):
    if vpi is None:
        vpi = rd.ViewportInfo(sc.doc.Views.ActiveView.ActiveViewport); vpi.ChangeToParallelProjection(True)
    res = {}
    for name, objs in (("flat", flat), ("blocks", blk)):
        M["STATS"].clear()
        w, o, d, _ = M["draw"](objs, vpi, 0.0, tol)
        L = lambda cs: sum(x.GetLength() for x in cs)
        res[name] = (len(o), len(d), round(L(o), 2), round(L(d), 2), round(w, 3))
        print(label, name, "outline n/len, detail n/len, width:", res[name], dict((k, v) for k, v in M["STATS"].items() if "input" in k))
hd.Dispose()
