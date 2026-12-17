# -*- coding: utf-8 -*-
"""
CRadarIsochroneEngine  (TASK-B01)
---------------------------------
绑定需求：DR-13（最快到达/最短行程双模式）、DR-25（同城高铁直达、节点=站、无接驳）、
DR-27（晚点仅 3h 窗口，超时降级计划时刻）、DR-14（边界归桶）、DR-31（城市聚合）、
评审#6（凸包退化防御）。

双模式（DR-13）
* FASTEST_ARRIVAL（默认）：总时间 = 等待 + 乘车 = (发车绝对时间 - 当前出发时刻) + 乘车耗时
                          = 到达绝对时间 - 当前出发时刻。按“我现在出门多久到”归桶。
* SHORTEST_TRIP：只算乘车耗时（到达 - 发车），不看发车时间窗口。

晚点（DR-27）
* delay_min 仅在未来 3h(=180min) 发车窗口内有效；>3h 用前站跟踪近似(由 BFF 层填入)、
  接口超时/403/429 -> delay_min=None 降级回计划时刻，绝不阻塞 compute()。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from .cradar_time import cradar_to_absolute_min
from .cradar_geo import cradar_bucket_of, cradar_km_to_deg_lat, cradar_km_to_deg_lng
from .cradar_cluster import cradar_cluster_stations, cradar_build_isochrone_polygon
from .cradar_delay import (resolve_delay, apply_delay_to_departure,
                           SRC_PRECURSOR, DELAY_WINDOW_MIN)
from ..data.stations import ORIGIN, STATIONS
from ..data.trains import (min_ride_by_station, next_departure_min,
                           origin_departures, departures_by_station,
                           fastest_arrival_min)

DELAY_WINDOW_MIN = 180  # 12306 正晚点仅开放未来 3h
_REAL_RIDE = min_ride_by_station()     # 真实标杆最短乘车时长（stationId -> min）
_REAL_DEPS = origin_departures()       # 北京南/北京西真实发车分钟（升序）
_REAL_DEP_BY_ST = departures_by_station()  # 各方向可用发车分钟


@dataclass
class EngineOptions:
    mode: str = "FASTEST_ARRIVAL"        # FASTEST_ARRIVAL | SHORTEST_TRIP
    now_hh: int = 8
    now_mm: int = 0
    soft_cap_min: int = 480              # 软上限 8h，超出界外
    bucket_filter: Optional[List[int]] = None  # 前端滑块区间过滤，如 [1,5] 小时 -> 桶 0..4
    # 晚点（DR-27）：BFF/联网层取到的晚点信息；None=取不到->降级计划时刻，绝不阻塞
    live_delay: Optional[int] = None         # 3h 窗口内实时晚点
    precursor_delay: Optional[int] = None    # >3h 前站推算晚点(近似)


@dataclass
class ReachResult:
    stationId: str
    cityId: str
    city: str
    station: str
    lng: float
    lat: float
    ride_min: int
    wait_min: int
    total_min: int
    bucket: Optional[int]
    delayed: bool
    delay_min: int = 0           # 实际叠加的晚点分钟(DR-27)
    delay_source: str = "SCHEDULE"  # LIVE/PRECURSOR/SCHEDULE
    delay_approx: bool = False   # 前站推算=True，UI 需标“仅供参考”
    delay_degraded: bool = False # 接口失败降级计划=True


class CRadarIsochroneEngine:
    def __init__(self, origin: dict = ORIGIN, stations: List[dict] = None):
        self.origin = origin
        self.stations = stations if stations is not None else STATIONS

    def compute(self, opts: EngineOptions) -> List[ReachResult]:
        now_abs = cradar_to_absolute_min(opts.now_hh, opts.now_mm)
        results: List[ReachResult] = []
        for s in self.stations:
            # 真实标杆最短乘车时长；时刻表未覆盖的站回退 stations.duration_min
            ride = _REAL_RIDE.get(s["stationId"], s["duration_min"])
            # 计划发车：当前时刻之后该方向【真实车次】到达最早者（等待+乘车最小）
            # 晚点(DR-27)：只对“下一班计划发车”判定窗口并叠加晚点；晚点只推迟发车，
            # 不改变乘车耗时 ride。取不到晚点->降级计划时刻，绝不阻塞。
            dep_now = next_departure_min(now_abs, _REAL_DEPS)
            ddec = resolve_delay(dep_now, now_abs, opts.live_delay, opts.precursor_delay)
            ride_eff = ride
            if opts.mode == "FASTEST_ARRIVAL":
                arr_abs = fastest_arrival_min(now_abs, s["stationId"], ride_eff,
                                              _REAL_DEP_BY_ST, _REAL_DEPS)
                total = max(0, arr_abs - now_abs)
                wait = max(0, total - ride_eff)
                # 晚点叠加：实际到达 = 计划到达 + 晚点；总时长随之增加
                total += ddec.delay_min
                wait += ddec.delay_min
            else:
                wait = max(0, dep_now - now_abs) + ddec.delay_min
                total = ride_eff
            bucket = cradar_bucket_of(total, opts.soft_cap_min)
            results.append(ReachResult(
                stationId=s["stationId"], cityId=s["cityId"], city=s["city"],
                station=s["station"], lng=s["lng"], lat=s["lat"],
                ride_min=ride, wait_min=wait, total_min=total, bucket=bucket,
                delayed=ddec.delay_min > 0,
                delay_min=ddec.delay_min, delay_source=ddec.source,
                delay_approx=ddec.approximated, delay_degraded=ddec.degraded,
            ))
        return results

    def _next_departure(self, now_abs: int, ride: int) -> int:
        """演示用：假定每小时整点发车，取当前时刻之后最近整点。"""
        remainder = now_abs % 60
        return now_abs + (0 if remainder == 0 else 60 - remainder)

    def buckets(self, results: List[ReachResult], opts: EngineOptions):
        """按桶分组，桶内 <3 站退化为散点（评审#6）。返回 {bucket_index: geojson|scatter}。"""
        grouped: dict = {}
        for r in results:
            if r.bucket is None:
                continue
            if opts.bucket_filter and not (opts.bucket_filter[0] <= r.bucket <= opts.bucket_filter[1]):
                continue
            grouped.setdefault(r.bucket, []).append(r)
        out = {}
        for b, rs in grouped.items():
            pts = [(r.lng, r.lat) for r in rs]
            out[b] = cradar_build_isochrone_polygon(pts)
        return out

    def clustered(self, results: List[ReachResult]) -> List[dict]:
        """城市聚合：多站显城市+最短时长，单站显站名+时长（DR-31）。"""
        rows = [r for r in results if r.bucket is not None]
        return cradar_cluster_stations([
            {"stationId": r.stationId, "cityId": r.cityId, "city": r.city,
             "station": r.station, "lng": r.lng, "lat": r.lat,
             "duration_min": r.total_min}
            for r in rows
        ])
