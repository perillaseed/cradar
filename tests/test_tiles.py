# -*- coding: utf-8 -*-
"""TASK-A04 离线瓦片：坐标换算 / 清单生成 / 预算裁剪 / 降级决策"""
import sys
sys.path.insert(0, ".")
from src.core.cradar_tiles import (
    lng_to_tile_x, lat_to_tile_y, tile_x_to_lng, tile_y_to_lat,
    bbox_from_radius, tile_range, build_manifest, classify_tile_availability,
    tile_url, count_tiles,
)
from src.data.stations import ORIGIN


def test_tile_coord_roundtrip():
    # float 往返（不取整）误差应极小，验证公式正确
    xf = lng_to_tile_x(116.385126, 10)
    assert abs(tile_x_to_lng(xf, 10) - 116.385126) < 1e-6
    yf = lat_to_tile_y(39.871153, 10)
    assert abs(tile_y_to_lat(yf, 10) - 39.871153) < 1e-6
    # int 截断往返误差不超过半个瓦片格（z10 约 0.35°）
    lng = tile_x_to_lng(int(xf), 10)
    assert abs(lng - 116.385126) < 0.4
    lat = tile_y_to_lat(int(yf), 10)
    assert abs(lat - 39.871153) < 0.4
    assert lng_to_tile_x(0, 0) == 0.5 and 0 <= lat_to_tile_y(0, 0) <= 1


def test_bbox_grows_with_radius():
    b1 = bbox_from_radius(ORIGIN, 100); b2 = bbox_from_radius(ORIGIN, 960)
    assert (b2[2] - b2[0]) > (b1[2] - b1[0])
    assert (b2[3] - b2[1]) > (b1[3] - b1[1])
    assert b1[0] < ORIGIN["lng"] < b1[2] and b1[1] < ORIGIN["lat"] < b1[3]


def test_tile_range_clamped():
    xz = tile_range(bbox_from_radius(ORIGIN, 960), 5)
    n = 2 ** 5
    assert all(0 <= v <= n - 1 for v in xz) and xz[0] <= xz[1] and xz[2] <= xz[3]


def test_tile_count_increases_with_zoom():
    pc = count_tiles(bbox_from_radius(ORIGIN, 960), 5, 8)
    assert pc[5] < pc[6] < pc[7] < pc[8]


def test_manifest_budget_and_shape():
    m = build_manifest(ORIGIN)
    assert m["zMin"] == 5
    assert m["tileCount"] == sum(m["perZoom"].values())
    assert all(k in m["urlTemplate"] for k in ("{z}", "{x}", "{y}"))
    # 体积应在预算内（允许单个最高级别超出，因为按整级裁剪）
    assert m["estBytes"] <= m["budgetBytes"] + max(m["perZoom"].values()) * m["avgTileBytes"]


def test_tiny_budget_trims_zoom():
    m = build_manifest(ORIGIN, budget_bytes=200 * 1024)
    m_full = build_manifest(ORIGIN)
    assert m["zMax"] <= 6 and m["tileCount"] < m_full["tileCount"]


def test_tile_url_template():
    assert tile_url({"urlTemplate": "t/{z}/{x}/{y}.png"}, 3, 4, 5) == "t/3/4/5.png"


def test_classify_availability():
    m = build_manifest(ORIGIN)
    assert classify_tile_availability(m, True, True, False) == "OFFLINE_LOCAL"
    assert classify_tile_availability(m, True, False, False) == "DEGRADED_FLAT"
    assert classify_tile_availability(m, False, True, True) == "ONLINE"
    assert classify_tile_availability(m, False, False, False) == "DEGRADED_FLAT"


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-v"]))
