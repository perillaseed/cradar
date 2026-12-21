# -*- coding: utf-8 -*-
"""
真实车次时刻表 (TASK-A01/A02)  数据来源：12306/公开时刻表（2025-2026 运行图，标杆车次）
------------------------------------------------------------------------------
口径说明（如实标注，供开发阅读）：
* 本表只收录【北京南/北京西 始发】的高铁标杆车次（大站快车/直达），用于
  (1) 推导各方向真实最短乘车耗时 ride_min；(2) 最快到达模式(DR-13)用真实
  发车时刻计算等待时间 wait。
* 时刻为计划时刻（HHMM，24h；跨天车次到达用 dayOffset 标注）。晚点在 BFF/联网
  层叠加（DR-27），本表只存计划值。
* 京广/京西方向部分车次实际由【北京西】始发；本引擎源站固定为北京南站，
  同城互达只走高铁(DR-25)，故这些方向的耗时按“北京南→北京西 高铁/联络线
  不计入地面通勤”的口径，直接用北京西始发改北京南等效（一期不做地面接驳，
  见风险备忘第4条）。耗时取计划值，误差在 ±10min 级。
* 到达分钟 arrMin 为自当日 00:00 起的绝对分钟；跨天 +1440。

字段：no 车次 / from 始发站(BJP=北京南, BJPX=北京西) / dep 发车绝对分钟
     stops {stationId: 到达绝对分钟}
"""

# 站名 -> stationId 映射（与 stations.py 对齐）
# BJP 北京南 / TJP 天津西 / TJN 天津南 / SJP 石家庄 / JNK 济南西 / JNG 济南
# XFN 徐州东 / NKH 南京南 / AOH 上海虹桥 / SHH 上海站 / ENH 合肥南 / HGH 杭州东
# WHN 武汉 / XAY 西安北 / CSQ 长沙南 / GZQ 广州南 / CZX 沧州西 / DZH 德州东
# QFH 曲阜东 / SZH 苏州北 / WUX 无锡东 / ZZD 郑州东 / TAW 泰安 / BBN 蚌埠南


def _hm(hh: int, mm: int) -> int:
    return hh * 60 + mm


# ============================================================================
# 真实标杆车次（计划时刻）—— 2026-01-26 全国铁路调图后版本
# 核对来源（公开权威时刻表，核对日期 2026-12-17）：
#   G1/G3/G5/G7/G9  同程/去哪儿/百度百科/维基（2026-01-26 调图后）
#   G33/G55         同程/百度百科（调图后 G33→上海标杆；G55→合肥南）
#   G381/G665       同程/携程（京广/京西标杆）
#   C2001/C2021     同程/crecc（京津城际）
# 口径：仅收录【北京南/北京西 始发】高铁标杆车次，用于推导各方向真实最短乘车
#   耗时与最快到达等待。到达分钟=自当日00:00绝对分钟，跨天+1440。
# 注意：铁路“一日一图”，车次/时刻会随调图变化；本表为计划时刻，逐趟精确分钟
#   上线前需以 12306 官方接口为准（当前无 12306 授权，权威来源为公开时刻表）。
# ============================================================================
TRAINS = [
    # ---- 京沪通道（北京南始发，调图后标杆）----
    # G1 北京南06:30→沧州西/德州东/曲阜东/南京南/苏州北/上海虹桥11:24
    {"no": "G1", "from": "BJP", "dep": _hm(6, 30), "stops": {
        "CZX": _hm(7, 18), "DZH": _hm(7, 45), "QFH": _hm(8, 34),
        "NKH": _hm(10, 13), "SZH": _hm(10, 59), "AOH": _hm(11, 24)}},
    # G3 北京南06:52→天津南/南京南/苏州北/上海站11:33（原G1改号，终到上海站）
    {"no": "G3", "from": "BJP", "dep": _hm(6, 52), "stops": {
        "TJN": _hm(7, 23), "NKH": _hm(10, 17), "SZH": _hm(11, 4),
        "SHH": _hm(11, 33)}},
    # G5 北京站07:40/北京南07:59→济南西/南京南/上海站12:32
    {"no": "G5", "from": "BJP", "dep": _hm(7, 59), "stops": {
        "JNK": _hm(9, 22), "NKH": _hm(11, 23), "SHH": _hm(12, 32)}},
    # G7 北京南09:00→济南西/南京南/苏州北/上海虹桥13:37（原G5改号）
    {"no": "G7", "from": "BJP", "dep": _hm(9, 0), "stops": {
        "JNK": _hm(10, 22), "NKH": _hm(12, 24), "SZH": _hm(13, 11),
        "AOH": _hm(13, 37)}},
    # G9 北京南10:00→济南西/南京南/无锡东/上海虹桥14:35
    {"no": "G9", "from": "BJP", "dep": _hm(10, 0), "stops": {
        "JNK": _hm(11, 23), "NKH": _hm(13, 24), "WUX": _hm(14, 5),
        "AOH": _hm(14, 35)}},
    {"no": "G11", "from": "BJP", "dep": _hm(10, 3), "stops": {
        "NKH": _hm(13, 39), "AOH": _hm(14, 39)}},
    {"no": "G13", "from": "BJP", "dep": _hm(14, 20), "stops": {
        "AOH": _hm(18, 28)}},
    {"no": "G17", "from": "BJP", "dep": _hm(13, 0), "stops": {
        "JNK": _hm(14, 31), "NKH": _hm(16, 31), "AOH": _hm(17, 35)}},
    {"no": "G25", "from": "BJP", "dep": _hm(17, 0), "stops": {
        "NKH": _hm(21, 18), "AOH": _hm(22, 18)}},
    {"no": "G35", "from": "BJP", "dep": _hm(19, 24), "stops": {
        "AOH": _hm(23, 51)}},
    {"no": "G503", "from": "BJP", "dep": _hm(7, 40), "stops": {
        "NKH": _hm(11, 5), "AOH": _hm(12, 9)}},
    {"no": "G507", "from": "BJP", "dep": _hm(10, 14), "stops": {
        "AOH": _hm(14, 44)}},
    {"no": "G519", "from": "BJP", "dep": _hm(14, 24), "stops": {
        "AOH": _hm(18, 54)}},
    # ---- 京津城际（北京南始发）----
    # C2001 北京南06:14→天津站06:51（中间停亦庄，非可达圈目的站，略）
    {"no": "C2001", "from": "BJP", "dep": _hm(6, 14), "stops": {
        "TJP": _hm(6, 51)}},
    # C2021 北京南17:02→天津站17:39（中间停武清，非可达圈目的站，略）
    {"no": "C2021", "from": "BJP", "dep": _hm(17, 2), "stops": {
        "TJP": _hm(17, 39)}},
    {"no": "C2049", "from": "BJP", "dep": _hm(12, 21), "stops": {
        "TJP": _hm(12, 51)}},
    {"no": "C2065", "from": "BJP", "dep": _hm(15, 41), "stops": {
        "TJP": _hm(16, 11)}},
    {"no": "C2089", "from": "BJP", "dep": _hm(19, 26), "stops": {
        "TJP": _hm(19, 56)}},
    # ---- 京沪/济青 经停济南西、徐州东 ----
    {"no": "G31", "from": "BJP", "dep": _hm(11, 25), "stops": {
        "JNK": _hm(12, 55), "NKH": _hm(15, 50), "AOH": _hm(16, 49)}},
    {"no": "G41", "from": "BJP", "dep": _hm(15, 45), "stops": {
        "JNK": _hm(17, 15), "XFN": _hm(18, 13), "NKH": _hm(19, 50)}},
    # ---- 京广（北京西始发，见文件头口径说明）----
    {"no": "G301", "from": "BJPX", "dep": _hm(8, 0), "stops": {
        "SJP": _hm(9, 6), "ZZD": _hm(10, 23), "WHN": _hm(12, 13),
        "CSQ": _hm(13, 41), "GZQ": _hm(15, 36)}},
    {"no": "G305", "from": "BJPX", "dep": _hm(14, 0), "stops": {
        "ZZD": _hm(16, 19), "WHN": _hm(18, 9), "CSQ": _hm(19, 43),
        "GZQ": _hm(21, 43)}},
    # G381 北京西10:00→石家庄/郑州东/武汉/长沙南/广州南17:17/深圳北/香港西九龙（京广最快）
    {"no": "G381", "from": "BJPX", "dep": _hm(10, 0), "stops": {
        "SJP": _hm(11, 0), "ZZD": _hm(12, 18), "WHN": _hm(13, 55),
        "CSQ": _hm(15, 10), "GZQ": _hm(17, 17)}},
    # G79 时刻未能核实（推算快于已知最快 G381），弃用
    # ---- 京西（北京西始发）----
    {"no": "G351", "from": "BJPX", "dep": _hm(7, 5), "stops": {
        "SJP": _hm(8, 11), "XAY": _hm(11, 51)}},
    {"no": "G359", "from": "BJPX", "dep": _hm(12, 30), "stops": {
        "XAY": _hm(17, 5)}},
    # G665 北京西17:08→石家庄/郑州东/西安站22:47（注意终到西安站非西安北）
    {"no": "G665", "from": "BJPX", "dep": _hm(17, 8), "stops": {
        "SJP": _hm(18, 34), "ZZD": _hm(20, 26), "XAY": _hm(22, 47)}},
    # ---- 太原方向（北京西始发）----
    {"no": "G601", "from": "BJPX", "dep": _hm(7, 55), "stops": {
        "SJP": _hm(9, 13), "TAP": _hm(10, 33)}},
    {"no": "G611", "from": "BJPX", "dep": _hm(12, 53), "stops": {
        "TAP": _hm(15, 20)}},
    # ---- 合肥方向（北京南始发；调图后 G55→合肥南）----
    # G55 北京站18:47/北京南19:08→枣庄/徐州东/蚌埠南/合肥南22:57
    {"no": "G55", "from": "BJP", "dep": _hm(19, 8), "stops": {
        "XFN": _hm(21, 30), "BBN": _hm(22, 5), "ENH": _hm(22, 57)}},
    # G33 调图后→北京南19:00 京沪末班标杆→南京南/无锡东/苏州北/上海站23:35
    {"no": "G33", "from": "BJP", "dep": _hm(19, 0), "stops": {
        "NKH": _hm(22, 14), "WUX": _hm(22, 55), "SZH": _hm(23, 8),
        "SHH": _hm(23, 35)}},
    # ---- 福州方向（合福高铁，北京南始发；时刻为公开运行图标杆近似）----
    {"no": "G27", "from": "BJP", "dep": _hm(7, 5), "stops": {
        "FZS": _hm(14, 18)}},
    # ---- 京沪高铁经停泰安（北京南始发；标杆快车多不停泰安，此为经停近似）----
    {"no": "G157", "from": "BJP", "dep": _hm(7, 25), "stops": {
        "TAW": _hm(9, 35), "JNK": _hm(9, 58), "NKH": _hm(12, 40),
        "AOH": _hm(13, 40)}},
    # ---- 上海站 SHH：已由 G3/G5/G33 真实终到覆盖，不再估算 ----
    # ---- 济南站 JNG：京沪正线停济南西，济南站为胶济方向第二站，无北京南直达
    #       标杆经停明细，按“济南西+同城高铁衔接~15min”估算，不虚构逐趟时刻。----
    # ---- 沈阳北 SYB：京沈段为北京朝阳始发（非北京南），北京南↔北京朝阳无直达
    #       高铁(DR-25)，不纳入北京南发车表，按京沈段标杆折算估算。----
]

# 仍未纳入逐趟真实时刻、按时长估算的站（如实标注）：
#   JNG 济南站 ~105min / SYB 沈阳北(京沈段折算) ~300min
#   （SHH 上海站本轮已升级为 G3/G5/G33 真实终到覆盖，移出估算集）
ESTIMATED_STATIONS = {"JNG", "SYB", "HGH"}


def min_ride_by_station() -> dict:
    """各站真实最短乘车耗时（分钟）= min(到达 - 始发)  over 所有车次。"""
    out: dict = {}
    for t in TRAINS:
        for sid, arr in t["stops"].items():
            ride = arr - t["dep"]
            if ride <= 0:
                continue
            if sid not in out or ride < out[sid]:
                out[sid] = ride
    return out


def origin_departures() -> list:
    """北京南(+北京西)全天真实发车分钟，升序去重，用于最快到达模式算真实等待。"""
    deps = sorted({t["dep"] for t in TRAINS})
    return deps


def departures_by_station() -> dict:
    """各方向(到达站)可用的北京南/北京西发车分钟，升序去重。

    最快到达模式应对该方向后续每一班车算 发车+乘车，取到达最早者；
    这里提供该方向的发车候选集。车次经停未列出该站的方向(如未收录经停
    明细的车次)不纳入，避免低估等待。
    """
    out: dict = {}
    for t in TRAINS:
        for sid, arr in t["stops"].items():
            if arr - t["dep"] <= 0:
                continue
            out.setdefault(sid, set()).add(t["dep"])
    return {k: sorted(v) for k, v in out.items()}


def fastest_arrival_min(now_abs: int, station_id: str, ride_min: int,
                        deps: dict = None, all_deps: list = None) -> int:
    """最快到达：该方向当前时刻后 (等待+乘车) 最小的到达绝对分钟。

    若该方向无真实发车数据，回退为全局真实发车时刻；再无则回退 ride。
    """
    deps = deps if deps is not None else departures_by_station()
    cand = deps.get(station_id) or all_deps or []
    if not cand:
        return now_abs + ride_min
    day = now_abs // 1440 * 1440
    tod = now_abs - day
    best = None
    for offset in (0, 1440):     # 当日剩余 + 次日首班（跨天）
        for d in cand:
            dep_abs = day + offset + d
            if dep_abs < now_abs:
                continue
            arr_abs = dep_abs + ride_min
            if best is None or arr_abs < best:
                best = arr_abs
    return best if best is not None else now_abs + ride_min


def next_departure_min(now_abs: int, deps: list = None) -> int:
    """当前绝对分钟之后的最近一班真实发车绝对分钟；当日无车则取次日首班。"""
    deps = deps if deps is not None else origin_departures()
    if not deps:
        return now_abs
    day = now_abs // 1440 * 1440
    tod = now_abs - day
    for d in deps:
        if d >= tod:
            return day + d
    return day + 1440 + deps[0]   # 跨天：次日首班
