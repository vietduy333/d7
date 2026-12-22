"""
Automated Blender 5.3 Python Build Script for Stylized Cuttlefish (SK_Cuttlefish)
Generates:
  1. cuttlefish_rigged.blend  (full mesh, armature, packed 2K sRGB texture, 4 NLA actions)
  2. cuttlefish_rigged.glb    (WebGL / Three.js optimized: +Y Up, Skinning, KHR_materials_unlit, 4 NLA strips)
  3. preview_cuttlefish.png   (1024x1024 clean white background, Standard view transform, 3/4 hero view)

Usage:
  blender -b --python build_cuttlefish.py
  blender -b --python build_cuttlefish.py -- --diag-dir <path>
"""

import json
import math
import os
import struct
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector

# ==============================================================================
# CONFIGURATION & EXACT PALETTE (sRGB HEX)
# ==============================================================================

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_BLEND = os.path.join(SCRIPT_DIR, "cuttlefish_rigged.blend")
OUT_GLB = os.path.join(SCRIPT_DIR, "cuttlefish_rigged.glb")
OUT_PREVIEW = os.path.join(SCRIPT_DIR, "preview_cuttlefish.png")

DIAG_DIR = None
if "--" in sys.argv:
    extra = sys.argv[sys.argv.index("--") + 1 :]
    if "--diag-dir" in extra:
        idx = extra.index("--diag-dir")
        if idx + 1 < len(extra):
            DIAG_DIR = extra[idx + 1]

PALETTE_HEX = {
    "head_red": "#E52329",       # RGB(229, 35, 41)
    "tentacle_cleft": "#B3171D", # RGB(179, 23, 29) - crisp inter-tentacle cleft depth
    "eye_white": "#FFFFFF",      # RGB(255, 255, 255)
    "eye_black": "#1A1A1A",      # RGB(26, 26, 26)
    "mantle_yellow": "#FBC31D",  # RGB(251, 195, 29)
    "mantle_spot": "#FCE676",    # RGB(252, 230, 118)
    "fin_edge": "#F5B612",       # RGB(245, 182, 18)
    "belly_cream": "#FFF09D",    # RGB(255, 240, 157)
}

TEX_SIZE = 2048
FPS = 30

# Region integer IDs stored per face on custom BMesh layer
REG_MANTLE = 0
REG_FIN = 1
REG_BELLY = 2
REG_HEAD = 3
REG_TENTACLE = 4
REG_EYE_BLACK = 5
REG_EYE_WHITE = 6

# Exact UV Atlas Boxes: (u_min, v_min, u_max, v_max) with >= 28px padding (spec >= 16px)
UV_BOX_MANTLE = (0.025, 0.025, 0.545, 0.975)    # ~1065 x 1945 px dedicated to spotted dorsal mantle
UV_BOX_BELLY = (0.585, 0.585, 0.975, 0.975)     # Ventral belly (#FFF09D)
UV_BOX_FIN = (0.585, 0.345, 0.975, 0.545)       # Continuous lateral fin skirt (#F5B612)
UV_BOX_HEAD = (0.585, 0.115, 0.975, 0.305)      # Red head & tentacles (#E52329 + cleft accents)
UV_BOX_EYE_BLACK = (0.585, 0.025, 0.765, 0.085) # Eye black ring (#1A1A1A)
UV_BOX_EYE_WHITE = (0.805, 0.025, 0.975, 0.085) # Eye white center (#FFFFFF)


def hex_to_srgb_float(h):
    h = h.lstrip("#")
    return (
        int(h[0:2], 16) / 255.0,
        int(h[2:4], 16) / 255.0,
        int(h[4:6], 16) / 255.0,
    )


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def smoothstep(edge0, edge1, x):
    if abs(edge1 - edge0) < 1e-9:
        return 0.0
    t = clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def lerp(a, b, t):
    return a + (b - a) * t


# ==============================================================================
# PART 1: PROCEDURAL WATERTIGHT QUAD-DOMINANT GEOMETRY (MIRROR WORKFLOW)
# ==============================================================================

def create_mirrored_object(name, bm_half):
    """Build a half-mesh on X >= 0, apply Mirror with Clipping, weld 0.0001m, recalc normals."""
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm_half.normal_update()
    bm_half.to_mesh(mesh)
    bm_half.free()

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    # Mirror modifier along X = 0 with Clipping (Spec Requirement)
    mod = obj.modifiers.new(name="Mirror_X", type="MIRROR")
    mod.use_axis = (True, False, False)
    mod.use_clip = True
    mod.use_mirror_merge = True
    mod.merge_threshold = 0.0003
    bpy.ops.object.modifier_apply(modifier=mod.name)

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0001)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()

    for poly in obj.data.polygons:
        poly.use_smooth = True

    return obj


def build_mantle_and_fin():
    """
    Build unified watertight Dorsal Mantle + Continuous Lateral Fin Skirt + Ventral Belly.
    Built on X >= 0 with all-quad pillow-seam caps at front (Y=-0.15) and rounded spade tail (Y=+0.45),
    then mirrored across X=0.

    Perimeter layout per ring on +X half (18 vertices -> 17 quads per half = 34 full perimeter):
      k = 0..6   : Dorsal Mantle Dome (6 quads, X=0 spine -> upper fin root)
      k = 6..8   : Upper Fin Surface (2 quads: root -> mid -> top bevel corner)
      k = 8..10  : Rounded 2-Segment Edge Bevel (2 quads: top corner -> outer tip -> bottom corner, r=0.004m)
      k = 10..12 : Lower Fin Surface (2 quads: bottom bevel corner -> mid -> lower fin root)
      k = 12..17 : Ventral Belly (5 quads: lower fin root -> X=0 belly centerline)
    Total: 11 core quads (Mantle+Belly) + 6 fin quads per half x 24 longitudinal rings.
    """
    bm = bmesh.new()
    reg_layer = bm.faces.layers.int.new("region_id")
    fin_u_layer = bm.verts.layers.float.new("fin_u")

    n_long = 24
    # Cosine-clustered t near front collar & smooth spade tail tip for lush curve
    t_vals = []
    for i in range(n_long + 1):
        raw = i / n_long
        eased = 0.5 * (1.0 - math.cos(math.pi * raw))
        t = lerp(raw, eased, 0.36)
        t_vals.append(t)

    y_front = -0.150
    y_tail = 0.450

    def eval_profile(t):
        y = lerp(y_front, y_tail, t)

        # Smooth upward-sweeping lateral fin curve (anh1.jpg Side view)
        z_fin = -0.028 + 0.016 * (t ** 1.05) + 0.082 * (t ** 1.60)

        if t <= 0.0 or t >= 1.0:
            w_core = 0.0
            h_dorsal = 0.0
            h_belly = 0.0
            w_fin = 0.0
        else:
            # Smooth C-infinity oval/spade curves — ZERO mid-body kinks in Side view, rounded spade tip in Top-Down!
            # Core half-width: smooth plump teardrop peaking around t = 0.28, rounded tail taper
            w_core = 0.210 * (math.sin(math.pi * (t ** 0.67)) ** 0.72)

            # Dorsal dome height: lush smooth oval turtle-shell arch peaking at Z = +0.240 m (no corner!)
            h_dorsal = 0.264 * (math.sin(math.pi * (t ** 0.64)) ** 0.66)

            # Ventral belly depth: smooth plump oval belly peaking at Z = -0.160 m (no corner!)
            h_belly = 0.136 * (math.sin(math.pi * (t ** 0.70)) ** 0.72)

            # Continuous Lateral Fin Skirt (anh1.jpg Top-Down & Bottom-Up):
            # Soft rounded shoulders widest at Y = +0.050 m (t = 0.333), smoothly hugging around rounded spade tip!
            fin_rise = smoothstep(0.02, 0.26, t) ** 0.72
            shoulder = math.exp(-((t - 0.333) / 0.23) ** 2)
            # Keep fin cleanly wide along rear flanks and smoothly rounded at tip via sin(pi*t)^0.58
            fin_tail = math.sin(math.pi * clamp(t, 0.0, 1.0)) ** 0.56
            w_fin = fin_rise * (0.068 * fin_tail + 0.052 * shoulder)

        # Gentle fin slope: slightly flared down at front shoulders (Front view), crisp & level in back (Back view!)
        fin_droop = -0.010 * math.exp(-((t - 0.18) / 0.18) ** 2) + 0.004 * smoothstep(0.55, 0.95, t)

        # Uniform solid fin thickness (~0.022 m at root, ~0.020 m at outer bevel — Spec: 0.018-0.025 m)
        end_fade = smoothstep(0.0, 0.05, t) * smoothstep(1.0, 0.92, t)
        h_fin_root = 0.0120 * lerp(0.65, 1.0, end_fade)
        h_fin_edge = 0.0102 * lerp(0.65, 1.0, end_fade)

        return y, z_fin, w_core, h_dorsal, h_belly, w_fin, fin_droop, h_fin_root, h_fin_edge

    # First pass over exact discrete t_vals so discrete mesh vertices hit exact X=0.310, Z=+0.240, Z_belly=-0.160
    raw_profiles = [eval_profile(t) for t in t_vals]
    max_x_raw = max(p[2] + p[5] for p in raw_profiles[1:-1])
    max_z_raw = max(p[1] + p[3] for p in raw_profiles[1:-1])
    min_z_raw = min(p[1] - p[4] for p in raw_profiles[1:-1])

    x_scale = 0.3100 / max_x_raw
    z_top_scale = 0.2400 / max_z_raw
    z_bot_scale = 0.1600 / abs(min_z_raw)

    rings = []
    for i, t in enumerate(t_vals):
        y, z_fin, w_core, h_dorsal, h_belly, w_fin, fin_droop, h_fin_root, h_fin_edge = raw_profiles[i]
        w_core *= x_scale
        w_fin *= x_scale
        h_dorsal_s = max(0.0, (z_fin + h_dorsal) * z_top_scale - z_fin)
        h_belly_s = max(0.0, z_fin - (z_fin - h_belly) * z_bot_scale)

        ring_verts = []

        if i == 0:
            # Front all-quad pillow-seam cap on X = 0 (tucked cleanly inside red head at Y=-0.150)
            z_c = z_fin + 0.015
            rad_z = 0.024
            for k in range(18):
                ang = math.pi * (k / 17.0)
                py = y_front + 0.008 * (1.0 - math.sin(ang))
                pz = z_c + rad_z * math.cos(ang)
                v = bm.verts.new((0.0, py, pz))
                v[fin_u_layer] = 0.0
                ring_verts.append(v)

        elif i == n_long:
            # Smooth rounded spade tail tip cap on X = 0 at exact Y = +0.450 m (NO spiky protrusion!)
            z_tip = z_fin + fin_droop
            r_bev = 0.004
            h_tip = 0.0085
            # Smooth vertical arc around Y=+0.450 m so top-down silhouette rounds gracefully!
            for k in range(18):
                if k <= 7:
                    f = k / 7.0
                    py = lerp(y_tail - 0.014, y_tail - r_bev, f)
                    pz = lerp(z_tip + h_tip + 0.002, z_tip + h_tip, f)
                    fu = 0.25 if k >= 6 else 0.0
                elif k == 8:
                    py, pz, fu = y_tail - r_bev, z_tip + h_tip, 0.35
                elif k == 9:
                    py, pz, fu = y_tail, z_tip, 0.35
                elif k == 10:
                    py, pz, fu = y_tail - r_bev, z_tip - h_tip, 0.35
                else:
                    f = (k - 10) / 7.0
                    py = lerp(y_tail - r_bev, y_tail - 0.014, f)
                    pz = lerp(z_tip - h_tip, z_tip - h_tip - 0.002, f)
                    fu = 0.25 if k <= 12 else 0.0
                v = bm.verts.new((0.0, py, pz))
                v[fin_u_layer] = fu
                ring_verts.append(v)

        else:
            w_tot = w_core + w_fin
            r_bev = min(0.004, max(0.0012, w_fin * 0.32), h_fin_edge * 0.85)
            z_edge = z_fin + fin_droop
            z_root_top = z_fin + h_fin_root
            z_root_bot = z_fin - h_fin_root
            h_d_eff = max(h_dorsal_s, h_fin_root + 0.003)
            h_b_eff = max(h_belly_s, h_fin_root + 0.003)

            # k = 0..6: Dorsal Mantle Dome (6 quads, plump stylized arc)
            for k in range(7):
                theta = (k / 6.0) * (math.pi * 0.5)
                sx = math.sin(theta) ** 0.90
                cz = math.cos(theta) ** 0.90
                px = w_core * sx
                pz = z_root_top + (h_d_eff - h_fin_root) * cz
                v = bm.verts.new((px, y, pz))
                v[fin_u_layer] = 0.0
                ring_verts.append(v)

            # Fin points (k = 7..11, with k=6 upper root and k=12 lower root)
            x_bev = max(w_core + 0.0015, w_tot - r_bev)
            x_mid = 0.5 * (w_core + x_bev)
            z_mid_top = 0.5 * (z_root_top + (z_edge + h_fin_edge)) + 0.0012
            z_mid_bot = 0.5 * (z_root_bot + (z_edge - h_fin_edge)) - 0.0008

            # k = 7: upper fin mid
            v7 = bm.verts.new((x_mid, y, z_mid_top))
            v7[fin_u_layer] = 0.50
            ring_verts.append(v7)

            # k = 8: top edge bevel start (2-segment 0.004m bevel: k=8 -> k=9 -> k=10)
            v8 = bm.verts.new((x_bev, y, z_edge + h_fin_edge))
            v8[fin_u_layer] = 0.93
            ring_verts.append(v8)

            # k = 9: outermost rounded fin rim apex
            v9 = bm.verts.new((max(x_bev + r_bev, w_tot), y, z_edge))
            v9[fin_u_layer] = 1.00
            ring_verts.append(v9)

            # k = 10: bottom edge bevel end
            v10 = bm.verts.new((x_bev, y, z_edge - h_fin_edge))
            v10[fin_u_layer] = 0.93
            ring_verts.append(v10)

            # k = 11: lower fin mid
            v11 = bm.verts.new((x_mid, y, z_mid_bot))
            v11[fin_u_layer] = 0.50
            ring_verts.append(v11)

            # k = 12..17: Ventral Belly (5 quads: k=12 lower fin root -> k=17 bottom centerline X=0)
            for j in range(6):
                theta = (j / 5.0) * (math.pi * 0.5)
                cx = math.cos(theta) ** 0.92
                sz = math.sin(theta) ** 0.92
                px = w_core * cx
                pz = z_root_bot - (h_b_eff - h_fin_root) * sz
                v = bm.verts.new((px, y, pz))
                v[fin_u_layer] = 0.0
                ring_verts.append(v)

        rings.append(ring_verts)

    # Connect adjacent rings with pure Quads and tag face regions
    for i in range(n_long):
        r0 = rings[i]
        r1 = rings[i + 1]
        for k in range(17):
            f = bm.faces.new((r0[k], r1[k], r1[k + 1], r0[k + 1]))
            # Final ring (i == n_long - 1) wraps lateral fin cleanly around the rounded spade tip
            if i == n_long - 1:
                f[reg_layer] = REG_FIN
            elif k < 6:
                f[reg_layer] = REG_MANTLE
            elif k < 12:
                f[reg_layer] = REG_FIN
            else:
                f[reg_layer] = REG_BELLY

    return create_mirrored_object("Part_MantleFin", bm)


def build_head_and_tentacles():
    """
    Build unified watertight Red Head (with soft rounded dual nape lobes) + lush curved 5-Tentacle Bundle.
    Closely matches anh1.jpg across all 6 views:
      - Plump, soft rounded head cheeks & two gently rounded marshmallow-like nape/brow domes
        (creating the cute M-brow curve in Front/3/4 and 2 soft round red lobes peeking in Back view).
      - Wide, plump, tulip-curved 5-tentacle bundle with crisp longitudinal clefts converging smoothly
        to a softly rounded pointed tip at (0, -0.340, -0.260), with frontal arch hitting Y = -0.450 m.
    """
    bm = bmesh.new()
    reg_layer = bm.faces.layers.int.new("region_id")
    tent_u_layer = bm.verts.layers.float.new("tent_u")
    cleft_layer = bm.verts.layers.float.new("cleft_depth")

    # 15 vertices per half (14 quads -> 28 full perimeter) placed squarely on the 5 lobe peaks & clefts
    phi_deg = [0.0, 14.0, 24.0, 33.0, 42.0, 56.0, 72.0, 86.0, 96.0, 108.0, 126.0, 144.0, 159.0, 171.0, 180.0]
    phi_rad = [math.radians(a) for a in phi_deg]
    n_perim = len(phi_rad) - 1

    def eval_spine(u):
        if u <= 0.44:
            s = u / 0.44
            cy = lerp(-0.125, -0.320, s)
            cz = lerp(0.018, 0.010, s) + 0.016 * math.sin(math.pi * s)
            return Vector((0.0, cy, cz))
        else:
            # Graceful S-curved tentacle axis matching anh1.jpg Side & 3/4 views
            v = (u - 0.44) / 0.56
            p0 = Vector((0.0, -0.320, 0.010))
            p1 = Vector((0.0, -0.452, -0.032))
            p2 = Vector((0.0, -0.422, -0.175))
            p3 = Vector((0.0, -0.340, -0.256))
            om = 1.0 - v
            return (om**3) * p0 + 3 * (om**2) * v * p1 + 3 * om * (v**2) * p2 + (v**3) * p3

    def eval_frame(u):
        eps = 0.002
        p_prev = eval_spine(max(0.0, u - eps))
        p_next = eval_spine(min(1.0, u + eps))
        tang = (p_next - p_prev).normalized()
        side = Vector((1.0, 0.0, 0.0))
        up_front = tang.cross(side).normalized()
        return eval_spine(u), tang, up_front, side

    def tentacle_flute(phi_d):
        # Bold, sculpted 5-lobe separation matching anh1.jpg Front, 3/4, Side & Bottom-Up views
        c1 = math.exp(-((phi_d - 33.0) / 7.5) ** 2)
        c2 = math.exp(-((phi_d - 96.0) / 8.5) ** 2)
        c3 = 0.70 * math.exp(-((phi_d - 180.0) / 10.5) ** 2)
        cleft = clamp(c1 + c2 + c3, 0.0, 1.0)
        # Plump rounded lobe ribs at 0 deg (center), 58 deg (flanks), 130 deg (rear pair)
        l1 = 0.16 * math.exp(-((phi_d - 0.0) / 17.0) ** 2)
        l2 = 0.14 * math.exp(-((phi_d - 58.0) / 17.5) ** 2)
        l3 = 0.08 * math.exp(-((phi_d - 130.0) / 18.0) ** 2)
        rad_mult = 1.0 + l1 + l2 + l3 - 0.44 * cleft
        return rad_mult, cleft

    u_vals = [
        0.00, 0.05, 0.11, 0.17, 0.23, 0.29, 0.35, 0.40, 0.44,
        0.49, 0.55, 0.61, 0.68, 0.74, 0.80, 0.86, 0.91, 0.95, 0.975, 0.990, 0.996, 1.00
    ]
    n_long = len(u_vals) - 1

    def compute_ring_points(u):
        center, tang, up_f, side = eval_frame(u)
        tent_t = smoothstep(0.39, 0.54, u)
        pts = []
        clefts = []

        if u <= 0.0:
            for k, pd in enumerate(phi_deg):
                pr = phi_rad[k]
                pz = center.z + 0.048 * math.cos(pr)
                py = center.y + 0.010 * math.sin(pr)
                pts.append(Vector((0.0, py, pz)))
                clefts.append(0.0)
            return pts, clefts, 0.0

        if u >= 1.0:
            # Softly rounded-pointed tentacle tip (not a sharp needle!)
            for k, pd in enumerate(phi_deg):
                pr = phi_rad[k]
                offset = up_f * (0.008 * math.cos(pr)) + tang * (0.009 * (1.0 - math.cos(pr)) * -0.45)
                pt = center + offset
                pt.x = 0.0
                pts.append(pt)
                clefts.append(0.0)
            return pts, clefts, 1.0

        if u < 0.44:
            s = u / 0.44
            # Very soft, chubby rounded head dome (smooth circular side profile like anh1.jpg!)
            head_env = math.sin(math.pi * (0.12 + 0.76 * s)) ** 0.50
            rx = 0.170 * head_env
            r_up = 0.140 * head_env
            r_dn = 0.128 * head_env
        else:
            v = (u - 0.44) / 0.56
            # Lush, plump tulip-shaped tentacle bundle (fuller through mid-section, then curves inward smoothly!)
            taper_x = (math.cos(v * math.pi * 0.5) ** 0.58)
            taper_fb = (math.cos(v * math.pi * 0.5) ** 0.56)
            # Subtle shoulder fullness in upper half of tentacles
            bulge = 1.0 + 0.11 * math.exp(-((v - 0.22) / 0.24) ** 2)
            rx = 0.150 * taper_x * bulge
            r_up = 0.098 * taper_fb * bulge
            r_dn = 0.092 * taper_fb * bulge

        # Soft, BROAD rounded dual nape/brow lobes — clearly visible as 2 cute round red domes
        # peeking at 10:30 & 1:30 behind the yellow dome in Back view (Spec checklist!), while staying smooth in Front & 3/4!
        nape_u = math.exp(-((u - 0.23) / 0.19) ** 2)

        for k, pd in enumerate(phi_deg):
            pr = phi_rad[k]
            sx = math.sin(pr)
            cu = math.cos(pr)
            r_vert = r_up if cu >= 0.0 else r_dn

            lx = rx * sx
            lu = r_vert * cu

            if nape_u > 1e-4:
                # Broad rounded lobe peaking cleanly around phi = 44 deg (X ~ ±0.140, Z ~ +0.198 -> peeks roundly in Back view!)
                lobe_ang = math.exp(-((pd - 44.0) / 28.0) ** 2)
                center_dip = math.exp(-((pd - 0.0) / 18.0) ** 2)
                lx += 0.030 * nape_u * lobe_ang
                lu += 0.060 * nape_u * lobe_ang - 0.016 * nape_u * center_dip

            cleft_val = 0.0
            if tent_t > 1e-4:
                flute_mult, raw_cleft = tentacle_flute(pd)
                tip_fade = smoothstep(1.0, 0.85, u)
                eff_mult = lerp(1.0, flute_mult, tent_t * tip_fade)
                lx *= eff_mult
                lu *= eff_mult
                # Keep rear chin/center smooth near tip so Bottom-Up view has no dot dimple
                cleft_val = raw_cleft * tent_t * smoothstep(0.95, 0.84, u)

            pt = center + side * lx + up_f * lu
            if k == 0 or k == n_perim:
                pt.x = 0.0
            else:
                pt.x = max(0.001, pt.x)
            pts.append(pt)
            clefts.append(cleft_val)

        return pts, clefts, smoothstep(0.42, 1.0, u)

    all_raw = [compute_ring_points(u) for u in u_vals]
    min_y_raw = min(p.y for pts, _, _ in all_raw for p in pts)  # target: -0.450 m
    min_z_raw = min(p.z for pts, _, _ in all_raw for p in pts)  # target: -0.260 m

    y_anchor = -0.125
    y_cal = (-0.4500 - y_anchor) / (min_y_raw - y_anchor) if min_y_raw < y_anchor else 1.0
    z_anchor = 0.020
    z_cal = (-0.2600 - z_anchor) / (min_z_raw - z_anchor) if min_z_raw < z_anchor else 1.0

    rings = []
    for i, (pts, clefts, tu) in enumerate(all_raw):
        ring_verts = []
        for k, pt in enumerate(pts):
            py = y_anchor + (pt.y - y_anchor) * y_cal
            pz = pt.z if pt.z >= z_anchor else (z_anchor + (pt.z - z_anchor) * z_cal)
            v = bm.verts.new((pt.x, py, pz))
            v[tent_u_layer] = tu
            v[cleft_layer] = clefts[k]
            ring_verts.append(v)
        rings.append(ring_verts)

    for i in range(n_long):
        r0 = rings[i]
        r1 = rings[i + 1]
        u_mid = 0.5 * (u_vals[i] + u_vals[i + 1])
        reg = REG_TENTACLE if u_mid >= 0.44 else REG_HEAD
        for k in range(n_perim):
            f = bm.faces.new((r0[k], r0[k + 1], r1[k + 1], r1[k]))
            f[reg_layer] = reg

    return create_mirrored_object("Part_HeadTentacles", bm)


def build_quad_dome_disc(bm, reg_layer, region_id, center, normal, radius, dome_height, back_depth, grid_n=5):
    """
    Construct a 100% all-quad watertight domed circular button/disc (zero triangles, zero N-gons, zero poles).
    Uses elliptical square-to-disc projection on front & back caps + circular outer rim bevel + side wall.
    """
    n_vec = normal.normalized()
    ref_up = Vector((0.0, 0.0, 1.0)) if abs(n_vec.z) < 0.9 else Vector((0.0, 1.0, 0.0))
    u_vec = ref_up.cross(n_vec).normalized()
    v_vec = n_vec.cross(u_vec).normalized()

    def sq_to_disc(gx, gy):
        dx = gx * math.sqrt(max(0.0, 1.0 - 0.5 * gy * gy))
        dy = gy * math.sqrt(max(0.0, 1.0 - 0.5 * gx * gx))
        return dx, dy

    def make_point(dx, dy, r_scale, z_off):
        return center + u_vec * (dx * radius * r_scale) + v_vec * (dy * radius * r_scale) + n_vec * z_off

    front_grid = [[None] * (grid_n + 1) for _ in range(grid_n + 1)]
    back_grid = [[None] * (grid_n + 1) for _ in range(grid_n + 1)]

    for iy in range(grid_n + 1):
        gy = -1.0 + 2.0 * (iy / grid_n)
        for ix in range(grid_n + 1):
            gx = -1.0 + 2.0 * (ix / grid_n)
            dx, dy = sq_to_disc(gx, gy)
            r2 = clamp(dx * dx + dy * dy, 0.0, 1.0)
            zf = dome_height * math.sqrt(max(0.0, 1.0 - 0.68 * r2))
            zb = -back_depth
            front_grid[iy][ix] = bm.verts.new(make_point(dx, dy, 0.89, zf))
            back_grid[iy][ix] = bm.verts.new(make_point(dx, dy, 0.94, zb))

    for iy in range(grid_n):
        for ix in range(grid_n):
            f_fr = bm.faces.new((
                front_grid[iy][ix],
                front_grid[iy][ix + 1],
                front_grid[iy + 1][ix + 1],
                front_grid[iy + 1][ix],
            ))
            f_fr[reg_layer] = region_id

            f_bk = bm.faces.new((
                back_grid[iy][ix],
                back_grid[iy + 1][ix],
                back_grid[iy + 1][ix + 1],
                back_grid[iy][ix + 1],
            ))
            f_bk[reg_layer] = region_id

    perim_coords = []
    perim_front = []
    perim_back = []
    for ix in range(grid_n):
        perim_coords.append((-1.0 + 2.0 * ix / grid_n, -1.0))
        perim_front.append(front_grid[0][ix])
        perim_back.append(back_grid[0][ix])
    for iy in range(grid_n):
        perim_coords.append((1.0, -1.0 + 2.0 * iy / grid_n))
        perim_front.append(front_grid[iy][grid_n])
        perim_back.append(back_grid[iy][grid_n])
    for ix in range(grid_n, 0, -1):
        perim_coords.append((-1.0 + 2.0 * ix / grid_n, 1.0))
        perim_front.append(front_grid[grid_n][ix])
        perim_back.append(back_grid[grid_n][ix])
    for iy in range(grid_n, 0, -1):
        perim_coords.append((-1.0, -1.0 + 2.0 * iy / grid_n))
        perim_front.append(front_grid[iy][0])
        perim_back.append(back_grid[iy][0])

    rim_ring = []
    for gx, gy in perim_coords:
        dx, dy = sq_to_disc(gx, gy)
        mag = math.hypot(dx, dy)
        if mag > 1e-6:
            dx, dy = dx / mag, dy / mag
        rim_ring.append(bm.verts.new(make_point(dx, dy, 1.0, 0.16 * dome_height)))

    m = len(rim_ring)
    for k in range(m):
        kn = (k + 1) % m
        f1 = bm.faces.new((perim_front[k], rim_ring[k], rim_ring[kn], perim_front[kn]))
        f1[reg_layer] = region_id
        f2 = bm.faces.new((rim_ring[k], perim_back[k], perim_back[kn], rim_ring[kn]))
        f2[reg_layer] = region_id


def build_eyes(head_obj):
    """
    Build 2 symmetric layered circular eyes (Outer Black Ring R=0.058m + Proud White Center R=0.027m).
    Zero coplanar Z-fighting: black ring embedded into cheek, white center proud by +0.0045m.
    Angled gently outward, forward, and slightly upward so both eyes read cleanly in Front, 3/4, Side & Top-Down!
    """
    bm = bmesh.new()
    reg_layer = bm.faces.layers.int.new("region_id")

    # Spec eye center near (±0.155, -0.265, +0.072) — seated squarely on smooth convex mid-cheek
    # clear of the lower tentacle arch so the 360-deg black ring is 100% uninterrupted in Front, 3/4, Side & Top-Down!
    target_pos = Vector((0.155, -0.265, 0.072))
    ok, hit_loc, hit_norm, _ = head_obj.closest_point_on_mesh(target_pos)

    ideal_norm = Vector((0.92, -0.26, 0.28)).normalized()
    if ok:
        eye_norm = (hit_norm.normalized() * 0.55 + ideal_norm * 0.45).normalized()
        eye_center = hit_loc.lerp(target_pos, 0.35)
    else:
        eye_norm = ideal_norm
        eye_center = target_pos

    # 1. Outer Black Ring (#1A1A1A): R = 0.056 m, sleek domed button snugly seated on cheek (+0.008m),
    # rear wall embedded -0.024m inside head (zero gap, zero cheek clipping, clean Top-Down profile!)
    build_quad_dome_disc(
        bm, reg_layer, REG_EYE_BLACK,
        center=eye_center + eye_norm * 0.008,
        normal=eye_norm,
        radius=0.056,
        dome_height=0.017,
        back_depth=0.024,
        grid_n=5,
    )

    # 2. Inner White Center (#FFFFFF): R = 0.027 m, strictly proud +0.0045m above black dome (zero Z-fighting!)
    build_quad_dome_disc(
        bm, reg_layer, REG_EYE_WHITE,
        center=eye_center + eye_norm * 0.0225,
        normal=eye_norm,
        radius=0.027,
        dome_height=0.006,
        back_depth=0.009,
        grid_n=4,
    )

    return create_mirrored_object("Part_Eyes", bm)


# ==============================================================================
# PART 2: JOIN INTO SINGLE MESH, ASSIGN 6-ISLAND UV ATLAS & GENERATE 2K TEXTURE
# ==============================================================================

def join_and_assign_uvs(mantle_obj, head_obj, eyes_obj):
    """Join verified watertight shells into SK_Cuttlefish and unwrap cleanly into 6 UV islands."""
    def tag_vgroup(obj, name):
        vg = obj.vertex_groups.new(name=name)
        vg.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")

    tag_vgroup(mantle_obj, "_SRC_MANTLEFIN")
    tag_vgroup(head_obj, "_SRC_HEADTENT")
    tag_vgroup(eyes_obj, "_SRC_EYES")

    bpy.ops.object.select_all(action="DESELECT")
    mantle_obj.select_set(True)
    head_obj.select_set(True)
    eyes_obj.select_set(True)
    bpy.context.view_layer.objects.active = mantle_obj
    bpy.ops.object.join()

    obj = bpy.context.active_object
    obj.name = "SK_Cuttlefish"
    obj.data.name = "SK_Cuttlefish_Mesh"
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    uv_layer = bm.loops.layers.uv.verify()
    reg_layer = bm.faces.layers.int.get("region_id")
    cleft_layer = bm.verts.layers.float.get("cleft_depth")

    mantle_verts = {v for f in bm.faces if f[reg_layer] == REG_MANTLE for v in f.verts}
    y_min_m = min(v.co.y for v in mantle_verts)
    y_max_m = max(v.co.y for v in mantle_verts)

    def map_uv_box(box, u_local, v_local):
        u0, v0, u1, v1 = box
        return (lerp(u0, u1, clamp(u_local, 0.0, 1.0)), lerp(v0, v1, clamp(v_local, 0.0, 1.0)))

    for f in bm.faces:
        reg = f[reg_layer]
        for loop in f.loops:
            co = loop.vert.co
            if reg == REG_MANTLE:
                v_loc = (co.y - y_min_m) / max(1e-5, (y_max_m - y_min_m))
                z_base = -0.030 + 0.018 * (v_loc ** 1.1) + 0.088 * (v_loc ** 1.65)
                dz = max(0.001, co.z - z_base)
                # Conformal arc-length dome projection so spots on steep flanks NEVER stretch!
                ang = math.atan2(co.x, dz * 0.88)
                u_arc = 0.5 + (ang / math.pi) * 0.94
                u_planar = 0.5 + (co.x / 0.44)
                u_loc = lerp(u_planar, u_arc, 0.72)
                loop[uv_layer].uv = map_uv_box(UV_BOX_MANTLE, u_loc, v_loc)

            elif reg == REG_BELLY:
                u_loc = 0.5 + co.x / 0.48
                v_loc = (co.y + 0.16) / 0.64
                loop[uv_layer].uv = map_uv_box(UV_BOX_BELLY, u_loc, v_loc)

            elif reg == REG_FIN:
                u_loc = 0.5 + co.x / 0.66
                v_loc = (co.y + 0.16) / 0.64
                loop[uv_layer].uv = map_uv_box(UV_BOX_FIN, u_loc, v_loc)

            elif reg in (REG_HEAD, REG_TENTACLE):
                cd = loop.vert[cleft_layer] if cleft_layer else 0.0
                # Crisp dark-red #B3171D accent inside the sculpted inter-tentacle clefts
                u_loc = 0.18 + 0.76 * smoothstep(0.32, 0.85, cd)
                v_loc = clamp((co.z + 0.28) / 0.50, 0.05, 0.95)
                loop[uv_layer].uv = map_uv_box(UV_BOX_HEAD, u_loc, v_loc)

            elif reg == REG_EYE_BLACK:
                u_loc = clamp(0.5 + (co.y + 0.28) * 3.0, 0.1, 0.9)
                v_loc = clamp(0.5 + (co.z - 0.065) * 3.0, 0.1, 0.9)
                loop[uv_layer].uv = map_uv_box(UV_BOX_EYE_BLACK, u_loc, v_loc)

            elif reg == REG_EYE_WHITE:
                u_loc = clamp(0.5 + (co.y + 0.28) * 5.0, 0.1, 0.9)
                v_loc = clamp(0.5 + (co.z - 0.065) * 5.0, 0.1, 0.9)
                loop[uv_layer].uv = map_uv_box(UV_BOX_EYE_WHITE, u_loc, v_loc)

    bm.to_mesh(obj.data)
    bm.free()

    for poly in obj.data.polygons:
        poly.use_smooth = True

    return obj


def generate_2k_texture():
    """
    Generate crisp 2048x2048 sRGB PNG texture atlas with 4x4 supersampled hard-edged oval spots
    matching the Top-Down, Side, 3/4 & Back spot composition of anh1.jpg.
    """
    w = h = TEX_SIZE
    img_arr = np.zeros((h, w, 4), dtype=np.float32)
    img_arr[:, :, 3] = 1.0

    def fill_box(box, hex_col, pad_px=28):
        rgb = hex_to_srgb_float(hex_col)
        u0, v0, u1, v1 = box
        x0 = max(0, int(u0 * w) - pad_px)
        x1 = min(w, int(u1 * w) + pad_px)
        y0 = max(0, int(v0 * h) - pad_px)
        y1 = min(h, int(v1 * h) + pad_px)
        img_arr[y0:y1, x0:x1, 0] = rgb[0]
        img_arr[y0:y1, x0:x1, 1] = rgb[1]
        img_arr[y0:y1, x0:x1, 2] = rgb[2]

    fill_box(UV_BOX_MANTLE, PALETTE_HEX["mantle_yellow"], pad_px=32)
    fill_box(UV_BOX_BELLY, PALETTE_HEX["belly_cream"], pad_px=32)
    fill_box(UV_BOX_FIN, PALETTE_HEX["fin_edge"], pad_px=32)
    fill_box(UV_BOX_HEAD, PALETTE_HEX["head_red"], pad_px=32)
    fill_box(UV_BOX_EYE_BLACK, PALETTE_HEX["eye_black"], pad_px=28)
    fill_box(UV_BOX_EYE_WHITE, PALETTE_HEX["eye_white"], pad_px=28)

    # Crisp subtle dark-red cleft gradient in upper U half of UV_BOX_HEAD
    hu0, hv0, hu1, hv1 = UV_BOX_HEAD
    hx0 = max(0, int(hu0 * w) - 24)
    hx1 = min(w, int(hu1 * w) + 24)
    hy0 = max(0, int(hv0 * h) - 24)
    hy1 = min(h, int(hv1 * h) + 24)
    xs = (np.arange(hx0, hx1, dtype=np.float32) / w - hu0) / (hu1 - hu0)
    t_cleft = np.clip((xs - 0.42) / 0.34, 0.0, 1.0)
    t_cleft = t_cleft * t_cleft * (3.0 - 2.0 * t_cleft)
    c_red = np.array(hex_to_srgb_float(PALETTE_HEX["head_red"]), dtype=np.float32)
    c_dark = np.array(hex_to_srgb_float(PALETTE_HEX["tentacle_cleft"]), dtype=np.float32)
    head_grad = c_red[None, :] * (1.0 - t_cleft[:, None]) + c_dark[None, :] * t_cleft[:, None]
    img_arr[hy0:hy1, hx0:hx1, 0:3] = head_grad[None, :, :]

    # Crisp 4x4 MSAA hard-edged pale yellow oval spots (#FCE676) on Dorsal Mantle UV Island
    # Aspect calibrated for arc-length U (~0.56 m surface arc) vs V (~0.60 m length):
    # u_loc = 0.5 spine, <0.5 Right (-X), >0.5 Left (+X); v_loc = 0 front, 1 tail
    spots = [
        # Center / dorsal crown prominent ovals
        (0.42, 0.35, 0.072, 0.066,  6.0),   # Large prominent left-of-center oval
        (0.57, 0.17, 0.060, 0.052, -5.0),   # Medium front-right-center oval
        (0.64, 0.43, 0.068, 0.062, -8.0),   # Large mid-right oval
        (0.44, 0.61, 0.060, 0.056,  5.0),   # Medium-large rear-center oval
        (0.54, 0.74, 0.042, 0.040, -3.0),   # Small-medium rear oval
        (0.49, 0.86, 0.028, 0.030,  0.0),   # Small tail-tip oval

        # Left & right flank ovals (rounded & unstretched in Side, 3/4, Front & Back views!)
        (0.24, 0.24, 0.054, 0.046,  10.0),  # Front-right flank oval
        (0.19, 0.48, 0.062, 0.050,  10.0),  # Mid-right flank prominent oval
        (0.30, 0.72, 0.044, 0.038,   8.0),  # Rear-right flank oval
        (0.76, 0.25, 0.054, 0.046, -10.0),  # Front-left flank oval
        (0.81, 0.49, 0.062, 0.050, -10.0),  # Mid-left flank prominent oval
        (0.70, 0.71, 0.044, 0.038,  -8.0),  # Rear-left flank oval

        # Smaller accent ovals near front rim & lower flanks
        (0.37, 0.11, 0.040, 0.034,   4.0),  # Front-right small oval (visible in Front view)
        (0.69, 0.11, 0.038, 0.032,  -8.0),  # Front-left small oval (visible in Front view)
        (0.51, 0.50, 0.030, 0.028,   0.0),  # Small central accent oval
        (0.16, 0.66, 0.036, 0.030,  12.0),  # Low outer right flank small oval
        (0.84, 0.66, 0.036, 0.030, -12.0),  # Low outer left flank small oval
    ]

    mu0, mv0, mu1, mv1 = UV_BOX_MANTLE
    mw = mu1 - mu0
    mh = mv1 - mv0
    c_spot = np.array(hex_to_srgb_float(PALETTE_HEX["mantle_spot"]), dtype=np.float32)

    sub = np.array([-0.375, -0.125, 0.125, 0.375], dtype=np.float32)
    sx_off, sy_off = np.meshgrid(sub, sub)
    sx_off = sx_off.ravel()
    sy_off = sy_off.ravel()

    for su, sv, rrx, rry, tilt_deg in spots:
        cx_px = (mu0 + su * mw) * w
        cy_px = (mv0 + sv * mh) * h
        rx_px = rrx * mw * w
        ry_px = rry * mh * h
        pad = int(max(rx_px, ry_px) + 4)

        x0 = max(0, int(cx_px - pad))
        x1 = min(w, int(cx_px + pad + 1))
        y0 = max(0, int(cy_px - pad))
        y1 = min(h, int(cy_px + pad + 1))

        gx = np.arange(x0, x1, dtype=np.float32) + 0.5
        gy = np.arange(y0, y1, dtype=np.float32) + 0.5
        xx, yy = np.meshgrid(gx, gy)

        rad = math.radians(tilt_deg)
        ca, sa = math.cos(rad), math.sin(rad)

        cov = np.zeros_like(xx, dtype=np.float32)
        for ox, oy in zip(sx_off, sy_off):
            dx = (xx + ox) - cx_px
            dy = (yy + oy) - cy_px
            ex = (dx * ca + dy * sa) / rx_px
            ey = (-dx * sa + dy * ca) / ry_px
            cov += (ex * ex + ey * ey <= 1.0).astype(np.float32)
        cov /= float(len(sx_off))

        patch = img_arr[y0:y1, x0:x1, 0:3]
        img_arr[y0:y1, x0:x1, 0:3] = patch * (1.0 - cov[:, :, None]) + c_spot[None, None, :] * cov[:, :, None]

    img = bpy.data.images.new("T_Cuttlefish_2K", width=w, height=h, alpha=False)
    img.colorspace_settings.name = "sRGB"
    img.pixels.foreach_set(img_arr.ravel())
    img.pack()

    return img


def create_unlit_material(tex_img):
    """Single Flat Unlit material (ShaderNodeBackground -> Material Output -> KHR_materials_unlit)."""
    mat = bpy.data.materials.new(name="M_Cuttlefish_Unlit")
    mat.use_backface_culling = True

    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (400, 0)

    bg = nt.nodes.new("ShaderNodeBackground")
    bg.location = (150, 0)
    bg.inputs["Strength"].default_value = 1.0

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-200, 0)
    tex.image = tex_img
    tex.interpolation = "Linear"
    tex.extension = "EXTEND"

    nt.links.new(tex.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    return mat


# ==============================================================================
# PART 3: RIGGING (Armature_Cuttlefish + Hook_Socket) & SURGICAL WEIGHT PAINTING
# ==============================================================================

def build_armature():
    arm_data = bpy.data.armatures.new("Armature_Cuttlefish_Data")
    arm_obj = bpy.data.objects.new("Armature_Cuttlefish", arm_data)
    bpy.context.collection.objects.link(arm_obj)

    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")

    eb = arm_data.edit_bones

    def add_bone(name, head, tail, parent=None, connect=False, deform=True):
        b = eb.new(name)
        b.head = Vector(head)
        b.tail = Vector(tail)
        b.use_deform = deform
        if parent is not None:
            b.parent = parent
            b.use_connect = connect
        return b

    # Root at exact Swimming Pivot (0, 0, 0)
    b_root = add_bone("Root_Bone", (0.0, 0.0, 0.0), (0.0, 0.08, 0.0), parent=None, deform=False)

    # Spine chain (Mantle & Tail) — Spine_02_Tail starts slightly forward (Y=+0.14) for smooth organic S-curve tail bend
    b_sp1 = add_bone("Spine_01_Mantle", (0.0, -0.08, 0.02), (0.0, 0.14, 0.032), parent=b_root)
    b_sp2 = add_bone("Spine_02_Tail",   (0.0, 0.14, 0.032), (0.0, 0.44, 0.070), parent=b_sp1, connect=True)

    # Left Lateral Fin chain (+X = Character Left)
    b_fl1 = add_bone("Fin_L_01", (0.19, -0.06, -0.020), (0.25, 0.07, -0.012), parent=b_sp1)
    b_fl2 = add_bone("Fin_L_02", (0.25, 0.07, -0.012),  (0.18, 0.25, 0.028),  parent=b_fl1, connect=True)
    b_fl3 = add_bone("Fin_L_03", (0.18, 0.25, 0.028),   (0.05, 0.42, 0.070),  parent=b_fl2, connect=True)

    # Right Lateral Fin chain (-X = Character Right)
    b_fr1 = add_bone("Fin_R_01", (-0.19, -0.06, -0.020), (-0.25, 0.07, -0.012), parent=b_sp1)
    b_fr2 = add_bone("Fin_R_02", (-0.25, 0.07, -0.012),  (-0.18, 0.25, 0.028),  parent=b_fr1, connect=True)
    b_fr3 = add_bone("Fin_R_03", (-0.18, 0.25, 0.028),   (-0.05, 0.42, 0.070),  parent=b_fr2, connect=True)

    # Head, Tentacles & Hook_Socket
    b_head = add_bone("Head_Bone", (0.0, -0.10, 0.02), (0.0, -0.34, 0.015), parent=b_root)
    b_t1 = add_bone("Tentacle_01", (0.0, -0.34, 0.00), (0.0, -0.40, -0.13), parent=b_head)
    b_t2 = add_bone("Tentacle_02", (0.0, -0.40, -0.13), (0.0, -0.34, -0.26), parent=b_t1, connect=True)
    b_hook = add_bone("Hook_Socket", (0.0, -0.425, -0.035), (0.0, -0.485, -0.035), parent=b_head, deform=False)

    for b in (b_root, b_sp1, b_sp2, b_fl1, b_fl2, b_fl3, b_fr1, b_fr2, b_fr3, b_head, b_t1, b_t2, b_hook):
        b.align_roll(Vector((0.0, 0.0, 1.0)))

    bpy.ops.object.mode_set(mode="OBJECT")
    arm_obj.location = (0.0, 0.0, 0.0)
    arm_obj.rotation_euler = (0.0, 0.0, 0.0)
    arm_obj.scale = (1.0, 1.0, 1.0)

    return arm_obj


def bind_and_clean_weights(mesh_obj, arm_obj):
    """Automatic Weights bind followed by surgical region cleanup & 4-bone normalization."""
    bpy.ops.object.select_all(action="DESELECT")
    mesh_obj.select_set(True)
    arm_obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")

    bm = bmesh.new()
    bm.from_mesh(mesh_obj.data)
    bm.verts.ensure_lookup_table()
    fin_u_layer = bm.verts.layers.float.get("fin_u")
    tent_u_layer = bm.verts.layers.float.get("tent_u")

    vg_src_mantle = mesh_obj.vertex_groups.get("_SRC_MANTLEFIN")
    vg_src_head = mesh_obj.vertex_groups.get("_SRC_HEADTENT")
    vg_src_eyes = mesh_obj.vertex_groups.get("_SRC_EYES")

    def in_group(v_idx, vg):
        if vg is None:
            return False
        try:
            return vg.weight(v_idx) > 0.5
        except RuntimeError:
            return False

    deform_bones = [
        "Spine_01_Mantle", "Spine_02_Tail",
        "Fin_L_01", "Fin_L_02", "Fin_L_03",
        "Fin_R_01", "Fin_R_02", "Fin_R_03",
        "Head_Bone", "Tentacle_01", "Tentacle_02",
    ]
    vgs = {}
    for bn in deform_bones:
        vg = mesh_obj.vertex_groups.get(bn)
        if vg is None:
            vg = mesh_obj.vertex_groups.new(name=bn)
        vgs[bn] = vg

    all_v_ids = list(range(len(mesh_obj.data.vertices)))
    for bn in deform_bones:
        vgs[bn].remove(all_v_ids)

    for v in bm.verts:
        vi = v.index
        co = v.co
        w_dict = {}

        if in_group(vi, vg_src_eyes):
            # Eyes: 100% rigid Head_Bone
            w_dict["Head_Bone"] = 1.0

        elif in_group(vi, vg_src_head):
            tu = v[tent_u_layer] if tent_u_layer else 0.0
            if tu <= 0.02:
                w_dict["Head_Bone"] = 1.0
            else:
                w_head = 1.0 - smoothstep(0.02, 0.36, tu)
                w_t2 = smoothstep(0.38, 0.84, tu)
                w_t1 = max(0.0, 1.0 - w_head - w_t2)
                if w_head > 1e-4:
                    w_dict["Head_Bone"] = w_head
                if w_t1 > 1e-4:
                    w_dict["Tentacle_01"] = w_t1
                if w_t2 > 1e-4:
                    w_dict["Tentacle_02"] = w_t2

        elif in_group(vi, vg_src_mantle):
            t_tail = smoothstep(0.04, 0.34, co.y)
            w_sp1 = 1.0 - t_tail
            w_sp2 = t_tail

            fu = v[fin_u_layer] if fin_u_layer else 0.0
            # Keep the cohesive spade tail tip (Y > 0.35 or |X| < 0.06) smoothly anchored to Spine_02_Tail
            # so tail flailing never pinches or splits the tip!
            side_mask = smoothstep(0.045, 0.110, abs(co.x)) * smoothstep(0.420, 0.310, co.y)
            eff_fin = smoothstep(0.06, 0.90, fu) * side_mask

            if eff_fin <= 1e-4:
                if w_sp1 > 1e-4:
                    w_dict["Spine_01_Mantle"] = w_sp1
                if w_sp2 > 1e-4:
                    w_dict["Spine_02_Tail"] = w_sp2
            else:
                side_prefix = "Fin_L_" if co.x >= 0.0 else "Fin_R_"
                y = co.y
                raw_f1 = math.exp(-((y - (-0.01)) / 0.14) ** 2) + (1.0 if y < -0.01 else 0.0)
                raw_f2 = math.exp(-((y - 0.16) / 0.13) ** 2)
                raw_f3 = math.exp(-((y - 0.34) / 0.13) ** 2) + (1.0 if y > 0.34 else 0.0)
                f_sum = raw_f1 + raw_f2 + raw_f3
                f1, f2, f3 = raw_f1 / f_sum, raw_f2 / f_sum, raw_f3 / f_sum

                core_part = 1.0 - eff_fin
                if core_part * w_sp1 > 1e-4:
                    w_dict["Spine_01_Mantle"] = core_part * w_sp1
                if core_part * w_sp2 > 1e-4:
                    w_dict["Spine_02_Tail"] = core_part * w_sp2
                if eff_fin * f1 > 1e-4:
                    w_dict[side_prefix + "01"] = eff_fin * f1
                if eff_fin * f2 > 1e-4:
                    w_dict[side_prefix + "02"] = eff_fin * f2
                if eff_fin * f3 > 1e-4:
                    w_dict[side_prefix + "03"] = eff_fin * f3
        else:
            w_dict["Spine_01_Mantle"] = 1.0

        items = sorted(w_dict.items(), key=lambda kv: kv[1], reverse=True)[:4]
        tot = sum(val for _, val in items)
        for bn, val in items:
            vgs[bn].add([vi], val / tot, "REPLACE")

    bm.free()

    for tmp_name in ("_SRC_MANTLEFIN", "_SRC_HEADTENT", "_SRC_EYES"):
        vg_tmp = mesh_obj.vertex_groups.get(tmp_name)
        if vg_tmp is not None:
            mesh_obj.vertex_groups.remove(vg_tmp)


# ==============================================================================
# PART 4: 4 SEAMLESS LOOPING ANIMATION ACTIONS (30 FPS, BLENDER 5.3 NLA STRIPS)
# ==============================================================================

def reset_pose(arm_obj):
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "XYZ"
        pb.location = (0.0, 0.0, 0.0)
        pb.rotation_euler = (0.0, 0.0, 0.0)
        pb.scale = (1.0, 1.0, 1.0)


def build_nla_action(arm_obj, name, num_frames, pose_fn):
    """Create seamless looping Action with Blender 5.3 Action Slot & dedicated NLA Track."""
    act = bpy.data.actions.new(name=name)
    act.use_fake_user = True
    slot = act.slots.new(id_type="OBJECT", name=f"{name}_Slot")

    arm_obj.animation_data.action = act
    arm_obj.animation_data.action_slot = slot

    reset_pose(arm_obj)
    bones = arm_obj.pose.bones

    # Frame 1 .. num_frames + 1 (exact periodic loop: frame num_frames+1 == frame 1; duration = num_frames / 30 s)
    for f in range(1, num_frames + 2):
        phi = 2.0 * math.pi * ((f - 1) / float(num_frames))
        reset_pose(arm_obj)
        pose_fn(bones, phi)
        for pb in bones:
            if pb.name == "Hook_Socket":
                continue
            if pb.location.length > 1e-6 or pb.name == "Root_Bone":
                pb.keyframe_insert(data_path="location", frame=f)
            pb.keyframe_insert(data_path="rotation_euler", frame=f)
            if (pb.scale - Vector((1.0, 1.0, 1.0))).length > 1e-6 or pb.name == "Spine_01_Mantle":
                pb.keyframe_insert(data_path="scale", frame=f)

    if len(act.layers) > 0 and len(act.layers[0].strips) > 0:
        chbag = act.layers[0].strips[0].channelbag(slot)
        if chbag is not None:
            for fc in chbag.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER"
                    kp.handle_left_type = "AUTO_CLAMPED"
                    kp.handle_right_type = "AUTO_CLAMPED"

    act.use_frame_range = True
    act.frame_start = 1.0
    act.frame_end = float(num_frames + 1)

    trk = arm_obj.animation_data.nla_tracks.new()
    trk.name = name
    strip = trk.strips.new(name=name, start=1, action=act)
    strip.action_slot = slot
    strip.frame_start = 1.0
    strip.frame_end = float(num_frames + 1)
    trk.mute = False


def build_all_animations(arm_obj):
    bpy.context.scene.render.fps = FPS
    if arm_obj.animation_data is None:
        arm_obj.animation_data_create()

    d2r = math.radians

    # 1. Swim (45 frames @ 30 FPS = 1.500 s, smooth underwater hovering)
    def anim_swim(b, phi):
        s1 = math.sin(phi)
        c1 = math.cos(phi)

        b["Root_Bone"].location = (0.0, 0.010 * c1, 0.018 * s1)
        b["Root_Bone"].rotation_euler = (d2r(3.2 * c1), 0.0, 0.0)

        pulse = 0.036 * s1
        b["Spine_01_Mantle"].rotation_euler = (d2r(-3.8 * c1), 0.0, 0.0)
        b["Spine_01_Mantle"].scale = (1.0 + pulse, 1.0 - 0.50 * pulse, 1.0 + pulse)
        b["Spine_02_Tail"].rotation_euler = (d2r(6.5 * math.sin(phi - 1.1)), 0.0, 0.0)

        w_phi = 2.0 * phi
        b["Fin_L_01"].rotation_euler = (d2r(3.5 * math.sin(w_phi)),       d2r(20.0 * math.sin(w_phi)),       0.0)
        b["Fin_L_02"].rotation_euler = (d2r(4.5 * math.sin(w_phi - 1.9)), d2r(24.0 * math.sin(w_phi - 1.9)), 0.0)
        b["Fin_L_03"].rotation_euler = (d2r(4.5 * math.sin(w_phi - 3.8)), d2r(18.0 * math.sin(w_phi - 3.8)), 0.0)

        b["Fin_R_01"].rotation_euler = (d2r(3.5 * math.sin(w_phi)),       d2r(-20.0 * math.sin(w_phi)),      0.0)
        b["Fin_R_02"].rotation_euler = (d2r(4.5 * math.sin(w_phi - 1.9)), d2r(-24.0 * math.sin(w_phi - 1.9)),0.0)
        b["Fin_R_03"].rotation_euler = (d2r(4.5 * math.sin(w_phi - 3.8)), d2r(-18.0 * math.sin(w_phi - 3.8)),0.0)

        b["Head_Bone"].rotation_euler = (d2r(-2.8 * c1), 0.0, 0.0)
        b["Tentacle_01"].rotation_euler = (d2r(10.0 * math.sin(phi - 0.7)), 0.0, 0.0)
        b["Tentacle_02"].rotation_euler = (d2r(15.0 * math.sin(phi - 1.6)), 0.0, 0.0)

    # 2. Bite_Struggle (25 frames @ 30 FPS = 0.833 s, frantic hooked thrashing)
    def anim_bite_struggle(b, phi):
        s1 = math.sin(phi)
        s2 = math.sin(2.0 * phi)
        c2 = math.cos(2.0 * phi)
        s3 = math.sin(3.0 * phi)

        b["Root_Bone"].location = (0.020 * s2, 0.014 * c2, 0.016 * s1)
        b["Root_Bone"].rotation_euler = (d2r(9.0 * s1), d2r(12.0 * c2), d2r(13.0 * s2))

        b["Head_Bone"].rotation_euler = (d2r(12.0 * c2), d2r(8.0 * s1), d2r(-20.0 * s2))
        b["Spine_01_Mantle"].rotation_euler = (d2r(-10.0 * s1), d2r(-8.0 * c2), d2r(20.0 * s2))
        b["Spine_01_Mantle"].scale = (1.0 + 0.050 * s2, 1.0 - 0.035 * s2, 1.0 + 0.050 * s2)
        b["Spine_02_Tail"].rotation_euler = (d2r(10.0 * math.sin(2.0 * phi - 0.9)), 0.0, d2r(22.0 * math.sin(2.0 * phi - 0.8)))

        b["Fin_L_01"].rotation_euler = (d2r(6.0 * s3), d2r(30.0 * math.sin(3.0 * phi)),        0.0)
        b["Fin_L_02"].rotation_euler = (d2r(8.0 * s3), d2r(32.0 * math.sin(3.0 * phi - 1.4)),  0.0)
        b["Fin_L_03"].rotation_euler = (d2r(5.0 * s3), d2r(18.0 * math.sin(3.0 * phi - 2.8)),  0.0)

        b["Fin_R_01"].rotation_euler = (d2r(-6.0 * s3), d2r(-30.0 * math.sin(3.0 * phi + 0.7)), 0.0)
        b["Fin_R_02"].rotation_euler = (d2r(-8.0 * s3), d2r(-32.0 * math.sin(3.0 * phi - 0.7)), 0.0)
        b["Fin_R_03"].rotation_euler = (d2r(-5.0 * s3), d2r(-18.0 * math.sin(3.0 * phi - 2.1)), 0.0)

        b["Tentacle_01"].rotation_euler = (d2r(22.0 * s2), d2r(15.0 * c2), d2r(18.0 * s1))
        b["Tentacle_02"].rotation_euler = (d2r(26.0 * math.sin(2.0 * phi - 1.0)), d2r(-18.0 * s2), d2r(-22.0 * c2))

    # 3. Pull_Line (36 frames @ 30 FPS = 1.200 s, swimming/straining against taut line at Hook_Socket)
    def anim_pull_line(b, phi):
        s1 = math.sin(phi)
        c1 = math.cos(phi)
        s2 = math.sin(2.0 * phi)

        b["Root_Bone"].location = (0.008 * s1, 0.024 + 0.020 * s2, -0.008 + 0.009 * c1)
        b["Root_Bone"].rotation_euler = (d2r(-14.0 + 3.5 * c1), d2r(5.0 * s1), d2r(5.0 * s1))

        b["Spine_01_Mantle"].rotation_euler = (d2r(-5.0 + 8.0 * s2), 0.0, d2r(14.0 * s1))
        b["Spine_01_Mantle"].scale = (1.0 - 0.042 * s2, 1.0 + 0.052 * s2, 1.0 - 0.042 * s2)
        b["Spine_02_Tail"].rotation_euler = (d2r(11.0 * math.sin(2.0 * phi - 1.1)), 0.0, d2r(22.0 * math.sin(phi - 1.0)))

        w_phi = 3.0 * phi
        b["Fin_L_01"].rotation_euler = (d2r(5.0 * math.sin(w_phi)),       d2r(28.0 * math.sin(w_phi)),       0.0)
        b["Fin_L_02"].rotation_euler = (d2r(7.0 * math.sin(w_phi - 1.7)), d2r(32.0 * math.sin(w_phi - 1.7)), 0.0)
        b["Fin_L_03"].rotation_euler = (d2r(6.0 * math.sin(w_phi - 3.4)), d2r(22.0 * math.sin(w_phi - 3.4)), 0.0)

        b["Fin_R_01"].rotation_euler = (d2r(5.0 * math.sin(w_phi)),       d2r(-28.0 * math.sin(w_phi)),      0.0)
        b["Fin_R_02"].rotation_euler = (d2r(7.0 * math.sin(w_phi - 1.7)), d2r(-32.0 * math.sin(w_phi - 1.7)),0.0)
        b["Fin_R_03"].rotation_euler = (d2r(6.0 * math.sin(w_phi - 3.4)), d2r(-22.0 * math.sin(w_phi - 3.4)),0.0)

        b["Head_Bone"].rotation_euler = (d2r(9.0 - 3.0 * s2), 0.0, d2r(-5.0 * s1))
        b["Tentacle_01"].rotation_euler = (d2r(22.0 + 6.0 * s2), 0.0, d2r(-7.0 * s1))
        b["Tentacle_02"].rotation_euler = (d2r(16.0 + 8.0 * math.sin(2.0 * phi - 0.8)), 0.0, d2r(-9.0 * s1))

    # 4. Caught_Tail_Flail (30 frames @ 30 FPS = 1.000 s, dangling upright from Hook_Socket!)
    def anim_caught_tail_flail(b, phi):
        s1 = math.sin(phi)
        c1 = math.cos(phi)
        s2 = math.sin(2.0 * phi)
        c2 = math.cos(2.0 * phi)
        s3 = math.sin(3.0 * phi)

        # Rotate nearly vertical (-82 deg around local X -> Head & Hook_Socket point UP, Tail dangles DOWN!)
        b["Root_Bone"].location = (0.014 * s2, 0.0, 0.010 * c2)
        b["Root_Bone"].rotation_euler = (d2r(-82.0 + 5.0 * s1), d2r(10.0 * c2), d2r(8.0 * s2))

        # Rapid continuous side-to-side tail flail with smooth organic arc
        b["Spine_01_Mantle"].rotation_euler = (d2r(7.0 * c2), d2r(10.0 * s2), d2r(20.0 * s2))
        b["Spine_01_Mantle"].scale = (1.0 + 0.025 * s2, 1.0, 1.0 + 0.025 * s2)
        b["Spine_02_Tail"].rotation_euler = (d2r(9.0 * math.sin(2.0 * phi - 0.8)), 0.0, d2r(26.0 * math.sin(2.0 * phi - 0.7)))

        # Vigorous fluttering fin vibrations in air
        b["Fin_L_01"].rotation_euler = (d2r(6.0 * s3), d2r(26.0 * math.sin(3.0 * phi)),        0.0)
        b["Fin_L_02"].rotation_euler = (d2r(7.0 * s3), d2r(30.0 * math.sin(3.0 * phi - 1.1)),  0.0)
        b["Fin_L_03"].rotation_euler = (d2r(5.0 * s3), d2r(16.0 * math.sin(3.0 * phi - 2.2)),  0.0)

        b["Fin_R_01"].rotation_euler = (d2r(-6.0 * s3), d2r(-26.0 * math.sin(3.0 * phi + 0.5)), 0.0)
        b["Fin_R_02"].rotation_euler = (d2r(-7.0 * s3), d2r(-30.0 * math.sin(3.0 * phi - 0.6)), 0.0)
        b["Fin_R_03"].rotation_euler = (d2r(-5.0 * s3), d2r(-16.0 * math.sin(3.0 * phi - 1.7)), 0.0)

        # Head aligned cleanly beneath Hook_Socket; tentacles stretch & twist reflexively UPWARD toward Hook_Socket!
        b["Head_Bone"].rotation_euler = (d2r(-5.0 + 4.0 * s1), d2r(-6.0 * c2), d2r(-8.0 * s2))
        b["Tentacle_01"].rotation_euler = (d2r(-14.0 + 14.0 * s2), d2r(18.0 * c1), d2r(14.0 * s1))
        b["Tentacle_02"].rotation_euler = (d2r(-12.0 + 16.0 * c2), d2r(-22.0 * s1), d2r(-16.0 * c1))

    build_nla_action(arm_obj, "Swim", 45, anim_swim)
    build_nla_action(arm_obj, "Bite_Struggle", 25, anim_bite_struggle)
    build_nla_action(arm_obj, "Pull_Line", 36, anim_pull_line)
    build_nla_action(arm_obj, "Caught_Tail_Flail", 30, anim_caught_tail_flail)

    arm_obj.animation_data.action = None
    for trk in arm_obj.animation_data.nla_tracks:
        trk.mute = True
    reset_pose(arm_obj)
    bpy.context.scene.frame_set(1)


# ==============================================================================
# PART 5: PREVIEW RENDER (1024x1024 WHITE BG, STANDARD) & DIAGNOSTIC SHEETS
# ==============================================================================

def setup_render_scene(res_x=1024, res_y=1024):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 1
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0

    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False

    # View Transform = Standard (exact sRGB match to 7 HEX codes!)
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0

    world = bpy.data.worlds.new("Preview_White_World")
    scene.world = world
    w_nt = world.node_tree
    w_nt.nodes.clear()
    w_out = w_nt.nodes.new("ShaderNodeOutputWorld")
    w_bg = w_nt.nodes.new("ShaderNodeBackground")
    w_bg.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    w_bg.inputs["Strength"].default_value = 1.0
    w_nt.links.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    return world


def make_camera(name, loc, target=(0.0, 0.0, -0.01), ortho=False, ortho_scale=1.10, lens=58.0):
    cam_data = bpy.data.cameras.new(name + "_Data")
    cam_data.type = "ORTHO" if ortho else "PERSP"
    if ortho:
        cam_data.ortho_scale = ortho_scale
    else:
        cam_data.lens = lens
    cam_obj = bpy.data.objects.new(name, cam_data)
    bpy.context.collection.objects.link(cam_obj)
    cam_obj.location = Vector(loc)
    direction = Vector(target) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return cam_obj


def render_preview_and_diagnostics(arm_obj):
    scene = bpy.context.scene
    world = setup_render_scene(1024, 1024)

    # 1. Official 1024x1024 3/4 Hero Preview facing LEFT-FRONT (exact match to anh1.jpg top-center!)
    # Camera at (+X, -Y, +Z) shows left-facing hero profile: eyes, red brow lobes, curved tentacles,
    # full yellow spotted mantle dome, sweeping lateral fin skirt, and smooth cream ventral belly!
    cam_hero = make_camera(
        "Temp_Preview_Cam",
        loc=(1.42, -1.08, 0.44),
        target=(0.0, 0.01, -0.01),
        ortho=False,
        lens=62.0,
    )
    scene.camera = cam_hero
    scene.render.filepath = OUT_PREVIEW
    bpy.ops.render.render(write_still=True)

    # 2. Optional Diagnostic Contact Sheets (6-view turnaround + 4 animation peak poses)
    if DIAG_DIR:
        os.makedirs(DIAG_DIR, exist_ok=True)
        setup_render_scene(512, 512)

        # Matches exact layout & orientation of anh1.jpg!
        views = [
            ("front",  (0.0, -1.8, 0.0),     (0.0, 0.0, -0.01), True,  0.88),
            ("3_4",    (1.42, -1.08, 0.44),  (0.0, 0.01, -0.01), False, 1.0),
            ("side",   (1.8, 0.0, 0.0),      (0.0, 0.0, -0.01), True,  1.04),
            ("top",    (0.0, 0.001, 1.8),    (0.0, 0.0, 0.0),   True,  1.04),
            ("bottom", (0.0, 0.001, -1.8),   (0.0, 0.0, 0.0),   True,  1.04),
            ("back",   (0.0, 1.8, 0.02),     (0.0, 0.0, -0.01), True,  0.88),
        ]
        tiles = []
        for vname, loc, tgt, is_ortho, oscale in views:
            c = make_camera(f"Temp_Diag_{vname}", loc=loc, target=tgt, ortho=is_ortho, ortho_scale=oscale, lens=62.0)
            if vname == "top":
                c.rotation_euler = (0.0, 0.0, 0.0)
            elif vname == "bottom":
                c.rotation_euler = (math.pi, 0.0, math.pi)
            scene.camera = c
            tile_path = os.path.join(DIAG_DIR, f"_tile_{vname}.png")
            scene.render.filepath = tile_path
            bpy.ops.render.render(write_still=True)
            img_t = bpy.data.images.load(tile_path)
            arr = np.empty(512 * 512 * 4, dtype=np.float32)
            img_t.pixels.foreach_get(arr)
            tiles.append(arr.reshape((512, 512, 4)))
            bpy.data.images.remove(img_t)
            bpy.data.objects.remove(c, do_unlink=True)

        sheet = np.ones((1024, 1536, 4), dtype=np.float32)
        sheet[512:1024, 0:512] = tiles[0]     # Top-left: Front
        sheet[512:1024, 512:1024] = tiles[1]  # Top-mid: 3/4
        sheet[512:1024, 1024:1536] = tiles[2] # Top-right: Side
        sheet[0:512, 0:512] = tiles[3]        # Bottom-left: Top-Down
        sheet[0:512, 512:1024] = tiles[4]     # Bottom-mid: Bottom-Up
        sheet[0:512, 1024:1536] = tiles[5]    # Bottom-right: Back

        s_img = bpy.data.images.new("Diag_6View", 1536, 1024, alpha=False)
        s_img.colorspace_settings.name = "sRGB"
        s_img.pixels.foreach_set(sheet.ravel())
        s_img.filepath_raw = os.path.join(DIAG_DIR, "diag_6view_turnaround.png")
        s_img.file_format = "PNG"
        s_img.save()
        bpy.data.images.remove(s_img)

        anim_checks = [
            ("Swim", 12),
            ("Bite_Struggle", 7),
            ("Pull_Line", 10),
            ("Caught_Tail_Flail", 8),
        ]
        anim_tiles = []
        c_anim = make_camera("Temp_Diag_Anim", loc=(1.55, -1.20, 0.48), target=(0.0, 0.0, 0.0), ortho=False, lens=54.0)
        scene.camera = c_anim
        for aname, frame_idx in anim_checks:
            for trk in arm_obj.animation_data.nla_tracks:
                trk.mute = (trk.name != aname)
            scene.frame_set(frame_idx)
            bpy.context.view_layer.update()
            apath = os.path.join(DIAG_DIR, f"_anim_{aname}.png")
            scene.render.filepath = apath
            bpy.ops.render.render(write_still=True)
            img_a = bpy.data.images.load(apath)
            arr = np.empty(512 * 512 * 4, dtype=np.float32)
            img_a.pixels.foreach_get(arr)
            anim_tiles.append(arr.reshape((512, 512, 4)))
            bpy.data.images.remove(img_a)
        bpy.data.objects.remove(c_anim, do_unlink=True)

        asheet = np.ones((1024, 1024, 4), dtype=np.float32)
        asheet[512:1024, 0:512] = anim_tiles[0]     # Top-left: Swim
        asheet[512:1024, 512:1024] = anim_tiles[1]  # Top-right: Bite_Struggle
        asheet[0:512, 0:512] = anim_tiles[2]        # Bottom-left: Pull_Line
        asheet[0:512, 512:1024] = anim_tiles[3]     # Bottom-right: Caught_Tail_Flail
        a_img = bpy.data.images.new("Diag_4Anims", 1024, 1024, alpha=False)
        a_img.colorspace_settings.name = "sRGB"
        a_img.pixels.foreach_set(asheet.ravel())
        a_img.filepath_raw = os.path.join(DIAG_DIR, "diag_4anims_poses.png")
        a_img.file_format = "PNG"
        a_img.save()
        bpy.data.images.remove(a_img)

        for fn in os.listdir(DIAG_DIR):
            if fn.startswith("_tile_") or fn.startswith("_anim_"):
                try:
                    os.remove(os.path.join(DIAG_DIR, fn))
                except OSError:
                    pass

    bpy.data.objects.remove(cam_hero, do_unlink=True)
    scene.camera = None
    scene.world = None
    bpy.data.worlds.remove(world, do_unlink=True)


# ==============================================================================
# PART 6: CLEAN EXPORT (.BLEND + .GLB) & MANDATORY ACCEPTANCE AUDIT
# ==============================================================================

def export_assets(arm_obj, mesh_obj):
    arm_obj.animation_data.action = None
    for trk in arm_obj.animation_data.nla_tracks:
        trk.mute = False
    reset_pose(arm_obj)
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()

    bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)

    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    mesh_obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj

    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=False,                # Preserve Armature / Skinning
        export_skins=True,
        export_def_bones=False,            # Preserve Hook_Socket non-deforming bone
        export_animations=True,
        export_animation_mode="NLA_TRACKS",
        export_nla_strips=True,
        export_anim_slide_to_zero=True,    # Frame 1 -> t=0.000s (exact 45 / 25 / 36 / 30 frame loop durations)
        export_force_sampling=True,
        export_normals=True,
        export_texcoords=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_lights=False,
        export_cameras=False,
    )


def run_acceptance_audit(arm_obj, mesh_obj):
    bm = bmesh.new()
    bm.from_mesh(mesh_obj.data)
    reg_layer = bm.faces.layers.int.get("region_id")

    non_manifold_edges = sum(1 for e in bm.edges if not e.is_manifold)
    boundary_edges = sum(1 for e in bm.edges if e.is_boundary)
    ngons = sum(1 for f in bm.faces if len(f.verts) > 4)
    loose_verts = sum(1 for v in bm.verts if len(v.link_edges) == 0)

    part_names = {
        "Mantle + Belly":   {REG_MANTLE, REG_BELLY},
        "Lateral Fin":      {REG_FIN},
        "Head + Tentacles": {REG_HEAD, REG_TENTACLE},
        "Eyes (x2)":        {REG_EYE_BLACK, REG_EYE_WHITE},
    }
    part_stats = {}
    total_tris = 0
    for pname, rset in part_names.items():
        tris = 0
        vset = set()
        for f in bm.faces:
            if f[reg_layer] in rset:
                tris += len(f.verts) - 2
                for v in f.verts:
                    vset.add(v.index)
        part_stats[pname] = (tris, len(vset))
        total_tris += tris

    total_verts = len(bm.verts)
    total_faces = len(bm.faces)

    xs = [v.co.x for v in bm.verts]
    ys = [v.co.y for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    bb_x = (min(xs), max(xs), max(xs) - min(xs))
    bb_y_gltf = (min(zs), max(zs), max(zs) - min(zs))
    bb_z_gltf = (-max(ys), -min(ys), max(ys) - min(ys))
    bm.free()

    max_inf = 0
    unnorm_verts = 0
    for v in mesh_obj.data.vertices:
        max_inf = max(max_inf, len(v.groups))
        if abs(sum(g.weight for g in v.groups) - 1.0) > 1e-3:
            unnorm_verts += 1

    glb_size = os.path.getsize(OUT_GLB)
    with open(OUT_GLB, "rb") as f:
        magic, ver, length = struct.unpack("<4sII", f.read(12))
        clen, ctype = struct.unpack("<I4s", f.read(8))
        gltf = json.loads(f.read(clen).decode("utf-8"))

    glb_meshes = gltf.get("meshes", [])
    glb_prims = sum(len(m.get("primitives", [])) for m in glb_meshes)
    glb_mats = gltf.get("materials", [])
    glb_nodes = [n.get("name") for n in gltf.get("nodes", [])]
    glb_anims = gltf.get("animations", [])
    glb_cams = gltf.get("cameras", [])
    glb_lights = gltf.get("extensions", {}).get("KHR_lights_punctual", {}).get("lights", [])
    glb_exts = gltf.get("extensionsUsed", [])

    anim_summary = []
    accessors = gltf.get("accessors", [])
    for a in glb_anims:
        max_t = 0.0
        for s in a.get("samplers", []):
            acc = accessors[s["input"]]
            if "max" in acc and acc["max"]:
                max_t = max(max_t, acc["max"][0])
        anim_summary.append((a.get("name"), len(a.get("channels", [])), max_t))

    print("\n" + "=" * 72)
    print("  ACCEPTANCE AUDIT REPORT — SK_Cuttlefish (Blender 5.3)")
    print("=" * 72)
    print(f"Total Vertices  : {total_verts}")
    print(f"Total Polygons  : {total_faces} (N-gons: {ngons})")
    print(f"Total Triangles : {total_tris}  [Target LOD0: 2,400 - 4,200]")
    print("-" * 72)
    print("Part Breakdown:")
    for pname, (t_cnt, v_cnt) in part_stats.items():
        print(f"  - {pname:<18}: {t_cnt:4d} Tris | {v_cnt:4d} Verts")
    print("-" * 72)
    print(f"Topology Checks : Non-Manifold={non_manifold_edges}, OpenBoundary={boundary_edges}, "
          f"N-gons={ngons}, LooseVerts={loose_verts}")
    print(f"Weight Checks   : MaxInfluences={max_inf} (<=4), UnnormalizedVerts={unnorm_verts}")
    print(f"Pivot (Origin)  : {tuple(round(c, 5) for c in mesh_obj.location)} | "
          f"Scale={tuple(round(c, 5) for c in mesh_obj.scale)}")
    print(f"BBox (glTF Y-Up):")
    print(f"  - Length (Z)  : {bb_z_gltf[2]:.4f} m  ({bb_z_gltf[0]:+.4f} -> {bb_z_gltf[1]:+.4f})  [Target: 0.9000 m]")
    print(f"  - Width  (X)  : {bb_x[2]:.4f} m  ({bb_x[0]:+.4f} -> {bb_x[1]:+.4f})  [Target: 0.6200 m]")
    print(f"  - Height (Y)  : {bb_y_gltf[2]:.4f} m  ({bb_y_gltf[0]:+.4f} -> {bb_y_gltf[1]:+.4f})  [Target: 0.5000 m]")
    print("-" * 72)
    print(f"GLB File        : {OUT_GLB} ({glb_size / 1024.0:.1f} KB)")
    print(f"GLB Metrics     : Meshes={len(glb_meshes)}, Primitives/DrawCalls={glb_prims}, "
          f"Materials={len(glb_mats)}, Extensions={glb_exts}")
    print(f"GLB Hygiene     : Cameras={len(glb_cams)}, Lights={len(glb_lights)}")
    print(f"Armature Bones  : {[b.name for b in arm_obj.data.bones]}")
    print(f"Hook_Socket In  : {'Hook_Socket' in glb_nodes} (parent={arm_obj.data.bones['Hook_Socket'].parent.name})")
    print(f"GLB Animations ({len(anim_summary)}):")
    for aname, n_ch, dur in anim_summary:
        print(f"  - {aname:<20}: {n_ch:2d} channels | {dur:.3f} s ({round(dur * FPS)} frames @ {FPS} FPS)")
    print("=" * 72 + "\n")

    assert non_manifold_edges == 0, f"Found {non_manifold_edges} non-manifold edges!"
    assert boundary_edges == 0, f"Found {boundary_edges} open boundary edges!"
    assert ngons == 0, f"Found {ngons} N-gons!"
    assert loose_verts == 0, f"Found {loose_verts} loose vertices!"
    assert 2400 <= total_tris <= 4200, f"Total triangles {total_tris} outside [2400, 4200]!"
    assert unnorm_verts == 0, f"Found {unnorm_verts} unnormalized vertices!"
    assert max_inf <= 4, f"Max bone influences {max_inf} > 4!"
    assert len(glb_cams) == 0 and len(glb_lights) == 0, "Stray cameras or lights in GLB!"
    assert "Hook_Socket" in glb_nodes, "Hook_Socket missing from GLB!"
    expected_anims = {"Swim", "Bite_Struggle", "Pull_Line", "Caught_Tail_Flail"}
    exported_anims = {a[0] for a in anim_summary}
    assert expected_anims == exported_anims, f"Missing animations: {expected_anims - exported_anims}"


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    mantle_obj = build_mantle_and_fin()
    head_obj = build_head_and_tentacles()
    eyes_obj = build_eyes(head_obj)

    mesh_obj = join_and_assign_uvs(mantle_obj, head_obj, eyes_obj)
    tex_img = generate_2k_texture()
    mat = create_unlit_material(tex_img)
    mesh_obj.data.materials.append(mat)

    arm_obj = build_armature()
    bind_and_clean_weights(mesh_obj, arm_obj)

    build_all_animations(arm_obj)
    render_preview_and_diagnostics(arm_obj)

    export_assets(arm_obj, mesh_obj)
    run_acceptance_audit(arm_obj, mesh_obj)


if __name__ == "__main__":
    main()
