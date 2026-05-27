"""
X-Hair Generator for Grasshopper (Rhino/GH Python component)
Based on: "X-Hair: Structurally Enhanced Hair-like Structures via 3D Printing"
          Wang et al., ACM UIST 2024

===================================================================
Grasshopper コンポーネント設定
===================================================================

【Input端子】 (GH_Component Inputとして設定)
  mesh           : Mesh   - 対象メッシュ (Mesh入力)
  region_brep    : Brep   - 毛を生やす範囲 (任意。接続しない場合は全面)
  interval       : float  - 毛の間隔 mm (デフォルト 0.6)
  L_total        : float  - 毛の全長 mm (デフォルト 15.0)
  alpha          : float  - 押出し比率 0~1 (デフォルト 0.15)
  print_angle    : float  - 印刷傾斜角 deg (デフォルト 3.0)
  wall_offset    : float  - hairの根元をSTL表面から法線方向に外側へオフセット
                            する距離 mm (デフォルト 0.2)
  angle_min      : float  - 【追加】毛を生成する最小角度 deg
                            毛の向きと水平面(XY平面)のなす角度がこれ未満の毛は除外
                            (デフォルト -15.0 / 論文の Non-planar 下限に対応)
  angle_max      : float  - 【追加】毛を生成する最大角度 deg
                            毛の向きと水平面(XY平面)のなす角度がこれを超える毛は除外
                            (デフォルト 90.0)
  show_base      : bool   - ベース形状を表示するか (デフォルト True)
  export_gcode   : bool   - Gコード出力 (デフォルト False)
  gcode_path     : str    - Gコード出力パス
  start_gcode    : str    - カスタムスタートGコード (任意)
  end_gcode      : str    - カスタムエンドGコード (任意)
  import_gcode   : bool   - スライサーGコードをインポートして統合するか (デフォルト False)
  import_path    : str    - スライサーGコードのインポートパス
  z_tolerance    : float  - Z座標マッチング許容誤差 mm (デフォルト 0.01)

【Output端子】
  hair_lines    : Line list  - 各毛のラインジオメトリ
  hair_pts_base : Point list - 毛の根元点 (wall_offset適用済み)
  hair_pts_tip  : Point list - 毛の先端点
  info          : str        - 統計情報
"""

import rhinoscriptsyntax as rs
import Rhino.Geometry as rg
import math
import re

# ============================================================
# --- デフォルト値の処理 ---
# ============================================================
def _default(val, default):
    if val is None:
        return default
    return val

interval     = _default(interval,     0.6)
L_total      = _default(L_total,      15.0)
alpha        = _default(alpha,        0.15)
print_angle  = _default(print_angle,  3.0)
wall_offset  = _default(wall_offset,  0.2)
# ★ 追加: 毛の角度フィルタ（水平面=XY平面との仰角、単位=deg）
#   angle_min: これ未満の仰角を持つ毛は生成しない
#   angle_max: これを超える仰角を持つ毛は生成しない
#   デフォルト値は論文 Section 4.3 の Non-planar Suspend Printing 実験結果に準拠
#     同一点から出発する場合: -15° ～ 45°
#     異なる点から出発する場合: -15° ～ 90°
angle_min    = _default(angle_min,    -15.0)
angle_max    = _default(angle_max,     90.0)
show_base    = _default(show_base,    True)
export_gcode = _default(export_gcode, False)
gcode_path   = _default(gcode_path,   "C:/xhair_output.gcode")
import_gcode = _default(import_gcode, False)
import_path  = _default(import_path,  "")
z_tolerance  = _default(z_tolerance,  0.01)

# ============================================================
# --- 定数 (G-codeパラメータ) ---
# ============================================================
BED_SIZE_X = 180
BED_SIZE_Y = 180
OFFSET_X = BED_SIZE_X / 2.0
OFFSET_Y = BED_SIZE_Y / 2.0

NOZZLE_TEMP   = 200
BED_TEMP      = 60
LAYER_HEIGHT  = 0.2
LINE_WIDTH    = 0.4
EXTRUDE_SPEED = 1000
STRING_SPEED  = 8000
TRAVEL_SPEED  = 3000
RETRACT_LEN   = 1.0 #default 1.0 
RETRACT_SPEED = 20000 #default 2400
ZHOP_HEIGHT   = 1.5 #default 1.0
RELOAD_EXTRUDE= 1.0 #default 1.0 
RELOAD_SPEED  = 500
FILAMENT_DIA  = 1.75
FILAMENT_AREA = math.pi * (FILAMENT_DIA / 2.0) ** 2
E_PER_MM      = (LINE_WIDTH * LAYER_HEIGHT) / FILAMENT_AREA

# ============================================================
# --- 入力バリデーション ---
# ============================================================
hair_lines    = []
hair_pts_base = []
hair_pts_tip  = []
info          = ""

if mesh is None:
    info = "ERROR: Mesh input is required. Please connect a mesh."
    _valid = False
else:
    _valid = True

# ============================================================
# --- ユーティリティ関数 ---
# ============================================================

def sample_mesh_surface(mesh, interval):
    """メッシュ表面上に等間隔グリッドでサンプル点と法線を生成する"""
    bbox = mesh.GetBoundingBox(True)
    min_pt = bbox.Min
    max_pt = bbox.Max

    dx = max_pt.X - min_pt.X
    dy = max_pt.Y - min_pt.Y
    dz = max_pt.Z - min_pt.Z

    areas = [(dy*dz, 'X'), (dx*dz, 'Y'), (dx*dy, 'Z')]
    areas.sort(key=lambda x: x[0])
    thin_axis = areas[0][1]

    samples = []

    if thin_axis == 'X':
        u_range = (min_pt.Y, max_pt.Y)
        v_range = (min_pt.Z, max_pt.Z)
        u_steps = int(math.floor((u_range[1] - u_range[0]) / interval))
        v_steps = int(math.floor((v_range[1] - v_range[0]) / interval))
        for i in range(u_steps + 1):
            for j in range(v_steps + 1):
                u = u_range[0] + i * interval
                v = v_range[0] + j * interval
                _try_project(mesh, rg.Point3d(min_pt.X - 1, u, v), rg.Vector3d(1,0,0), samples)
                _try_project(mesh, rg.Point3d(max_pt.X + 1, u, v), rg.Vector3d(-1,0,0), samples)
    elif thin_axis == 'Y':
        u_range = (min_pt.X, max_pt.X)
        v_range = (min_pt.Z, max_pt.Z)
        u_steps = int(math.floor((u_range[1] - u_range[0]) / interval))
        v_steps = int(math.floor((v_range[1] - v_range[0]) / interval))
        for i in range(u_steps + 1):
            for j in range(v_steps + 1):
                u = u_range[0] + i * interval
                v = v_range[0] + j * interval
                _try_project(mesh, rg.Point3d(u, min_pt.Y - 1, v), rg.Vector3d(0,1,0), samples)
                _try_project(mesh, rg.Point3d(u, max_pt.Y + 1, v), rg.Vector3d(0,-1,0), samples)
    else:
        u_range = (min_pt.X, max_pt.X)
        v_range = (min_pt.Y, max_pt.Y)
        u_steps = int(math.floor((u_range[1] - u_range[0]) / interval))
        v_steps = int(math.floor((v_range[1] - v_range[0]) / interval))
        for i in range(u_steps + 1):
            for j in range(v_steps + 1):
                u = u_range[0] + i * interval
                v = v_range[0] + j * interval
                _try_project(mesh, rg.Point3d(u, v, min_pt.Z - 1), rg.Vector3d(0,0,1), samples)
                _try_project(mesh, rg.Point3d(u, v, max_pt.Z + 1), rg.Vector3d(0,0,-1), samples)
    return samples

def _try_project(mesh, ray_origin, ray_dir, out_list):
    ray = rg.Ray3d(ray_origin, ray_dir)
    t = rg.Intersect.Intersection.MeshRay(mesh, ray)
    if t >= 0:
        hit_pt = ray_origin + ray_dir * t
        mcp = mesh.ClosestMeshPoint(hit_pt, 1e-3)
        if mcp is not None:
            normal = mesh.NormalAt(mcp)
            if normal * ray_dir < 0:
                out_list.append((hit_pt, rg.Vector3d(normal)))

def point_in_brep(pt, brep, tolerance=0.01):
    if brep is None: return True
    return brep.IsPointInside(pt, tolerance, False)

# ============================================================
# ★ 追加: 毛の実仰角を計算するユーティリティ
# ============================================================
def compute_hair_elevation_deg(hair_dir):
    """
    hair_dir (Vector3d, 正規化済み) と水平面 (XY平面) のなす仰角を返す。
    戻り値: -90.0 ～ +90.0 [deg]
      正値 → 上向き成分あり
      負値 → 下向き成分あり (下方向の毛)
    """
    # XY平面への射影の長さ
    xy_len = math.sqrt(hair_dir.X ** 2 + hair_dir.Y ** 2)
    # atan2(Z成分, XY成分) で仰角を計算
    elevation_rad = math.atan2(hair_dir.Z, xy_len)
    return math.degrees(elevation_rad)

def make_hair_geometry(base_pt, surface_normal, L_total, alpha, print_angle_deg, wall_offset_dist):
    n = rg.Vector3d(surface_normal)
    n.Unitize()

    # --- wall_offset: base_ptを法線方向（外側）にオフセット ---
    offset_base = rg.Point3d(base_pt) + n * wall_offset_dist

    world_z = rg.Vector3d(0, 0, 1)
    tangent = rg.Vector3d.CrossProduct(n, world_z)
    if tangent.Length < 1e-6:
        tangent = rg.Vector3d.CrossProduct(n, rg.Vector3d(1, 0, 0))
    tangent.Unitize()

    angle_rad = math.radians(print_angle_deg)
    xform = rg.Transform.Rotation(angle_rad, tangent, rg.Point3d(0,0,0))
    hair_dir = rg.Vector3d(n)
    hair_dir.Transform(xform)
    hair_dir.Unitize()

    # ★ 毛の実仰角を計算（フィルタリング用）
    elevation_deg = compute_hair_elevation_deg(hair_dir)

    # offset_base を起点にhairを伸ばす
    switch_pt = offset_base + hair_dir * (alpha * L_total)
    tip_pt    = offset_base + hair_dir * L_total

    line_full = rg.Line(offset_base, tip_pt)
    return rg.Point3d(offset_base), tip_pt, switch_pt, line_full, elevation_deg

# ============================================================
# --- G-codeジェネレーター: Hair用Gコードブロックを生成 ---
# ============================================================

def build_hair_gcode_block(hair_lines_list, hair_pts_base_list, hair_pts_tip_list,
                            alpha_val, e_state, use_offset=True, relative_e=False):
    gc = []

    def _cx(x):
        return x + OFFSET_X if use_offset else x

    def _cy(y):
        return y + OFFSET_Y if use_offset else y

    def emit_e_local(x, y, z, dist, spd, cmt=""):
        c = " ; {}".format(cmt) if cmt else ""
        if relative_e:
            rel_e = dist * E_PER_MM
            gc.append("G1 X{:.3f} Y{:.3f} Z{:.3f} E{:.5f} F{}{}".format(_cx(x), _cy(y), z, rel_e, spd, c))
        else:
            e_state['e'] += dist * E_PER_MM
            gc.append("G1 X{:.3f} Y{:.3f} Z{:.3f} E{:.5f} F{}{}".format(_cx(x), _cy(y), z, e_state['e'], spd, c))

    def emit_t_local(x, y, z, spd=TRAVEL_SPEED, cmt=""):
        c = " ; {}".format(cmt) if cmt else ""
        gc.append("G1 X{:.3f} Y{:.3f} Z{:.3f} F{}{}".format(_cx(x), _cy(y), z, spd, c))

    def retract_local(cmt="retract"):
        c = " ; {}".format(cmt)
        if relative_e:
            gc.append("G1 E-{:.5f} F{}{}".format(RETRACT_LEN, RETRACT_SPEED, c))
        else:
            e_state['e'] -= RETRACT_LEN
            gc.append("G1 E{:.5f} F{}{}".format(e_state['e'], RETRACT_SPEED, c))

    def reload_local(cmt="reload"):
        c = " ; {}".format(cmt)
        if relative_e:
            gc.append("G1 E{:.5f} F{}{}".format(RELOAD_EXTRUDE, RELOAD_SPEED, c))
        else:
            e_state['e'] += RELOAD_EXTRUDE
            gc.append("G1 E{:.5f} F{}{}".format(e_state['e'], RELOAD_SPEED, c))

    for idx, (l_line, base_pt_gh, tip_pt_gh) in enumerate(
            zip(hair_lines_list, hair_pts_base_list, hair_pts_tip_list)):
        sx, sy, sz = base_pt_gh.X, base_pt_gh.Y, base_pt_gh.Z
        ex, ey, ez = tip_pt_gh.X, tip_pt_gh.Y, tip_pt_gh.Z

        sw_x = sx + (ex - sx) * alpha_val
        sw_y = sy + (ey - sy) * alpha_val
        sw_z = sz + (ez - sz) * alpha_val
        d_e = math.sqrt((sw_x-sx)**2 + (sw_y-sy)**2 + (sw_z-sz)**2)

        gc.append("; Hair #{}".format(idx+1))

        gc.append("G1 X{:.3f} Y{:.3f} F{} ; travel to above hair base (keep Z-hop)".format(
            _cx(sx), _cy(sy), TRAVEL_SPEED))
        gc.append("G1 Z{:.3f} F{} ; descend to hair base Z".format(sz, TRAVEL_SPEED))
        reload_local("reload: refill nozzle (= retract amount)")
        emit_e_local(sw_x, sw_y, sw_z, d_e, EXTRUDE_SPEED, "Step1: Extrude")
        gc.append("G1 X{:.3f} Y{:.3f} Z{:.3f} F{} ; Step2: String (cut by speed)".format(
            _cx(ex), _cy(ey), ez, TRAVEL_SPEED))
        retract_local("retract immediately after string cut")
        gc.append("G1 Z{:.3f} F{} ; Z-hop after retract".format(
            ez + ZHOP_HEIGHT, TRAVEL_SPEED))

    return gc

# ============================================================
# --- スライサーGコード インポート＆統合処理 ---
# ============================================================

def parse_z_from_gcode_line(line):
    m = re.search(r'Z([-+]?[0-9]*\.?[0-9]+)', line, re.IGNORECASE)
    if m:
        return float(m.group(1))
    return None

def parse_e_from_gcode_line(line):
    m = re.search(r'E([-+]?[0-9]*\.?[0-9]+)', line, re.IGNORECASE)
    if m:
        return float(m.group(1))
    return None

def extract_layer_z_values(gcode_lines):
    layer_last_index = {}
    current_z = None
    for i, line in enumerate(gcode_lines):
        if not isinstance(line, str):
            continue
        stripped = line.strip()
        if not stripped or stripped.startswith(';'):
            continue
        z_val = parse_z_from_gcode_line(stripped)
        if z_val is not None and isinstance(z_val, float) and z_val != current_z:
            current_z = z_val
        if current_z is not None:
            z_key = round(float(current_z), 4)
            layer_last_index[z_key] = i
    return layer_last_index

def build_hair_map_by_z(hair_pts_base_list, hair_pts_tip_list, hair_lines_list):
    hair_map = {}
    for l_line, base_pt, tip_pt in zip(hair_lines_list, hair_pts_base_list, hair_pts_tip_list):
        z_key = round(base_pt.Z, 4)
        if z_key not in hair_map:
            hair_map[z_key] = []
        hair_map[z_key].append((l_line, base_pt, tip_pt))
    return hair_map

def find_closest_layer_z(hair_z, layer_z_set, tolerance):
    hair_z_f = float(hair_z)
    best = None
    best_dist = float('inf')
    for lz in layer_z_set:
        try:
            lz_f = float(lz)
        except (TypeError, ValueError):
            continue
        dist = abs(lz_f - hair_z_f)
        if dist < best_dist:
            best_dist = dist
            best = lz_f
    if best is not None and best_dist <= float(tolerance):
        return best
    return None

def integrate_hair_into_slicer_gcode(slicer_lines, hair_map, z_tolerance_val):
    layer_last_idx = extract_layer_z_values(slicer_lines)
    layer_z_set = [float(k) for k in layer_last_idx.keys()]

    injection_map = {}
    unmatched_zs  = []

    for hair_z, hairs in hair_map.items():
        matched_lz = find_closest_layer_z(hair_z, layer_z_set, z_tolerance_val)
        if matched_lz is not None:
            matched_key = round(float(matched_lz), 4)
            if matched_key not in injection_map:
                injection_map[matched_key] = []
            injection_map[matched_key].extend(hairs)
        else:
            unmatched_zs.append(hair_z)

    slicer_uses_relative_e = False
    for line in slicer_lines:
        s = line.strip().upper()
        if s.startswith('M83'):
            slicer_uses_relative_e = True
            break
        if s.startswith('M82'):
            slicer_uses_relative_e = False
            break

    e_state = {'e': 0.0}
    if not slicer_uses_relative_e:
        for line in reversed(slicer_lines):
            e_val = parse_e_from_gcode_line(line.strip())
            if e_val is not None:
                e_state['e'] = e_val
                break

    result_lines = list(slicer_lines)
    injection_log = []
    injection_log.append(
        "  Slicer E-mode: {}".format('relative (M83)' if slicer_uses_relative_e else 'absolute (M82)')
    )

    for layer_z in sorted(injection_map.keys(), reverse=True):
        insert_after_idx = layer_last_idx[layer_z]
        hairs_for_layer  = injection_map[layer_z]

        lines_only = [h[0] for h in hairs_for_layer]
        bases_only = [h[1] for h in hairs_for_layer]
        tips_only  = [h[2] for h in hairs_for_layer]

        hair_gc = build_hair_gcode_block(
            lines_only, bases_only, tips_only, alpha, e_state,
            use_offset=True,
            relative_e=slicer_uses_relative_e
        )

        if slicer_uses_relative_e:
            wrap_pre  = [
                "; === X-HAIR INJECTION @ Z={:.4f} ({} hairs) ===".format(layer_z, len(hairs_for_layer)),
                "G92 E0 ; reset E before hair (relative mode)",
            ]
            wrap_post = [
                "G92 E0 ; reset E after hair (relative mode)",
                "; === END X-HAIR @ Z={:.4f} ===".format(layer_z),
            ]
        else:
            wrap_pre  = [
                "; === X-HAIR INJECTION @ Z={:.4f} ({} hairs) ===".format(layer_z, len(hairs_for_layer)),
            ]
            wrap_post = [
                "G92 E0 ; restore absolute E continuity for slicer",
                "; === END X-HAIR @ Z={:.4f} ===".format(layer_z),
            ]

        hair_block = wrap_pre + hair_gc + wrap_post

        result_lines = (
            result_lines[:insert_after_idx + 1]
            + hair_block
            + result_lines[insert_after_idx + 1:]
        )

        injection_log.append(
            "  Z={:.4f}mm -> inserted {} hairs after line {} ({} lines injected)".format(
                layer_z, len(hairs_for_layer), insert_after_idx, len(hair_block))
        )

    if unmatched_zs:
        injection_log.append(
            "  WARNING: {} hair Z-value(s) had no matching layer within tolerance {}mm: {}".format(
                len(unmatched_zs), z_tolerance_val,
                ", ".join("{:.4f}".format(z) for z in sorted(unmatched_zs)))
        )

    return result_lines, injection_log


# ============================================================
# --- メインロジック ---
# ============================================================
if _valid:
    mesh.FaceNormals.ComputeFaceNormals()
    mesh.Normals.ComputeNormals()

    surface_samples = sample_mesh_surface(mesh, interval)

    # ★ フィルタリング統計用カウンタ
    count_skipped_angle = 0

    for (pt, normal) in surface_samples:
        if region_brep is not None:
            if not point_in_brep(pt, region_brep):
                continue

        # make_hair_geometry が elevation_deg も返すようになった
        base, tip, switch, l_full, elevation_deg = make_hair_geometry(
            pt, normal, L_total, alpha, print_angle, wall_offset
        )

        # ★ 角度フィルタ: elevation_deg が [angle_min, angle_max] の範囲外なら除外
        if elevation_deg < angle_min or elevation_deg > angle_max:
            count_skipped_angle += 1
            continue

        hair_lines.append(l_full)
        hair_pts_base.append(base)
        hair_pts_tip.append(tip)

    hair_count = len(hair_lines)

    info = (
        "X-Hair Generator (v5 - angle_filter)\n"
        "  Total hairs    : {}\n"
        "  Skipped(angle) : {} (elevation < {:.1f}° or > {:.1f}°)\n"
        "  Wall offset    : {:.3f}mm (surface normal direction)\n"
        "  Bed Offset XY  : +{}mm, +{}mm\n"
        "  Tip: wall_offset = LINE_WIDTH/2 ({:.2f}mm) per wall layer\n"
        "       1 wall -> {:.2f}mm / 2 walls -> {:.2f}mm / 3 walls -> {:.2f}mm\n"
    ).format(
        hair_count,
        count_skipped_angle, angle_min, angle_max,
        wall_offset,
        OFFSET_X, OFFSET_Y,
        LINE_WIDTH / 2,
        LINE_WIDTH * 0.5,
        LINE_WIDTH * 1.5,
        LINE_WIDTH * 2.5,
    )

    # ============================================================
    # --- モード分岐: スライサーGコード統合 OR 独立生成 ---
    # ============================================================

    if import_gcode and import_path and import_path.strip():
        info += "  Mode: SLICER IMPORT + INJECT\n"
        info += "  Import: {}\n".format(import_path)

        slicer_lines = []
        load_error   = None

        try:
            with open(import_path, 'r') as f:
                slicer_lines = f.read().splitlines()
            info += "  Loaded {} lines from slicer G-code.\n".format(len(slicer_lines))
        except Exception as e:
            load_error = str(e)
            info += "  ERROR loading slicer G-code: {}\n".format(load_error)

        if not load_error and slicer_lines and hair_count > 0:
            hair_map = build_hair_map_by_z(hair_pts_base, hair_pts_tip, hair_lines)

            info += "  Unique hair Z-levels: {}\n".format(len(hair_map))
            info += "  Z-match tolerance: {}mm\n".format(z_tolerance)

            integrated_lines, injection_log = integrate_hair_into_slicer_gcode(
                slicer_lines, hair_map, z_tolerance
            )

            info += "  Injection log:\n"
            for log_line in injection_log:
                info += log_line + "\n"

            if export_gcode:
                try:
                    with open(gcode_path, 'w') as f:
                        f.write("\n".join(integrated_lines))
                    info += "\n  Integrated G-code exported:\n    {}\n    ({} lines total)".format(
                        gcode_path, len(integrated_lines))
                except Exception as e:
                    info += "\n  G-code export FAILED: {}".format(str(e))
            else:
                info += "\n  (export_gcode=False: set True to write output)"

        elif not slicer_lines:
            info += "  WARNING: Slicer G-code file is empty.\n"
        elif hair_count == 0:
            info += "  WARNING: No hairs generated; nothing to inject.\n"

    elif export_gcode:
        info += "  Mode: STANDALONE GENERATION\n"
        gc = []
        e_val = [0.0]

        def emit_e(x, y, z, dist, spd, cmt=""):
            cx = x + OFFSET_X
            cy = y + OFFSET_Y
            e_val[0] += dist * E_PER_MM
            c = " ; {}".format(cmt) if cmt else ""
            gc.append("G1 X{:.3f} Y{:.3f} Z{:.3f} E{:.5f} F{}{}".format(cx, cy, z, e_val[0], spd, c))

        def emit_t(x, y, z, spd=TRAVEL_SPEED, cmt=""):
            cx = x + OFFSET_X
            cy = y + OFFSET_Y
            c = " ; {}".format(cmt) if cmt else ""
            gc.append("G1 X{:.3f} Y{:.3f} Z{:.3f} F{}{}".format(cx, cy, z, spd, c))

        def retract(cmt="retract"):
            e_val[0] -= RETRACT_LEN
            gc.append("G1 E{:.5f} F{} ; {}".format(e_val[0], RETRACT_SPEED, cmt))

        def deretract(cmt="de-retract"):
            e_val[0] += RETRACT_LEN
            gc.append("G1 E{:.5f} F{} ; {}".format(e_val[0], RETRACT_SPEED, cmt))

        def reload(cmt="reload"):
            e_val[0] += RELOAD_EXTRUDE
            gc.append("G1 E{:.5f} F{} ; {}".format(e_val[0], RELOAD_SPEED, cmt))

        if start_gcode and start_gcode.strip():
            gc.append("; === CUSTOM START G-CODE ===")
            gc.append(start_gcode.strip())
            gc.append("; ===========================")
        else:
            gc.append("; === DEFAULT START G-CODE ===")
            gc.append("G21 ; mm units")
            gc.append("G90 ; absolute positioning")
            gc.append("M82 ; absolute extrusion")
            gc.append("G28 ; Home all axes")
            gc.append("M104 S{} ; heat nozzle".format(NOZZLE_TEMP))
            gc.append("M140 S{} ; heat bed".format(BED_TEMP))
            gc.append("M190 S{} ; wait bed".format(BED_TEMP))
            gc.append("M109 S{} ; wait nozzle".format(NOZZLE_TEMP))
            gc.append("G92 E0")
            gc.append("; --- purge line ---")
            gc.append("G1 X{:.3f} Y{:.3f} Z0.3 F{}".format(OFFSET_X, OFFSET_Y, TRAVEL_SPEED))
            e_val[0] += 20.0 * E_PER_MM
            gc.append("G1 X{:.3f} Y{:.3f} Z0.3 E{:.5f} F1000".format(OFFSET_X+30.0, OFFSET_Y, e_val[0]))
            gc.append("G92 E0")
            e_val[0] = 0.0

        if show_base and mesh.Faces.Count > 0:
            gc.append("\n; --- BASE MESH SECTION ---")
            for f_idx in range(mesh.Faces.Count):
                face = mesh.Faces[f_idx]
                p_idx = [face.A, face.B, face.C]
                if face.IsQuad:
                    p_idx.append(face.D)
                p_idx.append(face.A)
                pt_start = mesh.Vertices[p_idx[0]]
                retract("mesh face transition")
                emit_t(pt_start.X, pt_start.Y, pt_start.Z, TRAVEL_SPEED, "move to face start")
                deretract()
                for k in range(1, len(p_idx)):
                    pt_prev = mesh.Vertices[p_idx[k-1]]
                    pt_curr = mesh.Vertices[p_idx[k]]
                    seg_dist = pt_prev.DistanceTo(pt_curr)
                    emit_e(pt_curr.X, pt_curr.Y, pt_curr.Z, seg_dist, EXTRUDE_SPEED,
                           "Face_{} Line_{}".format(f_idx, k))
            gc.append("; -------------------------\n")

        if hair_count > 0:
            e_state_sa = {'e': e_val[0]}
            hair_block = build_hair_gcode_block(
                hair_lines, hair_pts_base, hair_pts_tip, alpha, e_state_sa,
                use_offset=True, relative_e=False
            )
            gc.append("; --- X-HAIR BARB SECTION ---")
            gc.extend(hair_block)
            e_val[0] = e_state_sa['e']

        if end_gcode and end_gcode.strip():
            gc.append("\n; === CUSTOM END G-CODE ===")
            gc.append(end_gcode.strip())
            gc.append("; ==========================")
        else:
            gc.append("\n; === DEFAULT END G-CODE ===")
            gc.append("G1 Z30 F3000 ; Move Z axis away")
            gc.append("M104 S0 ; turn off nozzle")
            gc.append("M140 S0 ; turn off bed")
            gc.append("M84 ; disable motors")
            gc.append("; ==========================")

        try:
            with open(gcode_path, "w") as f:
                f.write("\n".join(gc))
            info += "\nG-code exported: {} ({} lines)".format(gcode_path, len(gc))
        except Exception as e:
            info += "\nG-code export FAILED: {}".format(str(e))

    else:
        info += "  Mode: PREVIEW ONLY (export_gcode=False)\n"

else:
    pass