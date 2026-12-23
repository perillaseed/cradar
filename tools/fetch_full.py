#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
在【你本机】(网络能访问 GitHub) 运行, 拉取全量车次时刻并合并进 cradar_offline.json。

数据来源: HerbertHe/cr-12306-train-info (每日 Release, 12306 车次信息)
  Release 页: https://github.com/HerbertHe/cr-12306-train-info/releases
  资产命名可能是 train_detail_{G,D,C}_YYYYMMDD.json (分类型) 或 train_detail_YYYYMMDD.json (全集),
  脚本两种都试。

⚠ 关键: 上游站点用的是 12306 原始字段(station_name 中文站名, 一般【没有】电报码),
   而本 App 的 trains.stops 需要电报码(code)。脚本会用离线站库的 站名->电报码 映射补齐;
   映射不到的站(小站/新增站)会跳过该 stop, 若一趟车有效站<2 则整趟丢弃。

用法:
  pip install requests
  python tools/fetch_full.py                 # 拉 G/D/C 高铁动车, 合并
  python tools/fetch_full.py --types G       # 只要 G
  python tools/fetch_full.py --date 20260617
  python tools/fetch_full.py --dump          # 只下载并打印真实结构(诊断用, 不合并)
"""
import json, os, sys, subprocess, argparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "web", "data", "cradar_offline.json")
REPO = "HerbertHe/cr-12306-train-info"

try:
    import requests
    _HAS_REQ = True
except Exception:
    _HAS_REQ = False


def _curl_bytes(url, timeout=300):
    try:
        p = subprocess.run(["curl", "-sL", "--max-time", str(timeout), url],
                           shell=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=timeout + 30)
        return p.stdout or b""
    except Exception as e:
        print("  ! curl 失败:", e)
        return b""


def http_get(url, timeout=180):
    if _HAS_REQ:
        try:
            r = requests.get(url, timeout=timeout, headers={"Accept": "application/vnd.github+json"})
            if r.status_code == 200:
                return r.text
            print(f"  ! HTTP {r.status_code} {url}")
        except Exception as e:
            print("  ! requests 失败, 退回 curl:", e)
    return _curl_bytes(url, timeout).decode("utf-8", "ignore")


# 国内常用来加速 GitHub Release 下载的镜像前缀(直连失败时依次尝试)
GH_MIRRORS = [
    "",                                            # 直连
    "https://ghfast.top/",                         # 镜像1
    "https://gh-proxy.com/",                       # 镜像2
    "https://ghproxy.net/",                        # 镜像3
    "https://mirror.ghproxy.com/",                 # 镜像4
]


def _looks_like_error(path):
    """文件是否是数据源的报错壳(而非车次数据)。"""
    try:
        d = json.load(open(path, encoding="utf-8"))
    except Exception:
        return True, "解析失败(非JSON或空)"
    if isinstance(d, dict):
        keys = set(d.keys())
        if {"status", "detail", "reason"} <= keys or "request_id" in keys:
            return True, f"status={d.get('status')} reason={d.get('reason')} detail={str(d.get('detail'))[:200]}"
    return False, ""


def download(url, dest):
    """依次尝试 直连 + 多个国内镜像, 任一成功即落盘。"""
    for m in GH_MIRRORS:
        full = m + url if m else url
        tag = m.rstrip("/").split("//")[-1] if m else "直连"
        if _HAS_REQ:
            try:
                with requests.get(full, stream=True, timeout=(15, 120)) as r:
                    if r.status_code != 200:
                        print(f"    · {tag}: HTTP {r.status_code}")
                        continue
                    with open(dest, "wb") as f:
                        for chunk in r.iter_content(chunk_size=1 << 16):
                            if chunk:
                                f.write(chunk)
                if os.path.exists(dest) and os.path.getsize(dest) > 1000:
                    print(f"    ✓ {tag} 下载成功 ({os.path.getsize(dest)//1024}KB)")
                    return True
            except Exception as e:
                print(f"    · {tag}: {type(e).__name__}")
        # curl 兜底(本轮)
        ok = _curl_bytes(full, 120)
        if len(ok) > 1000:
            with open(dest, "wb") as f:
                f.write(ok)
            print(f"    ✓ {tag}(curl) 下载成功 ({len(ok)//1024}KB)")
            return True
    return False


def latest_tag():
    for m in GH_MIRRORS:
        base = (m + f"https://api.github.com/repos/{REPO}/releases?per_page=1") if m \
            else f"https://api.github.com/repos/{REPO}/releases?per_page=1"
        try:
            txt = http_get(base) if not m else _curl_bytes(base, 30).decode("utf-8", "ignore")
            tag = json.loads(txt)[0]["tag_name"]
            if tag:
                return tag
        except Exception:
            continue
    return None


# ---------- 站名 -> 电报码 映射(用离线站库) ----------
def build_name2code():
    m = {}
    try:
        doc = json.load(open(OUT, encoding="utf-8"))
        for s in doc.get("stations", []):
            nm = (s.get("name") or "").strip()
            cd = (s.get("code") or "").strip()
            if nm and cd:
                m.setdefault(nm, cd)
        for nm, cd in (doc.get("alias") or {}).items():
            if nm and cd:
                m.setdefault(nm.strip(), cd.strip())
    except Exception as e:
        print("  ! 读离线站库失败:", e)
    return m


NAME2CODE = {}


def norm_time(t):
    """'08:13'/'0813'/'8:13' -> '0813'; 空/---- -> ''"""
    if not t or t in ("----", "----", "null"):
        return ""
    t = str(t).strip()
    if ":" in t:
        h, _, m = t.partition(":")
        try:
            return f"{int(h):02d}{int(m):02d}"
        except Exception:
            return ""
    d = "".join(ch for ch in t if ch.isdigit())
    return d.zfill(4) if d else ""


STOP_LIST_KEYS = ["stops", "stations", "list", "datas", "data",
                  "queryByTrainNoResult", "stationList", "stopList",
                  "detail", "train_detail"]


def extract_stops(detail):
    """从多种可能的字段里取出站点数组。"""
    if not isinstance(detail, dict):
        return []
    for k in STOP_LIST_KEYS:
        v = detail.get(k)
        if isinstance(v, list) and v:
            return v
        # 有的结构 detail['data']['list']
        if isinstance(v, dict):
            for k2 in STOP_LIST_KEYS:
                if isinstance(v.get(k2), list) and v[k2]:
                    return v[k2]
    return []


def stop_code(s):
    for k in ("station_code", "station_telecode", "telegraph_code", "code",
              "telegraph", "stationCode", "telecode"):
        v = s.get(k)
        if v and str(v).strip() and str(v).strip() not in ("----", "null"):
            return str(v).strip().upper()
    nm = (s.get("station_name") or s.get("name") or s.get("stationName") or "").strip()
    return NAME2CODE.get(nm, "")


def to_app_train(detail, fallback_no=None):
    raw_stops = extract_stops(detail)
    stops = []
    for s in raw_stops:
        if not isinstance(s, dict):
            continue
        code = stop_code(s)
        if not code:
            continue
        # 发车站用发车时间, 中间/到达站用到达时间(没有再用发车)
        t = norm_time(s.get("start_time") or s.get("depart_time") or s.get("departTime")
                      or s.get("time"))
        if not t:
            t = norm_time(s.get("arrive_time") or s.get("arriveTime"))
        stops.append({"code": code, "time": t})
    if len(stops) < 2:
        return None
    no = (detail.get("station_train_code") or detail.get("train_no") or
          detail.get("trainNo") or detail.get("name") or fallback_no or "")
    no = str(no).strip()
    if not no:
        return None
    return {"train_no": no, "from": stops[0]["code"], "to": stops[-1]["code"],
            "stops": stops, "model": detail.get("model", ""),
            "family": detail.get("family", "")}


def iter_train_objects(data):
    """把顶层各种结构摊平成 (可能的车次号key, 详情dict) 序列。"""
    if isinstance(data, list):
        for item in data:
            yield (None, item if isinstance(item, dict) else {})
        return
    if isinstance(data, dict):
        # 常见包裹: {data:[...]} / {list:[...]} / 12306壳 {detail/reason/request:[...]}
        for wrap in ("data", "list", "rows", "result",
                     "detail", "reason", "request", "source"):
            if isinstance(data.get(wrap), list):
                for item in data[wrap]:
                    yield (None, item if isinstance(item, dict) else {})
                return
            if isinstance(data.get(wrap), dict):
                yield from iter_train_objects(data[wrap])
                return
        # {车次号: 详情, ...} 字典形态
        yielded = 0
        for k, v in data.items():
            if isinstance(v, (dict, list)):
                yield (k, v)
                yielded += 1
        if yielded == 0:
            # 单个详情对象
            yield (None, data)


def _preview(v, n=200):
    try:
        s = json.dumps(v, ensure_ascii=False)
    except Exception:
        s = str(v)
    return s[:n] + ("…" if len(s) > n else "")


def _walk(obj, path, depth, maxdepth, hits):
    """递归找出所有 list 字段与一层嵌套结构, 帮定位车次数组。"""
    if depth > maxdepth:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else k
            if isinstance(v, list):
                hits.append((p, len(v), _preview(v[0] if v else None, 260)))
            elif isinstance(v, dict):
                print(f"  {'  '*depth}{p}: dict keys={list(v.keys())[:12]}")
                _walk(v, p, depth + 1, maxdepth, hits)
            else:
                print(f"  {'  '*depth}{p}: {type(v).__name__} = {_preview(v, 80)}")
    elif isinstance(obj, list):
        if obj and isinstance(obj[0], (dict, list)):
            _walk(obj[0], path + "[0]", depth + 1, maxdepth, hits)


def dump_structure(dest):
    """诊断: 遍历全部顶层字段并递归, 定位车次数组到底在哪。"""
    try:
        data = json.load(open(dest, encoding="utf-8"))
    except Exception as e:
        print("  解析失败:", e)
        return
    print(f"  顶层类型: {type(data).__name__}")
    hits = []
    if isinstance(data, dict):
        print(f"  顶层键({len(data)}): {list(data.keys())}")
        _walk(data, "", 0, 3, hits)
    elif isinstance(data, list):
        print(f"  数组长度: {len(data)}")
        hits.append(("<root>", len(data), _preview(data[0] if data else None, 300)))
    print("  ---- 发现的所有数组字段(车次列表大概率在其中) ----")
    if hits:
        for p, ln, sample in hits:
            print(f"   • {p}  (len={ln})")
            print(f"       首元素: {sample}")
    else:
        print("   (没有发现任何数组 —— 可能文件是错误信息/单条对象)")


def main():
    global NAME2CODE
    ap = argparse.ArgumentParser()
    ap.add_argument("--types", default="G,D,C")
    ap.add_argument("--date", default=None, help="YYYYMMDD, 默认取最新 Release")
    ap.add_argument("--dump", action="store_true", help="只下载并打印真实结构(诊断)")
    ap.add_argument("--local", default=None,
                    help="本地已下好的 json(或含多个 json 的目录), 只解析合并不联网。"
                         "例: python tools/fetch_full.py --local tools/raw")
    a = ap.parse_args()

    NAME2CODE = build_name2code()
    print(f"== 离线站库 站名->电报码 映射: {len(NAME2CODE)} 条")

    # ---- 本地模式: 不联网, 只解析手动下载的文件 ----
    if a.local:
        files = []
        if os.path.isdir(a.local):
            for fn in sorted(os.listdir(a.local)):
                if fn.endswith(".json"):
                    files.append(os.path.join(a.local, fn))
        else:
            files = [a.local]
        trains = []
        for path in files:
            is_err, why = _looks_like_error(path)
            if is_err:
                print(f"  {os.path.basename(path)}: 报错壳/无法解析 -> {why}")
                continue
            try:
                data = json.load(open(path, encoding="utf-8"))
            except Exception as e:
                print(f"  {os.path.basename(path)} 解析失败 {e}"); continue
            n = 0
            for key, obj in iter_train_objects(data):
                tr = to_app_train(obj, fallback_no=key if isinstance(key, str) else None)
                if tr and tr.get("train_no"):
                    trains.append(tr); n += 1
            print(f"  {os.path.basename(path)}: 合并 {n} 趟")
        if not trains:
            print("没有从本地文件解析到车次。"); sys.exit(1)
        doc = json.load(open(OUT, encoding="utf-8"))
        old = {t["train_no"]: t for t in doc.get("trains", []) if t.get("train_no")}
        for tr in trains:
            old[tr["train_no"]] = tr
        doc["trains"] = list(old.values())
        doc["trainsFull"] = True
        json.dump(doc, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        print(f"OK trains={len(doc['trains'])} -> {OUT}  ({os.path.getsize(OUT)//1024}KB)")
        return
    tag = a.date or latest_tag()
    if not tag:
        print("拿不到 Release tag, 用 --date 指定, 例如: python tools/fetch_full.py --date 20260617")
        sys.exit(1)
    date = tag.split("-")[-1] if "-" in tag else tag
    print(f"== 用数据日期 {date} (tag={tag})")

    raw = os.path.join(ROOT, "tools", "raw"); os.makedirs(raw, exist_ok=True)
    trains = []
    types = [t.strip().upper() for t in a.types.split(",") if t.strip()]
    # 候选文件名: 分类型优先, 再试全集
    for t in types:
        cands = [f"train_detail_{t}_{date}.json", f"train_detail_{date}.json"]
        got = False
        for fn in cands:
            dest = os.path.join(raw, fn)
            if not os.path.exists(dest):
                url = f"https://github.com/{REPO}/releases/download/data-{date}/{fn}"
                print(f"↓ {fn} ...")
                if not download(url, dest):
                    print(f"  {fn}: 所有镜像都拉不下来")
                    continue
            # 若下到的是数据源报错壳, 打印真实原因并当作失败
            is_err, why = _looks_like_error(dest)
            if is_err and not a.dump:
                print(f"  {fn}: 内容是报错而非车次 -> {why}")
                print(f"     (可删掉 tools/raw/{fn} 让它重下, 或用 --local 手动喂文件)")
                continue
            # 下载成功(或已存在)
            if a.dump:
                print(f"  [dump] {fn}:")
                dump_structure(dest)
                got = True
                continue
            try:
                data = json.load(open(dest, encoding="utf-8"))
            except Exception as e:
                print(f"  {fn} 解析失败 {e}"); continue
            n = 0
            for key, obj in iter_train_objects(data):
                tr = to_app_train(obj, fallback_no=key if isinstance(key, str) else None)
                if tr and tr.get("train_no"):
                    trains.append(tr); n += 1
            print(f"  {fn}: 合并 {n} 趟")
            got = True
            break  # 该类型已拿到(分类型或全集), 不再试下一个候选
        if not got and not a.dump:
            print(f"  {t}: 没下到可用文件")

    if a.dump:
        return
    if not trains:
        print("没有拉到车次。建议: python tools/fetch_full.py --dump  把打印的结构发我")
        sys.exit(1)
    doc = json.load(open(OUT, encoding="utf-8"))
    old = {t["train_no"]: t for t in doc.get("trains", []) if t.get("train_no")}
    for tr in trains:
        old[tr["train_no"]] = tr
    doc["trains"] = list(old.values())
    doc["trainsFull"] = True
    doc["trainsUpdated"] = date
    json.dump(doc, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"OK trains={len(doc['trains'])} -> {OUT}  ({os.path.getsize(OUT)//1024}KB)")
    print("推 docs/ 后 Ctrl+F5 即生效, 前端零改动。")


if __name__ == "__main__":
    main()
