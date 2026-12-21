#!/bin/sh
# CRadar v1.6.9 一期测试入口：Python 单测 + Node 行为/渲染/配置 + 真实浏览器 E2E
set -e
echo "== Python 算法/资产测试 =="
python3 -m pytest tests/ -q
echo ""
echo "== Node mock 适配器行为测试 =="
node tests/test_mock_adapter.js
echo ""
echo "== Node 雷达圈渲染冒烟 =="
node tests/test_radarring_render.js
echo ""
echo "== Node LOD/内存/抽稀测试 =="
node tests/test_lod_mem.js
echo ""
echo "== 配置一致性(DR-16/21/24: json==python==前端) =="
node tests/test_config_parity.js
echo ""
echo "== 离线瓦片清单(A04: 换算/预算/降级) =="
python3 -m pytest tests/test_tiles.py -q
node tests/test_tiles_render.js
echo ""
echo "== BFF 三接口契约/频控/熔断(E01~E05, DR-29) =="
python3 tests/test_bff.py
echo ""
echo "== 真实浏览器 E2E (Puppeteer, 需 http origin) =="
if [ "$CRADAR_SKIP_E2E" = "1" ]; then
  echo "CRADAR_SKIP_E2E=1，跳过浏览器 E2E"
else
  CD=$(pwd)
  (cd web && python3 -m http.server 8099) >/tmp/cradar_http.log 2>&1 & SRV=$!
  sleep 1.5
  cd "$CD" || exit 1
  node tests/e2e/cradar_browser_e2e.js || { kill $SRV 2>/dev/null; exit 1; }
  node tests/e2e/cradar_corridor_e2e.js || { kill $SRV 2>/dev/null; exit 1; }
  node tests/e2e/cradar_sw_e2e.js || { kill $SRV 2>/dev/null; exit 1; }
  kill $SRV 2>/dev/null
fi
echo ""
echo "全部通过。"
