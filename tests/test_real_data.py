# -*- coding: utf-8 -*-
"""真实数据一致性 (TASK-A01~A03)：坐标范围、时长与时刻表对齐、真实发车可用。"""
import sys, json, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from src.data.stations import ORIGIN, STATIONS, check_against_timetable
from src.data.trains import TRAINS, min_ride_by_station, fastest_arrival_min, next_departure_min
from src.data.cradar_pack import build_pack, pack_sha256


def test_coords_wgs84_range():
    assert 115.0 < ORIGIN["lng"] < 117.5 and 39.0 < ORIGIN["lat"] < 41.0
    for s in STATIONS:
        assert 73.0 < s["lng"] < 135.0, s
        assert 18.0 < s["lat"] < 54.0, s
        assert s["duration_min"] > 0


def test_station_ids_unique():
    ids = [s["stationId"] for s in STATIONS]
    assert len(ids) == len(set(ids))


def test_duration_matches_timetable():
    """stations.duration_min 与车次时刻表推导的最短乘车时长一致（允许未覆盖站跳过）。"""
    diffs = check_against_timetable()
    assert diffs == [], diffs


def test_real_trains_sane():
    real = min_ride_by_station()
    assert real["AOH"] > real["NKH"]          # 上海虹桥(248) 比 南京南(200) 远
    assert real["GZQ"] > real["WHN"]           # 广州比武汉远
    assert 240 <= real["AOH"] <= 300           # 北京南→上海虹桥标杆 4~5h
    assert real["AOH"] == 248          # G13 一站直达 4h08m（调图后 G3 终到上海站）


def test_fastest_arrival_uses_real_departure():
    # 08:00 → 天津方向最近核实城际 C2049 12:21（调图后 C2021 改 17:02），到达 12:51
    arr = fastest_arrival_min(8 * 60, "TJP", 30)
    assert arr == 12 * 60 + 21 + 30


def test_next_departure_cross_midnight():
    n = next_departure_min(23 * 60 + 50, [6 * 60])
    assert n == 24 * 60 + 6 * 60


def test_pack_contains_trains_and_sha():
    p = build_pack()
    assert p["schemaVersion"]
    assert len(p["trains"]) == len(TRAINS) >= 20
    assert p["stations"] and "dataSource" in p
    assert pack_sha256(p).startswith("sha256-")


def test_web_stations_json_in_sync():
    """前端内联/JSON 与 Python 数据一致（防止前端漏更新）。"""
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "web", "data", "cradar-stations.json")
    if not os.path.exists(path):
        return
    d = json.load(open(path, encoding="utf-8"))
    assert len(d["stations"]) == len(STATIONS)
    for a, b in zip(d["stations"], STATIONS):
        assert a["stationId"] == b["stationId"]
        assert abs(a["lng"] - b["lng"]) < 1e-6 and abs(a["lat"] - b["lat"]) < 1e-6
        assert a["duration_min"] == b["duration_min"]
