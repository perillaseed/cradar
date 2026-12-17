# 高铁雷达 CRadar — L0 零成本档实现（v1.6.9）

按《开发任务拆解清单 v1.6.8/v1.6.9》落地的一期可运行脚手架。

## 已完成（本轮）
- **TASK-B00** `src/core/cradar_time.py`：时间工具集（跨天折算 / 0 点边界 / 已发车严格判断）+ 单测
- **TASK-B01** `src/core/engine.py` + `cradar_geo.py` + `cradar_cluster.py`：
  - DR-13 最快到达（默认，含等待）/ 最短行程 双模式
  - DR-14 边界归桶（左开右闭，2h01m→3h）
  - DR-25 同城高铁直达、节点=高铁站、无接驳时长
  - DR-27 晚点 3h 窗口（超时/403/429 降级计划时刻，不阻塞）
  - DR-31 城市聚合（多站显城市+最短、单站显站名+时长）
  - 评审#6 凸包退化防御（桶内 <3 站退化为散点，不产非法 Polygon）
  - DR-16 雷达圈半径线性映射 + 同方位 ±3° 防重叠
- **TASK-A05** `src/data/cradar_pack.py`：pack 构建，头部 `schemaVersion` + SRI 哈希 + 增量合并版本守卫
- **TASK-C01/C03** `web/index.html` + `web/js/radarring.js`：雷达圈 Canvas 视图（背景铺满 + 正圆环 + 城市聚合 + 点击星状展开）、双模式开关、滑块实时摘要（DR-20）、预售期禁选（DR-30）
- **TASK-D01~D05** `web/sw/sw.js`：no-cache 语义、schemaVersion 隔离、可选更新（不强制 skipWaiting）、缓存清空重下提示（DR-26/28）

## 运行
```bash
pip install -r requirements.txt
python -m pytest tests/ -v
python -m src.data.cradar_pack cradar-pack.json   # 生成离线包
cd web && python -m http.server 8080              # 本地预览 index.html
```

## 未实现（后续任务）
TASK-A01~A04 真实数据抓取、BFF(E 组)、Playwright E2E(F 组)、CDN 上传(G 组)。
当前数据为最小可信集（`src/data/stations.py`），用于跑通算法与视图。

## 晚点叠加 (DR-27) — 本轮新增
- `src/core/cradar_delay.py`：3h 实时窗口(LIVE) / 超窗前站推算(PRECURSOR,近似) / 接口失败降级计划(SCHEDULE,degraded)。
- 已接入 `engine.compute`：晚点只推迟发车与到达，不改变乘车耗时；取不到晚点永不阻塞出结果。
- 前端 `web/js/radarring.js` `cradarDelayBadge()`：LIVE→"晚点X分"，PRECURSOR→"约晚X分·仅供参考"。
- 测试：`tests/test_cradar_delay.py`(9) + `tests/test_delay_badge.js`(7)。
