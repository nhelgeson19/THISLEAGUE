"""Site and garden: ground, street, hard surfaces (phase 2 stub; plants arrive in phase 4)."""
import bpy

import bl_util as U


def build_ground(spec, mats, col):
    site = spec["site"]
    gz = site["ground_z"]
    g = U.box("Ground", -120, -120, gz - 6.0, 140, 140, gz, col, mats["ground"])  # deep: reads as solid poché in elevations
    U.tag(g, "ground")
    st = site["street"]
    s = U.box("Street", st[0], st[1], gz - 0.1, st[2], st[3], gz + 0.005, col, mats["asphalt"])
    U.tag(s, "surface")
    sw = site["sidewalk"]
    w = U.box("Sidewalk", sw[0], sw[1], gz - 0.1, sw[2], sw[3], gz + 0.04, col, mats["sidewalk"])
    U.tag(w, "surface")
    for srf in site["surfaces"]:
        top = srf["top"]
        mat = mats["paver"] if srf["material"] == "concrete_paver" else mats["gravel"]
        ob = U.prism(f"Surface_{srf['id']}", srf["poly"], gz - 0.12, top, col, mat)
        U.tag(ob, "surface")
    # garden gravel floor
    gr = U.prism("GardenGravel", site["garden_area"], gz - 0.1, site["gravel_top"], col, mats["gravel"])
    U.tag(gr, "surface")


def build(spec, mats):
    col = U.collection("Site")
    build_ground(spec, mats, col)
