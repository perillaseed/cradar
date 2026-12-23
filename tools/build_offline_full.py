#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 12306 全量站库(station_name.js 解析结果) 与本地带坐标的主干站合并,
生成 web/data/cradar_offline.json:
  - stations: 带坐标的主干站(雷达圈渲染用)
  - stations_all: 全量站名+电报码+拼音(搜索/查票/大屏用,可选坐标)
  - alias: 站名/拼音首字母 -> 电报码
  - trains / seg_km: 保留原有(真实图定样本)
坐标来源: 现有 cradar_offline.json 的 142 个主干站; 其余站 lng/lat=null,
雷达圈只渲染有坐标的站, 搜索与查票覆盖全国全部站。
"""
import json, re, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "tools", "raw", "station_name_full.txt")
OUT = os.path.join(ROOT, "web", "data", "cradar_offline.json")

def parse_full_stations(path):
    raw = open(path, encoding="utf-8").read()
    # 格式: @拼音简写|站名|电报码|拼音全拼|首字母|编号
    rows = re.findall(r'@([a-z]+)\|([^|]+)\|([A-Z]+)\|([^|]*)\|([a-z]+)\|(\d+)', raw)
    out = {}
    for py0, name, code, pyfull, initial, idx in rows:
        name = name.replace(" ", "").strip()
        if not name or not code:
            continue
        # 电报码唯一; 同名不同码保留首个, 但记录别名
        if code not in out:
            out[code] = {"code": code, "name": name, "py": initial or py0,
                         "pyfull": pyfull, "lng": None, "lat": None, "lines": []}
    return out

def main():
    if not os.path.exists(RAW):
        print("!! 缺少", RAW, "先放全量站名文件"); sys.exit(1)
    full = parse_full_stations(RAW)
    # 现有带坐标主干站
    old = {}
    if os.path.exists(OUT):
        try:
            d = json.load(open(OUT, encoding="utf-8"))
            for s in d.get("stations", []):
                if s.get("lng") is not None:
                    old[s["code"]] = s
        except Exception as e:
            print("读取旧离线数据失败(忽略):", e)
    # 坐标覆盖表: code优先, 名称兜底
    ov = {}
    p = os.path.join(ROOT, "tools", "coord_override.json")
    if os.path.exists(p):
        j = json.load(open(p, encoding="utf-8"))
        for k, v in j.items():
            if isinstance(v, list) and len(v) == 2:
                ov[k] = v
    # 合并坐标
    merged = dict(full)
    for code, s in old.items():
        if code in merged:
            merged[code]["lng"] = s.get("lng")
            merged[code]["lat"] = s.get("lat")
            merged[code]["lines"] = s.get("lines", [])
    for _code, s in list(merged.items()):
        if s.get("lng") is not None:
            continue
        c = ov.get(s["code"]) or ov.get(s["name"])
        if c:
            s["lng"], s["lat"] = c[0], c[1]
        else:
            merged[code] = s
    # station_name.js 不含跨境站, 手工补
    for c,(nm,py,lo,la) in {'XJA':('香港西九龙','xjlk',114.168,22.304),'XIO':('香港红磡','hkhn',114.183,22.318)}.items():
        if c not in merged:
            merged[c]={'code':c,'name':nm,'py':py,'pyfull':'','lng':lo,'lat':la,'lines':['广深港']}
    stations_all=list(merged.values())
    # 同名同码去重(海口东/三亚/株洲南 等重复条目)
    seen=set(); uniq=[]
    for s0 in stations_all:
        k=(s0['name'],s0['code'])
        if k in seen: continue
        seen.add(k); uniq.append(s0)
    stations_all=uniq
    # 有坐标的(雷达圈用)
    withcoord = [s for s in stations_all if s.get("lng") is not None]
    # alias: 站名->code, 首字母->code(可能多站,取首个)
    alias = {}
    for s in stations_all:
        alias.setdefault(s["name"], s["code"])
        alias.setdefault(s["py"], s["code"])
        if s.get("pyfull"):
            alias.setdefault(s["pyfull"], s["code"])
    # 保留旧 trains / seg_km
    trains = seg_km = []
    note = ""
    if os.path.exists(OUT):
        try:
            d = json.load(open(OUT, encoding="utf-8"))
            trains = d.get("trains", [])
            seg_km = d.get("seg_km", [])
        except Exception:
            pass
    out = {
        "schemaVersion": "2.0.0",
        "updated": "2026-12-22",
        "note": "stations=带坐标主干站(雷达圈); stations_all=12306全量站名(搜索/查票); trains=图定样本(本地计划时刻); 全量车次用 tools/fetch_full.py 拉取合并",
        "stations": withcoord,
        "stations_all": stations_all,
        "alias": alias,
        "trains": trains,
        "seg_km": seg_km,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    sz = os.path.getsize(OUT)
    print(f"OK 全量站={len(stations_all)} 带坐标={len(withcoord)} alias={len(alias)} trains={len(trains)} seg={len(seg_km)} size={sz//1024}KB")

if __name__ == "__main__":
    main()
