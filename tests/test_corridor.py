# -*- coding: utf-8 -*-
"""走廊等时面测试 (TASK-C02)：退化防御、方位聚类、GeoJSON 合法性、FeatureCollection。"""
import math
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from src.core.cradar_corridor import (
    cradar_build_corridors, cradar_build_corridor_feature_collection,
    cradar_corridor_buckets, _azimuth, CORRIDOR_ANGLE_DEG,
)
from src.core.cradar_geo import BUCKET_LABEL

ORIGIN = (116.385126, 39.871153)


def _pt(az_deg, km):
    """从源站沿方位角 km 处造一个点（测试辅助）。"""
    lat1 = math.radians(ORIGIN[1]); lon1 = math.radians(ORIGIN[0])
    br = math.radians(az_deg); dr = km / 6371.0
    lat2 = math.asin(math.sin(lat1) * math.cos(dr) + math.cos(lat1) * math.sin(dr) * math.cos(br))
    lon2 = lon1 + math.atan2(math.sin(br) * math.sin(dr) * math.cos(lat1),
                             math.cos(dr) - math.sin(lat1) * math.sin(lat2))
    return (math.degrees(lon2), math.degrees(lat2))


def test_empty():
    assert cradar_build_corridors(ORIGIN, []) is None


def test_degenerate_scatter():
    """n<3 退化为散点，不产非法面（评审#6）。"""
    one = cradar_build_corridors(ORIGIN, [_pt(0, 50)])
    assert one["type"] == "Scatter" and len(one["points"]) == 1
    two = cradar_build_corridors(ORIGIN, [_pt(0, 50), _pt(30, 60)])
    assert two["type"] == "Scatter" and len(two["points"]) == 2


def test_single_corridor_polygon():
    """同方向 3+ 站 -> 单走廊 Polygon，顶点闭合 >=4。"""
    pts = [_pt(180, 40), _pt(181, 90), _pt(182, 130)]  # 正南方向一串
    geo = cradar_build_corridors(ORIGIN, pts)
    assert geo["type"] == "Polygon"
    ring = geo["coordinates"][0]
    assert len(ring) >= 4
    assert ring[0] == ring[-1]  # 闭合


def test_multi_corridor_multipolygon():
    """两个相距较远方向 -> MultiPolygon。"""
    south = [_pt(180, 50), _pt(182, 100), _pt(178, 130)]
    east = [_pt(90, 45), _pt(92, 95), _pt(88, 125)]
    geo = cradar_build_corridors(ORIGIN, south + east)
    assert geo["type"] == "MultiPolygon"
    assert len(geo["coordinates"]) >= 2


def test_azimuth_basic():
    """方位角：正北≈0，正东≈90，正南≈180。"""
    north = _azimuth(ORIGIN, (ORIGIN[0], ORIGIN[1] + 1))
    east = _azimuth(ORIGIN, (ORIGIN[0] + 1, ORIGIN[1]))
    assert abs(north - 0) < 5
    assert abs(east - 90) < 8


def test_feature_collection():
    """FeatureCollection 打包：Polygon feature 带 bucket/color；Scatter 带 kind=scatter。"""
    buckets = {
        0: cradar_build_corridors(ORIGIN, [_pt(180, 40), _pt(181, 80), _pt(179, 110)]),
        1: cradar_build_corridors(ORIGIN, [_pt(90, 60)]),  # 散点
    }
    fc = cradar_build_corridor_feature_collection(ORIGIN, buckets)
    assert fc["type"] == "FeatureCollection"
    kinds = [f["properties"]["kind"] for f in fc["features"]]
    assert "corridor" in kinds
    assert "scatter" in kinds
    for f in fc["features"]:
        assert "color" in f["properties"] and "label" in f["properties"]


def test_corridor_buckets_from_results():
    """用 engine 真实结果分桶产走廊面，桶内<3 不产非法 Polygon。"""
    from src.core.engine import CRadarIsochroneEngine, EngineOptions
    eng = CRadarIsochroneEngine()
    res = eng.compute(EngineOptions(mode="FASTEST_ARRIVAL", now_hh=8, now_mm=30))
    out = cradar_corridor_buckets(res, ORIGIN)
    for b, geo in out.items():
        if geo is None:
            continue
        if geo["type"] == "Polygon":
            assert len(geo["coordinates"][0]) >= 4
        elif geo["type"] == "MultiPolygon":
            for poly in geo["coordinates"]:
                assert len(poly[0]) >= 4
        # Scatter 允许


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-v"]))
