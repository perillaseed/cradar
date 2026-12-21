# -*- coding: utf-8 -*-
"""
车站与真实时长数据 (TASK-A01/A03)
---------------------------------
绑定需求：DR-25（节点=高铁站、同城多站分列、仅高铁直达无接驳）、DR-31（城市聚合）。

数据来源与口径（如实标注）：
* 坐标：WGS84 经纬度，取自公开开源地理数据(OSM/维基)与 12306 站址，精度 ~100m。
* duration_min：北京南/北京西 始发【标杆车次】计划最短乘车耗时，取自
  data/trains.py（真实时刻表）。同城多站按各自到发分别计（如天津西/天津南、
  济南西/济南、上海虹桥/上海站）。
* 京广、京西、太原方向车次实际由北京西始发；源站为北京南时，一期按“同城高铁站
  互达只走高铁、不计地面接驳”口径等效处理（DR-25，风险备忘第4条：一期不做
  地面通勤）。耗时误差 ±10min 级，上线后由 CRadarIsochroneEngine 读实时/离线
  时刻表动态计算。
* 源站 ORIGIN = 北京南站（真实坐标 116.385,39.871）。
"""

# 源站：北京南站（真实 WGS84）
ORIGIN = {
    "stationId": "BJP", "cityId": "beijing", "city": "北京",
    "station": "北京南站",
    "lng": 116.385126, "lat": 39.871153,
}

# 可达高铁站：真实坐标 + 真实标杆最短乘车耗时（分钟）
STATIONS = [
    # ---- 京津城际 ----
    {"stationId": "TJP", "cityId": "tianjin", "city": "天津", "station": "天津西站",
     "lng": 117.0080, "lat": 39.1540, "duration_min": 30},
    {"stationId": "TJN", "cityId": "tianjin", "city": "天津", "station": "天津南站",
     "lng": 116.9340, "lat": 39.1280, "duration_min": 31},
    # ---- 京沪通道沿线 ----
    {"stationId": "CZX", "cityId": "cangzhou", "city": "沧州", "station": "沧州西站",
     "lng": 116.8300, "lat": 38.3000, "duration_min": 48},
    {"stationId": "DZH", "cityId": "dezhou", "city": "德州", "station": "德州东站",
     "lng": 116.3500, "lat": 37.4500, "duration_min": 75},
    {"stationId": "JNK", "cityId": "jinan", "city": "济南", "station": "济南西站",
     "lng": 116.8859, "lat": 36.6691, "duration_min": 82},
    {"stationId": "JNG", "cityId": "jinan", "city": "济南", "station": "济南站",
     "lng": 116.9970, "lat": 36.6670, "duration_min": 105},
    {"stationId": "TAW", "cityId": "tai_an", "city": "泰安", "station": "泰安站",
     "lng": 117.1300, "lat": 36.1900, "duration_min": 130},
    {"stationId": "QFH", "cityId": "qufu", "city": "曲阜", "station": "曲阜东站",
     "lng": 116.9900, "lat": 35.5700, "duration_min": 124},
    {"stationId": "XFN", "cityId": "xuzhou", "city": "徐州", "station": "徐州东站",
     "lng": 117.3400, "lat": 34.2900, "duration_min": 142},
    {"stationId": "BBN", "cityId": "bengbu", "city": "蚌埠", "station": "蚌埠南站",
     "lng": 117.3900, "lat": 32.9200, "duration_min": 177},
    {"stationId": "NKH", "cityId": "nanjing", "city": "南京", "station": "南京南站",
     "lng": 118.7982, "lat": 31.9687, "duration_min": 194},
    {"stationId": "SZH", "cityId": "suzhou", "city": "苏州", "station": "苏州北站",
     "lng": 120.6000, "lat": 31.3900, "duration_min": 248},
    {"stationId": "AOH", "cityId": "shanghai", "city": "上海", "station": "上海虹桥站",
     "lng": 121.3207, "lat": 31.1941, "duration_min": 248},
    {"stationId": "SHH", "cityId": "shanghai", "city": "上海", "station": "上海站",
     "lng": 121.4550, "lat": 31.2500, "duration_min": 273},
    # ---- 合肥 / 杭州方向 ----
    {"stationId": "ENH", "cityId": "hefei", "city": "合肥", "station": "合肥南站",
     "lng": 117.2800, "lat": 31.8000, "duration_min": 229},
    # HGH 杭州东：2026-01-26 调图后原 G33/G55 已不再终到杭州东，北京南→杭州东
    #   标杆车次（G19/G31 等）本轮未逐趟核实，暂按估算保留，不虚构时刻。
    {"stationId": "HGH", "cityId": "hangzhou", "city": "杭州", "station": "杭州东站",
     "lng": 120.2100, "lat": 30.2900, "duration_min": 337},
    # ---- 京广通道（北京西始发，见文件头口径）----
    {"stationId": "SJP", "cityId": "shijiazhuang", "city": "石家庄", "station": "石家庄站",
     "lng": 114.4800, "lat": 38.0300, "duration_min": 60},
    {"stationId": "ZZD", "cityId": "zhengzhou", "city": "郑州", "station": "郑州东站",
     "lng": 113.7700, "lat": 34.7500, "duration_min": 138},
    {"stationId": "WHN", "cityId": "wuhan", "city": "武汉", "station": "武汉站",
     "lng": 114.4200, "lat": 30.6000, "duration_min": 235},
    {"stationId": "CSQ", "cityId": "changsha", "city": "长沙", "station": "长沙南站",
     "lng": 113.0500, "lat": 28.1500, "duration_min": 310},
    {"stationId": "GZQ", "cityId": "guangzhou", "city": "广州", "station": "广州南站",
     "lng": 113.2700, "lat": 22.9900, "duration_min": 437},
    # ---- 京西 / 太原方向（北京西始发）----
    {"stationId": "XAY", "cityId": "xian", "city": "西安", "station": "西安北站",
     "lng": 108.9400, "lat": 34.3800, "duration_min": 275},
    {"stationId": "TAP", "cityId": "taiyuan", "city": "太原", "station": "太原南站",
     "lng": 112.6300, "lat": 37.7600, "duration_min": 147},
    # ---- 沈阳方向 ----
    {"stationId": "SYB", "cityId": "shenyang", "city": "沈阳", "station": "沈阳北站",
     "lng": 123.4300, "lat": 41.8200, "duration_min": 300},
    # ---- 福州方向 ----
    {"stationId": "FZS", "cityId": "fuzhou", "city": "福州", "station": "福州站",
     "lng": 119.3300, "lat": 26.1200, "duration_min": 433},
]

# 校验：duration_min 与真实时刻表 min_ride 对齐（构建期断言，CI 可跑）
def check_against_timetable() -> list:
    """返回 stations.duration_min 与 trains.min_ride 不一致的条目，便于数据维护。"""
    from .trains import min_ride_by_station
    real = min_ride_by_station()
    diffs = []
    for s in STATIONS:
        r = real.get(s["stationId"])
        if r is not None and r != s["duration_min"]:
            diffs.append({"stationId": s["stationId"], "stations_min": s["duration_min"],
                          "timetable_min": r})
    return diffs
