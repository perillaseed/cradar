# -*- coding: utf-8 -*-
"""BFF 三接口契约/频控/熔断/预售期/晚点窗口测试 (TASK-E01~E05, DR-29)"""
import os
import sys
import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.bff.cradar_bff import (CRadarBFF, RateLimiter, CircuitBreaker,
                                within_presale, delay_applicable, PRESALE_DAYS)

PASS = 0
FAIL = 0


def check(name, cond):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        print(f"  ✗ {name}")


def today():
    return datetime.datetime.now().strftime("%Y-%m-%d")


def future(days):
    return (datetime.datetime.now() + datetime.timedelta(days=days)).strftime("%Y-%m-%d")


bff = CRadarBFF()

print("== 契约：成功/错误形状 (DR-29) ==")
st, body = bff.handle("/cradar/timetable", {"stationId": "TJP", "date": today()}, ip="10.0.0.1")
check("timetable 200 形状 {code,data,error}", st == 200 and set(body) == {"code", "data", "error"} and body["code"] == 200)
check("timetable 带 durationMin/delay", body["data"]["durationMin"] is not None and "delay" in body["data"])
st, body = bff.handle("/cradar/nope", {}, ip="10.0.0.1")
check("未知路径 404 NOT_FOUND", st == 404 and body["error"] == "NOT_FOUND")
st, body = bff.handle("/cradar/ticket", {"stationId": "XX", "date": today()}, ip="10.0.0.1")
check("未知站 400 UNKNOWN_STATION", st == 400 and body["error"] == "UNKNOWN_STATION")

print("== 预售期校验 (DR-30) ==")
st, body = bff.handle("/cradar/ticket", {"stationId": "TJP", "date": future(PRESALE_DAYS + 5)}, ip="10.0.0.2")
check("超预售期 400 BEYOND_PRESALE", st == 400 and body["error"] == "BEYOND_PRESALE")
st, body = bff.handle("/cradar/ticket", {"stationId": "TJP", "date": future(3)}, ip="10.0.0.2")
check("预售期内 200", st == 200)
check("within_presale 过去日期 False", within_presale("2000-01-01") is False)
check("within_presale 空=True", within_presale(None) is True)

print("== 晚点窗口 (DR-27) ==")
check("delay_applicable 3h内 True", delay_applicable(100) is True)
check("delay_applicable 超3h False(近似)", delay_applicable(200) is False)
check("delay_applicable 已发 False", delay_applicable(-5) is False)
st, body = bff.handle("/cradar/timetable", {"stationId": "TJP", "date": today(), "depInMin": 200}, ip="10.0.0.3")
check("超3h晚点→PRECURSOR approximated", body["data"]["delay"]["source"] == "PRECURSOR" and body["data"]["delay"]["approximated"] is True)
st, body = bff.handle("/cradar/timetable", {"stationId": "TJP", "date": today(), "depInMin": 60}, ip="10.0.0.3")
check("3h内→SCHEDULE 不近似", body["data"]["delay"]["source"] == "SCHEDULE" and body["data"]["delay"]["approximated"] is False)

print("== 频控：单IP QPS (DR-29) ==")
rl = RateLimiter(ip_limit=3, global_limit=100)
res = [rl.allow("ipA") for _ in range(4)]
check("单IP 前3放行第4拒绝", res == [True, True, True, False])
check("不同IP不受影响", rl.allow("ipB") is True)

print("== 频控：全局 QPS ==")
rl2 = RateLimiter(ip_limit=100, global_limit=3)
r2 = [rl2.allow(f"ip{i}") for i in range(4)]
check("全局前3放行第4拒绝", r2 == [True, True, True, False])

print("== 熔断：余票连续失败→503 (DR-29) ==")
cb = CircuitBreaker(threshold=3, open_sec=30)
check("初始闭合", cb.is_open() is False)
cb.record_failure(); cb.record_failure()
check("未达阈值仍闭合", cb.is_open() is False)
cb.record_failure()
check("达阈值打开", cb.is_open() is True)
# 打开期间 ticket 返回 503
bff2 = CRadarBFF()
bff2.ticket_cb.fail = 999
bff2.ticket_cb.opened_at = __import__("time").time()  # 刚打开
st, body = bff2.handle("/cradar/ticket", {"stationId": "TJP", "date": today()}, ip="10.0.0.9")
check("熔断打开→503 UPSTREAM_ERROR", st == 503 and body["error"] == "UPSTREAM_ERROR")

print("== 熔断半开恢复 ==")
cb2 = CircuitBreaker(threshold=2, open_sec=1)
cb2.record_failure(); cb2.record_failure()
check("已打开", cb2.is_open(now=1000.0) is True)
cb2.opened_at = 0.0
check("超时后半开放行", cb2.is_open(now=1000.0) is False)

print("== 余票/检票口不伪造真值 ==")
st, body = bff.handle("/cradar/ticket", {"stationId": "TJP", "date": today()}, ip="10.0.0.5")
check("余票 state=UNKNOWN(不伪造)", body["data"]["state"] == "UNKNOWN")
st, body = bff.handle("/cradar/gate", {"stationId": "TJP"}, ip="10.0.0.5")
check("检票口 status=UNKNOWN(不伪造)", body["data"]["status"] == "UNKNOWN")

print(f"\nBFF: {PASS} passed, {FAIL} failed")


def test_bff_suite():
    """pytest 收集入口：直接跑一遍断言，失败则 assert。"""
    assert FAIL == 0, f"BFF 测试失败 {FAIL} 项"


if __name__ == "__main__":
    sys.exit(1 if FAIL else 0)
