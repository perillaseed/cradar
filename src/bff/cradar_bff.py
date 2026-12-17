# -*- coding: utf-8 -*-
"""
CRadar BFF 真实三接口 (TASK-E01~E05, 绑定 DR-29《BFF 接口契约摘要》)
--------------------------------------------------------------------
零依赖（Python 标准库）轻量 BFF，符合一期 L0 零成本档：可单机/云函数运行。
本模块把「可测试的纯逻辑」与「HTTP 传输」分离：
  * 频控 RateLimiter / 熔断 CircuitBreaker / 契约响应 / 三接口处理
    均为纯函数或内存对象，tests/test_bff.py 直接调用，无需起网络；
  * cradar_bff_server.py 用 http.server 把它挂成真实 HTTP 服务。

契约（DR-29）：成功 {code:200,data,...}；错误 {code,data:null,error}。
统一错误码：400 参数/超预售期、404 未知路径、429 限流、503 上游失败(熔断)。
频控：单 IP QPS 上限 + 全局 QPS；余票/检票口代理独立熔断。

数据来源：时刻/预售期读 src.data.trains / stations（真实标杆车次）。
余票、检票口、晚点为「上游代理」，一期无真实 12306 授权时返回结构化占位
（state=UNKNOWN 等），并明确标注来源；不在 BFF 内伪造真值。
"""

import time
import threading
from collections import deque

from ..data.stations import STATIONS, ORIGIN
from ..data import trains as _trains

PRESALE_DAYS = 15                 # 预售期(DR-30)
DELAY_WINDOW_MIN = 180            # 12306 正晚点仅未来 3h (DR-27)

# 频控参数（DR-29）：可按部署调整
IP_QPS_LIMIT = 5                  # 单 IP 每秒上限
GLOBAL_QPS_LIMIT = 50             # 全局每秒上限
TICKET_CIRCUIT_THRESHOLD = 5      # 余票连续失败阈值
TICKET_CIRCUIT_OPEN_SEC = 30      # 熔断打开时长
GATE_CIRCUIT_THRESHOLD = 5
GATE_CIRCUIT_OPEN_SEC = 30

STATION_IDS = {s["stationId"] for s in STATIONS}


# ---------------- 契约响应 ----------------
def ok(data):
    return {"code": 200, "data": data, "error": None}


def err(code, error):
    return {"code": code, "data": None, "error": error}


# ---------------- 频控（滑动窗口 1s） ----------------
class RateLimiter:
    def __init__(self, ip_limit=IP_QPS_LIMIT, global_limit=GLOBAL_QPS_LIMIT):
        self.ip_limit = ip_limit
        self.global_limit = global_limit
        self._ip = {}                 # ip -> deque[timestamp]
        self._global = deque()
        self._lock = threading.Lock()

    def _prune(self, dq, now):
        while dq and (now - dq[0]) >= 1.0:
            dq.popleft()

    def allow(self, ip):
        now = time.time()
        with self._lock:
            self._prune(self._global, now)
            if len(self._global) >= self.global_limit:
                return False
            dq = self._ip.get(ip)
            if dq is None:
                dq = self._ip[ip] = deque()
            self._prune(dq, now)
            if len(dq) >= self.ip_limit:
                return False
            dq.append(now)
            self._global.append(now)
            return True


# ---------------- 熔断（余票/检票口独立） ----------------
class CircuitBreaker:
    def __init__(self, threshold, open_sec):
        self.threshold = threshold
        self.open_sec = open_sec
        self.fail = 0
        self.opened_at = 0.0

    def is_open(self, now=None):
        now = now or time.time()
        if self.fail >= self.threshold:
            if (now - self.opened_at) < self.open_sec:
                return True
            # 半开：超时后放行一次
            self.fail = 0
        return False

    def record_success(self):
        self.fail = 0

    def record_failure(self):
        self.fail += 1
        if self.fail >= self.threshold:
            self.opened_at = time.time()


# ---------------- 工具 ----------------
def within_presale(date_str, now=None):
    """date_str: YYYY-MM-DD；超预售期或过去日期返回 False。"""
    if not date_str:
        return True
    try:
        import datetime
        d = datetime.datetime.strptime(date_str, "%Y-%m-%d").date()
        now = now or time.time()
        today = datetime.datetime.fromtimestamp(now).date()
        maxd = (datetime.datetime.fromtimestamp(now) +
                datetime.timedelta(days=PRESALE_DAYS - 1)).date()
        return today <= d <= maxd
    except ValueError:
        return False


def delay_applicable(dep_in_min):
    """晚点仅适用未来 0~3h 内发车 (DR-27)。"""
    return dep_in_min is not None and 0 <= dep_in_min <= DELAY_WINDOW_MIN


def _lookup_delay(station_id, dep_in_min):
    """上游晚点查询占位。一期无 12306 授权：返回 UNKNOWN，不伪造真值。
    dep_in_min 超 3h → approximated=True（前站推算，DR-27）。"""
    if dep_in_min is None:
        return {"stationId": station_id, "delayMin": None,
                "source": "SCHEDULE", "approximated": False, "note": "无发车时刻"}
    if dep_in_min > DELAY_WINDOW_MIN:
        return {"stationId": station_id, "delayMin": None,
                "source": "PRECURSOR", "approximated": True,
                "note": "超3h晚点窗口，前站推算仅供参考"}
    # 3h 内但无实时源 → 计划时刻（degraded）
    return {"stationId": station_id, "delayMin": 0,
            "source": "SCHEDULE", "approximated": False,
            "note": "无实时晚点源，按计划时刻"}


# ---------------- BFF 门面 ----------------
class CRadarBFF:
    def __init__(self):
        self.limiter = RateLimiter()
        self.ticket_cb = CircuitBreaker(TICKET_CIRCUIT_THRESHOLD, TICKET_CIRCUIT_OPEN_SEC)
        self.gate_cb = CircuitBreaker(GATE_CIRCUIT_THRESHOLD, GATE_CIRCUIT_OPEN_SEC)

    def handle(self, path, params, ip="127.0.0.1"):
        """-> (http_status:int, body:dict)。params: dict。"""
        if not self.limiter.allow(ip):
            return 429, err(429, "RATE_LIMITED")
        if path.endswith("/cradar/timetable") or path.endswith("/cradar/timetable/"):
            return self._timetable(params)
        if path.endswith("/cradar/ticket") or path.endswith("/cradar/ticket/"):
            return self._ticket(params)
        if path.endswith("/cradar/gate") or path.endswith("/cradar/gate/"):
            return self._gate(params)
        return 404, err(404, "NOT_FOUND")

    # ---- 时刻表（本地方：读真实车次，无上游依赖） ----
    def _timetable(self, p):
        sid = p.get("stationId")
        if sid and sid not in STATION_IDS:
            return 400, err(400, "UNKNOWN_STATION")
        if not within_presale(p.get("date")):
            return 400, err(400, "BEYOND_PRESALE")
        try:
            dep_in_min = int(p["depInMin"]) if p.get("depInMin") is not None else None
        except (TypeError, ValueError):
            dep_in_min = None
        delay = _lookup_delay(sid, dep_in_min)
        # 该站真实最短乘车耗时（来自标杆车次）
        dur = next((s.get("duration_min") for s in STATIONS if s["stationId"] == sid), None)
        return 200, ok({"stationId": sid, "durationMin": dur, "delay": delay,
                        "origin": ORIGIN["stationId"]})

    # ---- 余票（上游代理 + 熔断） ----
    def _ticket(self, p):
        sid = p.get("stationId")
        if sid and sid not in STATION_IDS:
            return 400, err(400, "UNKNOWN_STATION")
        if not within_presale(p.get("date")):
            return 400, err(400, "BEYOND_PRESALE")
        if self.ticket_cb.is_open():
            return 503, err(503, "UPSTREAM_ERROR")   # 熔断打开→降级
        # 一期无 12306 授权：返回结构化占位（不伪造有票/无票真值）
        data = {"stationId": sid, "state": "UNKNOWN",
                "note": "余票需上游授权，前端请走手动刷新(DR-12)"}
        self.ticket_cb.record_success()
        return 200, ok(data)

    # ---- 检票口（上游代理 + 熔断） ----
    def _gate(self, p):
        sid = p.get("stationId")
        if sid and sid not in STATION_IDS:
            return 400, err(400, "UNKNOWN_STATION")
        if self.gate_cb.is_open():
            return 503, err(503, "UPSTREAM_ERROR")
        data = {"stationId": sid, "gate": None, "status": "UNKNOWN",
                "ttlSec": 1800, "note": "检票口需上游授权"}
        self.gate_cb.record_success()
        return 200, ok(data)


# 便于 server 复用
__all__ = ["CRadarBFF", "RateLimiter", "CircuitBreaker",
           "within_presale", "delay_applicable", "ok", "err",
           "PRESALE_DAYS", "DELAY_WINDOW_MIN"]
