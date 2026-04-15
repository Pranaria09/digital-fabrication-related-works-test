import rhinoscriptsyntax as rs
import Rhino.Geometry as rg
import math

# =========================================================
# デフォルト値の設定
# =========================================================
if geometry_type is None:
    geometry_type = "hexagon"
if pixel_width is None:
    pixel_width = 1.0          # mm
if pixel_thickness is None:
    pixel_thickness = 1.0      # mm (3Dプリント用の厚さ)
if spacing is None:
    spacing = 1.0              # mm
if grid_cols is None:
    grid_cols = 3
if grid_rows is None:
    grid_rows = 3
if use_image_map is None:
    use_image_map = False
if brightness_values is None:
    brightness_values = []
if base_plane is None:
    base_plane = rg.Plane.WorldXY

geometry_type = geometry_type.lower().strip()

# =========================================================
# ヘルパー関数: ピクセル輪郭の生成
# =========================================================

def make_hexagon(cx, cy, r, plane):
    """
    正六角形をポリラインとして生成
    r : 外接円半径 (= pixel_width / 2)
    フラットトップ配置（辺が水平になる向き）
    """
    pts = []
    for i in range(6):
        angle = math.radians(30 + 60 * i)   # フラットトップ
        x = cx + r * math.cos(angle)
        y = cy + r * math.sin(angle)
        pts.append(rg.Point3d(x, y, 0))
    pts.append(pts[0])  # 閉じる
    poly = rg.Polyline(pts)
    crv = poly.ToNurbsCurve()
    xform = rg.Transform.PlaneToPlane(rg.Plane.WorldXY, plane)
    crv.Transform(xform)
    return crv


def make_rectangle(cx, cy, w, h, plane):
    """
    矩形を生成
    w : 幅, h : 高さ
    """
    corners = [
        rg.Point3d(cx - w/2, cy - h/2, 0),
        rg.Point3d(cx + w/2, cy - h/2, 0),
        rg.Point3d(cx + w/2, cy + h/2, 0),
        rg.Point3d(cx - w/2, cy + h/2, 0),
        rg.Point3d(cx - w/2, cy - h/2, 0),
    ]
    poly = rg.Polyline(corners)
    crv = poly.ToNurbsCurve()
    xform = rg.Transform.PlaneToPlane(rg.Plane.WorldXY, plane)
    crv.Transform(xform)
    return crv


def make_triangle(cx, cy, r, plane):
    """
    正三角形を生成（上向き）
    r : 外接円半径
    """
    pts = []
    for i in range(3):
        angle = math.radians(90 + 120 * i)
        x = cx + r * math.cos(angle)
        y = cy + r * math.sin(angle)
        pts.append(rg.Point3d(x, y, 0))
    pts.append(pts[0])
    poly = rg.Polyline(pts)
    crv = poly.ToNurbsCurve()
    xform = rg.Transform.PlaneToPlane(rg.Plane.WorldXY, plane)
    crv.Transform(xform)
    return crv


def make_circle(cx, cy, r, plane):
    """
    円を生成
    r : 半径
    """
    c = rg.Point3d(cx, cy, 0)
    crv = rg.Circle(rg.Plane(c, rg.Vector3d.ZAxis), r).ToNurbsCurve()
    xform = rg.Transform.PlaneToPlane(rg.Plane.WorldXY, plane)
    crv.Transform(xform)
    return crv


def curve_to_surface(crv):
    """
    閉じた平面曲線をサーフェスに変換
    """
    breps = rg.Brep.CreatePlanarBreps(crv, 0.001)
    if breps and len(breps) > 0:
        return breps[0]
    return None


# =========================================================
# グリッド間隔の計算（ジオメトリ種別ごとに最適ピッチを算出）
# =========================================================

def compute_pitch(geom_type, pw, sp):
    """
    各ジオメトリのグリッドピッチ（中心間距離）を返す
    Returns: (pitch_x, pitch_y, hex_offset)
      hex_offset: 六角形の場合、奇数行のX方向オフセット
    """
    r = pw / 2.0

    if geom_type == "hexagon":
        # フラットトップ六角形テッセレーション
        # X方向ピッチ: 六角形の幅 (= sqrt(3) * r) + spacing
        # Y方向ピッチ: 六角形の高さ * 3/4 + spacing相当
        hex_w = math.sqrt(3) * r          # 頂点間距離 (フラットトップ時の幅)
        hex_h = 2 * r                      # 高さ
        pitch_x = hex_w + sp
        pitch_y = hex_h * 0.75 + sp
        offset_x = hex_w / 2 + sp / 2     # 奇数行のX方向ずらし
        return pitch_x, pitch_y, offset_x

    elif geom_type == "rectangle":
        pitch_x = pw + sp
        pitch_y = pw + sp
        return pitch_x, pitch_y, 0.0

    elif geom_type == "triangle":
        # 三角形は行ごとに上向き・下向きを交互に並べる
        tri_h = math.sqrt(3) * r    # 重心から頂点 * sqrt(3)/2 * side
        pitch_x = pw + (sp/2)
        pitch_y = tri_h + (sp/2)
        return pitch_x, pitch_y, 0.0

    elif geom_type == "circle":
        pitch_x = pw + sp
        pitch_y = pw + sp
        return pitch_x, pitch_y, 0.0

    else:
        pitch_x = pw + sp
        pitch_y = pw + sp
        return pitch_x, pitch_y, 0.0


# =========================================================
# 輝度マップによるピクセル幅の変調
# =========================================================

def get_pixel_width_from_map(col, row, cols, rows, bv_list, base_pw):
    """
    brightness_values リストからピクセル幅を計算
    輝度0.0 → pixel_width * 0.3 (最小)
    輝度1.0 → pixel_width * 1.0 (最大)
    """
    if not use_image_map or not bv_list:
        return base_pw
    idx = row * cols + col
    if idx >= len(bv_list):
        return base_pw
    bv = max(0.0, min(1.0, float(bv_list[idx])))
    min_scale = 0.3
    scale = min_scale + (1.0 - min_scale) * bv
    return base_pw * scale


# =========================================================
# メイン: テッセレーション生成
# =========================================================

pixel_curves   = []
pixel_surfaces = []
pixel_centers  = []
pixel_widths_out = []

pitch_x, pitch_y, hex_offset = compute_pitch(geometry_type, pixel_width, spacing)

r = pixel_width / 2.0

for row in range(grid_rows):
    for col in range(grid_cols):

        # ---- ピクセル幅（輝度マップ適用） ----
        pw = get_pixel_width_from_map(col, row, grid_cols, grid_rows,
                                      brightness_values, pixel_width)
        ri = pw / 2.0

        # ---- 中心座標 ----
        cx = col * pitch_x
        cy = row * pitch_y

        # 六角形: 奇数行をX方向にオフセット
        if geometry_type == "hexagon" and (row % 2 == 1):
            cx += hex_offset

        # 三角形: 奇数列を反転（上向き/下向き交互）
        flip_triangle = (geometry_type == "triangle") and (row % 2 == 1)
        if geometry_type == "triangle" and (row % 2 == 1):
            cx += pw / 2.0

        # ---- 曲線生成 ----
        crv = None

        if geometry_type == "hexagon":
            crv = make_hexagon(cx, cy, ri, base_plane)

        elif geometry_type == "rectangle":
            crv = make_rectangle(cx, cy, pw, pw, base_plane)

        elif geometry_type == "triangle":
            if flip_triangle:
                # 下向き三角形（180度回転）
                pts = []
                for i in range(3):
                    angle = math.radians(270 + 120 * i)
                    x = cx + ri * math.cos(angle)
                    y = cy + ri * math.sin(angle)
                    pts.append(rg.Point3d(x, y, 0))
                pts.append(pts[0])
                poly = rg.Polyline(pts)
                crv_local = poly.ToNurbsCurve()
                xform = rg.Transform.PlaneToPlane(rg.Plane.WorldXY, base_plane)
                crv_local.Transform(xform)
                crv = crv_local
            else:
                crv = make_triangle(cx, cy, ri, base_plane)

        elif geometry_type == "circle":
            crv = make_circle(cx, cy, ri, base_plane)

        else:
            # フォールバック: 矩形
            crv = make_rectangle(cx, cy, pw, pw, base_plane)

        if crv is not None:
            pixel_curves.append(crv)
            surf = curve_to_surface(crv)
            pixel_surfaces.append(surf)

            # 中心点を base_plane 座標系に変換
            cp_local = rg.Point3d(cx, cy, 0)
            xf = rg.Transform.PlaneToPlane(rg.Plane.WorldXY, base_plane)
            cp_local.Transform(xf)
            pixel_centers.append(cp_local)
            pixel_widths_out.append(pw)

# =========================================================
# バウンディングボックスの計算
# =========================================================
all_pts = list(pixel_centers)
if all_pts:
    bbox = rg.BoundingBox(all_pts)
    min_pt = bbox.Min
    max_pt = bbox.Max
    margin = pixel_width
    bbox_crv = make_rectangle(
        (min_pt.X + max_pt.X) / 2,
        (min_pt.Y + max_pt.Y) / 2,
        (max_pt.X - min_pt.X) + pixel_width + margin,
        (max_pt.Y - min_pt.Y) + pixel_width + margin,
        base_plane
    )
    bounding_box = bbox_crv
else:
    bounding_box = None

# =========================================================
# デバッグ情報 (Grasshopper の Print パネルに表示)
# =========================================================
print("=== PixBric Tessellation ===")
print("  Type      : {}".format(geometry_type))
print("  Pixel W   : {:.2f} mm".format(pixel_width))
print("  Thickness : {:.2f} mm  (for FDM slicing)".format(pixel_thickness))
print("  Spacing   : {:.2f} mm".format(spacing))
print("  Grid      : {} cols x {} rows = {} pixels".format(
      grid_cols, grid_rows, len(pixel_curves)))
print("  Pitch X   : {:.3f} mm".format(pitch_x))
print("  Pitch Y   : {:.3f} mm".format(pitch_y))
if use_image_map and brightness_values:
    print("  Image map : ON ({} values)".format(len(brightness_values)))
else:
    print("  Image map : OFF")