# -*- coding: utf-8 -*-
"""算法内核单元测试 —— T-ISO 边界组。
覆盖：归桶边界(DR-14)、凸包退化 n=0/1/2(评审#6)、双模式(DR-13)、
城市聚合(DR-31)、跨天到达、已发车过滤。
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.cradar_geo import cradar_bucket_of, cradar_ring_radius_px, cradar_azimuth_spread
from src.core.cradar_cluster import cradar_cluster_stations, cradar_build_isochrone_polygon, cradar_convex_hull
from src.core.engine import CRadarIsochroneEngine, EngineOptions


# ---------- T-ISO-01 归桶边界（DR-14：左开右闭，2h01m->3h） ----------
def test_bucket_boundary_left_open_right_closed():
    assert cradar_bucket_of(60) == 0        # 整点归本桶
    assert cradar_bucket_of(1) == 0
    assert cradar_bucket_of(120) == 1       # 2h 整归 2h 桶
    assert cradar_bucket_of(121) == 2       # 2h01m -> 3h 桶（评审示例）
    assert cradar_bucket_of(180) == 2
    assert cradar_bucket_of(181) == 3
    assert cradar_bucket_of(360) == 4
    assert cradar_bucket_of(480) == 5       # 8h 整归 8h 桶
    assert cradar_bucket_of(481) is None    # 超软上限界外
    assert cradar_bucket_of(-5) is None


# ---------- T-ISO-02/03/04 凸包退化防御（评审#6：n<3 不产非法 Polygon） ----------
def test_polygon_degenerate_n0():
    assert cradar_build_isochrone_polygon([]) is None


def test_polygon_degenerate_n1():
    r = cradar_build_isochrone_polygon([(116.4, 39.9)])
    assert r["type"] == "Scatter"


def test_polygon_degenerate_n2():
    r = cradar_build_isochrone_polygon([(116.4, 39.9), (117.0, 39.1)])
    assert r["type"] == "Scatter"


def test_polygon_valid_n3():
    r = cradar_build_isochrone_polygon([(116.4, 39.9), (117.0, 39.1), (116.8, 38.9)])
    assert r["type"] == "Polygon"
    ring = r["coordinates"][0]
    assert len(ring) >= 4           # 闭合环至少 4 点
    assert ring[0] == ring[-1]      # 首尾闭合


def test_convex_hull_collinear_degrades_to_scatter():
    # 三点共线 -> 凸包顶点 <3 -> 退化为散点
    r = cradar_build_isochrone_polygon([(0, 0), (1, 1), (2, 2)])
    assert r["type"] == "Scatter"


# ---------- T-ISO-05 双模式（DR-13） ----------
def test_mode_shortest_vs_fastest():
    eng = CRadarIsochroneEngine()
    fastest = eng.compute(EngineOptions(mode="FASTEST_ARRIVAL", now_hh=8, now_mm=0))
    shortest = eng.compute(EngineOptions(mode="SHORTEST_TRIP", now_hh=8, now_mm=0))
    fmap = {r.stationId: r for r in fastest}
    smap = {r.stationId: r for r in shortest}
    # 最短行程不含等待，总时长 <= 最快到达
    for sid in smap:
        assert smap[sid].total_min <= fmap[sid].total_min
        assert smap[sid].wait_min == 0


def test_fastest_arrival_includes_wait():
    eng = CRadarIsochroneEngine()
    # 调图后：08:30 后最近已核实天津方向城际为 C2049 北京南 12:21 发 → 等 231min + 乘 30min
    res = eng.compute(EngineOptions(mode="FASTEST_ARRIVAL", now_hh=8, now_mm=30))
    tjp = next(r for r in res if r.stationId == "TJP")
    assert tjp.wait_min == 231
    assert tjp.ride_min == 30
    assert tjp.total_min == tjp.wait_min + tjp.ride_min


# ---------- T-ISO-06 城市聚合（DR-31：多站显城市+最短，单站显站名） ----------
def test_cluster_multistation_city_and_min():
    eng = CRadarIsochroneEngine()
    res = eng.compute(EngineOptions(mode="SHORTEST_TRIP"))
    clustered = eng.clustered(res)
    tj = next(c for c in clustered if c["cityId"] == "tianjin")
    assert tj["kind"] == "city"
    assert tj["count"] == 2
    assert tj["duration_min"] == 30            # 真实标杆：天津西 30min（最短站）
    assert len(tj["children"]) == 2


def test_cluster_singlestation_shows_station():
    eng = CRadarIsochroneEngine()
    res = eng.compute(EngineOptions(mode="SHORTEST_TRIP"))
    clustered = eng.clustered(res)
    sjz = next(c for c in clustered if c["cityId"] == "shijiazhuang")
    assert sjz["kind"] == "station"
    assert sjz["station"] == "石家庄站"
    assert sjz["count"] == 1


# ---------- T-ISO-07 跨天到达 / 已发车过滤 ----------
def test_cross_day_arrival_bucket():
    # 广州南 8h 正好界内；验证跨天数据不崩且能归桶
    eng = CRadarIsochroneEngine()
    res = eng.compute(EngineOptions(mode="SHORTEST_TRIP"))
    gz = next(r for r in res if r.stationId == "GZQ")
    assert gz.ride_min == 437 and gz.bucket == 5   # 真实标杆 G381 7h17；档位为 1/2/3/4/6/8h，7h17→8h档


def test_departed_filter_concept():
    from src.core.cradar_time import cradar_is_departed, cradar_to_absolute_min
    dep = cradar_to_absolute_min(8, 0)
    assert cradar_is_departed(dep, cradar_to_absolute_min(8, 30)) is True
    assert cradar_is_departed(dep, cradar_to_absolute_min(7, 30)) is False


# ---------- T-ISO-08 雷达圈半径映射 + 同方位防重叠（DR-16） ----------
def test_ring_radius_mapping():
    # 半径映射统一配置 cradar_config.json：basePx=60, pxPerHour=60（DR-16，与前端一致）
    assert cradar_ring_radius_px(60) == 60.0
    assert cradar_ring_radius_px(120) == 120.0
    assert cradar_ring_radius_px(480) == 480.0


def test_azimuth_spread_no_overlap():
    assert cradar_azimuth_spread(45.0, 0) == 45.0
    assert cradar_azimuth_spread(45.0, 1) != cradar_azimuth_spread(45.0, 2)
    assert abs(cradar_azimuth_spread(45.0, 1) - 45.0) == 3.0
