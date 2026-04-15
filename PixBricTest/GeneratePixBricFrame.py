import Rhino.Geometry as rg

# 出力用の磁石（Box）リスト
magnet_boxes = []

# 1. Curveをセグメントに分解
# Type HintがCurveに設定されていることを確認してください
segments = crv.DuplicateSegments()

space = t / 2.0

for line in segments:
    length = line.GetLength()
    
    # 2. 個数を計算: int(辺の長さ / 磁石の幅)
    count = 3 #int(length / mag_w)

    if count > 0:
        start_pt = line.PointAtStart
        end_pt = line.PointAtEnd
        
        # 方向ベクトルを取得
        direction = end_pt - start_pt
        direction.Unitize()
        
        # 4. 辺の長さに対して磁石を等間隔に配置する間隔を計算
        total_mag_length = count * mag_w
        # 余白を均等に割り振る計算
        spacing = (length - total_mag_length) / (count + 1)
        
        for i in range(count):
            # 配置位置の距離（始点からの長さ）
            dist = spacing + (mag_w / 2.0) + i * (mag_w + spacing)
            pos = line.PointAtLength(dist)
            
            # 5. 磁石の向き（平面）を作成
            # フレームの厚み(f_h)の中央に磁石が来るように高さを調整
            base_plane = rg.Plane(pos, direction, rg.Vector3d.ZAxis)
            
            # 平面の原点を中心に移動（Z方向をフレーム厚の半分にする）
            origin = base_plane.Origin
            origin.Z = f_h - (mag_d / 2.0)
            base_plane.Origin = origin

            
            # 6. Boxの作成（中心点から左右上下に割り振る）
            # 0.2mm(片側0.1mm)の遊びを作ることで、プリント後の磁石挿入がスムーズになります
            interval_w = rg.Interval(-mag_w/2.0 - space, mag_w/2.0 + space)
            interval_d = rg.Interval(-mag_d/2.0, mag_d/2.0)
            interval_h = rg.Interval(-mag_h/2.0 - space, mag_h/2.0 + space)

            box = rg.Box(base_plane, interval_w, interval_d, interval_h)
            magnet_boxes.append(box)

# a出力
a = magnet_boxes