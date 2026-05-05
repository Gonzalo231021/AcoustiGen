import trimesh
import numpy as np
from trimesh.boolean import union, difference
from dataclasses import dataclass
from typing import Optional
from .noise_profiles import NOISE_PROFILES


@dataclass
class EnclosureParams:
    obj_w: float       # object width (mm)
    obj_h: float       # object height (mm)
    obj_d: float       # object depth (mm)
    category: str
    margin: float
    base_wall_t: float = 4.0
    has_front:  bool = False
    has_bottom: bool = False
    has_left:   bool = True
    has_right:  bool = True
    has_top:    bool = True
    double_wall: bool = False
    skin_t: float = 1.5   # outer/inner skin thickness for double wall (mm)


def _box(w: float, h: float, d: float, cx: float, cy: float, cz: float) -> trimesh.Trimesh:
    b = trimesh.creation.box(extents=[w, h, d])
    b.apply_translation([cx, cy, cz])
    return b


def _double_wall_voids(
    t_left, t_right, t_back, t_top, t_front, t_bottom,
    iw, ih, id_, tw, th, td,
    has_left, has_right, has_top, has_front, has_bottom,
    skin_t: float = 1.5,
) -> list:
    """Cut air-gap channels inside each wall for double-wall construction.
    Each channel is restricted to the face zone adjacent to the inner cavity
    to preserve solid corners for print strength.
    """
    EPS = 0.5
    min_gap = 1.0
    voids = []

    if has_left and t_left > 0:
        gap = t_left - 2 * skin_t
        if gap >= min_gap:
            voids.append(_box(gap, ih - 2*EPS, id_ - 2*EPS,
                              skin_t + gap/2,
                              t_bottom + ih/2,
                              t_front + id_/2))

    if has_right and t_right > 0:
        gap = t_right - 2 * skin_t
        if gap >= min_gap:
            voids.append(_box(gap, ih - 2*EPS, id_ - 2*EPS,
                              t_left + iw + skin_t + gap/2,
                              t_bottom + ih/2,
                              t_front + id_/2))

    if t_back > 0:
        gap = t_back - 2 * skin_t
        if gap >= min_gap:
            voids.append(_box(iw - 2*EPS, ih - 2*EPS, gap,
                              t_left + iw/2,
                              t_bottom + ih/2,
                              t_front + id_ + skin_t + gap/2))

    if has_top and t_top > 0:
        gap = t_top - 2 * skin_t
        if gap >= min_gap:
            voids.append(_box(tw - 2*EPS, gap, td - 2*EPS,
                              tw/2,
                              t_bottom + ih + skin_t + gap/2,
                              td/2))

    if has_front and t_front > 0:
        gap = t_front - 2 * skin_t
        if gap >= min_gap:
            voids.append(_box(iw - 2*EPS, ih - 2*EPS, gap,
                              t_left + iw/2,
                              t_bottom + ih/2,
                              skin_t + gap/2))

    if has_bottom and t_bottom > 0:
        gap = t_bottom - 2 * skin_t
        if gap >= min_gap:
            voids.append(_box(tw - 2*EPS, gap, td - 2*EPS,
                              tw/2,
                              skin_t + gap/2,
                              td/2))

    return voids


def _slot_voids(tw: float, td: float, t_top: float, y_top: float) -> list:
    """Return a list of void boxes to subtract from the top panel for ventilation."""
    slot_w = 8.0
    slot_h = t_top + 2.0          # slightly taller to ensure clean boolean cut
    slot_z_start = td * 0.15
    slot_z_end   = td * 0.85
    slot_d = slot_z_end - slot_z_start

    n_slots = max(2, int(tw / 28))
    rib_w = (tw - n_slots * slot_w) / (n_slots + 1)
    while rib_w < 3.0 and n_slots > 1:
        n_slots -= 1
        rib_w = (tw - n_slots * slot_w) / (n_slots + 1)

    voids = []
    for i in range(n_slots):
        sx = (i + 1) * rib_w + i * slot_w + slot_w / 2
        voids.append(_box(slot_w, slot_h, slot_d,
                          sx, y_top, slot_z_start + slot_d / 2))
    return voids


def generate_enclosure(params: EnclosureParams) -> trimesh.Trimesh:
    """
    Build a watertight acoustic enclosure using boolean operations.

    Approach:
      1. Create the full outer solid box.
      2. Subtract the inner cavity (open front / open bottom as needed).
      3. Subtract ventilation slot voids from the top.

    Result is a single watertight manifold mesh ready to slice and print.
    """
    profile = NOISE_PROFILES[params.category]
    f = profile["wall_factor"]

    t_left   = round(params.base_wall_t * f["left"],   1) if params.has_left   else 0.0
    t_right  = round(params.base_wall_t * f["right"],  1) if params.has_right  else 0.0
    t_back   = round(params.base_wall_t * f["back"],   1)
    t_top    = round(params.base_wall_t * f["top"],    1) if params.has_top    else 0.0
    t_front  = round(params.base_wall_t * f["front"],  1) if params.has_front  else 0.0
    t_bottom = round(params.base_wall_t * f["bottom"], 1) if params.has_bottom else 0.0

    m = params.margin
    W, H, D = params.obj_w, params.obj_h, params.obj_d

    iw  = W + 2 * m
    ih  = H + m
    id_ = D + m

    tw = t_left + iw + t_right
    th = t_bottom + ih + t_top
    td = t_front + id_ + t_back

    EPS = 1.0

    # ── 1. Outer solid box ────────────────────────────────────────────────
    outer = _box(tw, th, td, tw / 2, th / 2, td / 2)

    subtractions = []

    # ── 2. Inner cavity (open sides extend EPS beyond the wall) ──────────
    # Cavity width: extend left/right if those walls are absent
    cav_w  = iw + (EPS if not params.has_left  else 0) + (EPS if not params.has_right  else 0)
    cav_h  = ih + (EPS if not params.has_bottom else 0) + (EPS if not params.has_top   else 0)
    cav_d  = id_ + (EPS if not params.has_front else 0)
    cav_cx = t_left + iw / 2 + (EPS / 2 if not params.has_left else 0) - (EPS / 2 if not params.has_right else 0)
    cav_cy = t_bottom + ih / 2 + (EPS / 2 if not params.has_bottom else 0) - (EPS / 2 if not params.has_top else 0)
    cav_cz = t_front + id_ / 2 - (EPS / 2 if not params.has_front else 0)

    subtractions.append(_box(cav_w, cav_h, cav_d, cav_cx, cav_cy, cav_cz))

    # ── 3. Ventilation slots in top (only if top wall exists) ────────────
    if profile.get("ventilation_top", True) and t_top > 0:
        top_cy = t_bottom + ih + t_top / 2
        subtractions.extend(_slot_voids(tw, td, t_top, top_cy))

    # ── 4. Double-wall air gaps ───────────────────────────────────────────
    if params.double_wall:
        subtractions.extend(_double_wall_voids(
            t_left, t_right, t_back, t_top, t_front, t_bottom,
            iw, ih, id_, tw, th, td,
            params.has_left, params.has_right, params.has_top,
            params.has_front, params.has_bottom,
            skin_t=params.skin_t,
        ))

    # ── 5. Boolean difference ─────────────────────────────────────────────
    mesh = difference([outer] + subtractions, engine="manifold")
    return mesh


def enclosure_stats(params: EnclosureParams) -> dict:
    """Return outer dimensions and filament estimate without generating the full mesh."""
    profile = NOISE_PROFILES[params.category]
    f = profile["wall_factor"]

    t_left   = round(params.base_wall_t * f["left"],   1)
    t_right  = round(params.base_wall_t * f["right"],  1)
    t_back   = round(params.base_wall_t * f["back"],   1)
    t_top    = round(params.base_wall_t * f["top"],    1)
    t_front  = round(params.base_wall_t * f["front"],  1) if params.has_front else 0.0
    t_bottom = round(params.base_wall_t * f["bottom"], 1) if params.has_bottom else 0.0

    m = params.margin
    W, H, D = params.obj_w, params.obj_h, params.obj_d

    iw  = W + 2 * m
    ih  = H + m
    id_ = D + m

    tw = t_left + iw + t_right
    th = t_bottom + ih + t_top
    td = t_front + id_ + t_back

    # Analytical volume: outer box minus inner cavity
    outer_vol = tw * th * td
    inner_vol = iw * ih * id_
    top_slots_vol = tw * t_top * td * 0.65   # ~65% of top removed by slots
    solid_vol = outer_vol - inner_vol - top_slots_vol

    if params.double_wall:
        solid_vol *= 0.68   # air gaps in walls remove ~32% of wall material

    pla_density  = 1.24e-3   # g/mm3
    infill_factor = 0.25     # realistic slicer setting (25% infill)
    filament_g = solid_vol * pla_density * infill_factor

    wall_thicknesses = {"left": t_left, "right": t_right, "back": t_back, "top": t_top}
    if params.has_front:
        wall_thicknesses["front"] = t_front
    if params.has_bottom:
        wall_thicknesses["bottom"] = t_bottom

    return {
        "outer_dimensions_mm": {"width": round(tw, 1), "height": round(th, 1), "depth": round(td, 1)},
        "inner_cavity_mm":     {"width": round(iw, 1), "height": round(ih, 1), "depth": round(id_, 1)},
        "wall_thicknesses_mm": wall_thicknesses,
        "volume_cm3":  round(solid_vol / 1000, 1),
        "filament_g":  round(filament_g, 0),
        "print_time_h": round(filament_g / 22, 1),
    }
