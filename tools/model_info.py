#! python3
"""Print model units, tolerances, objects per layer/type, named views and block definitions."""
import Rhino, scriptcontext as sc
from collections import Counter
d = sc.doc
print("Rhino", Rhino.RhinoApp.Version, "units", d.ModelUnitSystem, "tol", d.ModelAbsoluteTolerance, "angtol", d.ModelAngleToleranceDegrees)
c = Counter()
for o in d.Objects:
    c[(d.Layers[o.Attributes.LayerIndex].FullPath, o.ObjectType.ToString(), o.IsHidden, o.IsLocked)] += 1
for k, v in sorted(c.items()): print(v, k)
print("named views:", [v.Name for v in d.NamedViews])
print("block defs:", [(i.Name, i.ObjectCount) for i in d.InstanceDefinitions if not i.IsDeleted])
bb = Rhino.Geometry.BoundingBox.Empty
for o in d.Objects: bb.Union(o.Geometry.GetBoundingBox(True))
print("bbox", bb.Min, bb.Max, "diag", bb.Diagonal.Length)
v = d.Views.ActiveView
print("active view", v.ActiveViewport.Name, v.ActiveViewport.DisplayMode.EnglishName, "parallel", v.ActiveViewport.IsParallelProjection)
print("selected:", len(list(d.Objects.GetSelectedObjects(False, False))))
