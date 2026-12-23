# 车站 / 车次数据说明

- stations_all：12306 全量车站 2748 个（站名 + 电报码 + 拼音/首字母），搜索、查余票、查大屏覆盖全国。
- stations：其中 226 个主干枢纽带经纬度，雷达圈只渲染这些站；其余站可在搜索中选中，但无坐标时不进雷达圈。
- trains：26 趟图定标杆车次（本地计划时刻，非实时）。
- 全量车次：在本机运行 `python tools/fetch_full.py`（需能访问 GitHub Release），自动下载并合并到 trains，前端零改动。
- 更新车站：`python tools/build_offline_full.py`（依赖 tools/raw/station_name_full.txt、tools/coord_override.json）。
- 余票 / 检票口：手动跳转 12306 查询，不抓取、不代理。
