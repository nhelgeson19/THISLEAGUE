"""Small Blender helpers shared by the build modules."""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.cameras, bpy.data.lights,
                  bpy.data.images, bpy.data.node_groups, bpy.data.worlds):
        for item in list(block):
            block.remove(item)


def collection(name, parent=None):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(col)
    return col


def tag(obj, kind, support=None, room=None, **extra):
    obj["hv_kind"] = kind
    if support:
        obj["hv_support"] = support
    if room:
        obj["hv_room"] = room
    for k, v in extra.items():
        obj[f"hv_{k}"] = v
    return obj


def _finish(name, bm, col, mat=None, smooth=False):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    if mat is not None:
        me.materials.append(mat)
    return ob


def box(name, x0, y0, z0, x1, y1, z1, col, mat=None):
    """Axis-aligned closed box with outward normals."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    sx, sy, sz = x1 - x0, y1 - y0, z1 - z0
    for v in bm.verts:
        v.co = Vector(((v.co.x + 0.5) * sx + x0, (v.co.y + 0.5) * sy + y0, (v.co.z + 0.5) * sz + z0))
    return _finish(name, bm, col, mat)


def box_local(name, sx, sy, sz, col, mat=None, origin="bottom"):
    """Box centered on its origin in x/y; origin at bottom (z=0..sz) or center."""
    z0 = 0.0 if origin == "bottom" else -sz / 2
    return box(name, -sx / 2, -sy / 2, z0, sx / 2, sy / 2, z0 + sz, col, mat)


def prism(name, poly, z0, z1, col, mat=None):
    """Extrude a 2D polygon (list of [x,y]) from z0 to z1. Closed, outward normals."""
    bm = bmesh.new()
    verts = [bm.verts.new((x, y, z0)) for x, y in poly]
    face = bm.faces.new(verts)
    res = bmesh.ops.extrude_face_region(bm, geom=[face])
    top = [e for e in res["geom"] if isinstance(e, bmesh.types.BMVert)]
    for v in top:
        v.co.z = z1
    return _finish(name, bm, col, mat)


def cylinder(name, r, h, col, mat=None, segments=16, r_top=None):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segments,
                          radius1=r, radius2=r if r_top is None else r_top, depth=h)
    for v in bm.verts:
        v.co.z += h / 2
    return _finish(name, bm, col, mat, smooth=True)


def boolean_cut(obj, cutters, solver="EXACT"):
    """Subtract cutter objects from obj, apply, and delete the cutters."""
    if not cutters:
        return obj
    bpy.context.view_layer.objects.active = obj
    for c in cutters:
        m = obj.modifiers.new(f"cut_{c.name}", "BOOLEAN")
        m.operation = "DIFFERENCE"
        m.solver = solver
        m.object = c
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev)
    old = obj.data
    obj.modifiers.clear()
    obj.data = me
    bpy.data.meshes.remove(old)
    for c in cutters:
        bpy.data.objects.remove(c, do_unlink=True)
    return obj


def look_at_euler(pos, target):
    d = Vector(target) - Vector(pos)
    return d.to_track_quat("-Z", "Y").to_euler()


def set_material_by_normal(obj, slots):
    """slots: dict like {'top': mat, 'bottom': mat, 'side': mat}. Assigns per face by normal."""
    me = obj.data
    me.materials.clear()
    names = list(slots.keys())
    for k in names:
        me.materials.append(slots[k])
    for p in me.polygons:
        nz = p.normal.z
        if nz > 0.7 and "top" in slots:
            p.material_index = names.index("top")
        elif nz < -0.7 and "bottom" in slots:
            p.material_index = names.index("bottom")
        else:
            p.material_index = names.index("side")


def join(objs, name):
    if not objs:
        return None
    ctx = bpy.context
    for o in ctx.view_layer.objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    ctx.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    objs[0].name = name
    objs[0].data.name = name
    return objs[0]


def place(obj, x, y, z=0.0, rot_deg=0.0):
    obj.location = (x, y, z)
    obj.rotation_euler = (0, 0, math.radians(rot_deg))
    return obj
