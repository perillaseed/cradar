# CRadar 部署到 GitHub + Pages 说明

两种部署方式，任选其一。**推荐方式一（一键脚本）**。

---

## 方式一：一键脚本 `deploy.sh`（填 token 跑一条命令）

### 1. 准备 token
打开 https://github.com/settings/personal-access-tokens/new
- Repository access → Only select repositories → 选 `cradar`
- Permissions → **Contents** = Read and write（推代码必需）
- Permissions → **Workflows** = Read and write（推 CI 工作流用；不填也能推代码，只是工作流要手动补）
- 生成后复制 `github_pat_` 开头的串

### 2. 填 token
编辑 `deploy.sh`，把第 21 行：
```
GH_TOKEN="在这里粘贴你的token"
```
引号里换成你的 token，保存。

### 3. 执行
```bash
cd cradar
bash deploy.sh
```

脚本会自动：配置 safe.directory → 合并分叉历史 → 推代码 → 尝试推工作流（权限不够会自动降级并给手动步骤）→ 清除明文 token → 打印开启 Pages 的图解。

### 4. 开启 Pages
脚本跑完会打印步骤。核心：**仓库 Settings → Pages → Source 选「GitHub Actions」**（不要选 Jekyll）。
部署好后访问：
- 雷达圈：https://perillaseed.github.io/cradar/index.html
- 走廊图：https://perillaseed.github.io/cradar/corridor.html

---

## 方式二：不使用 token（本机已登录 GitHub）

如果你本机装了 GitHub Desktop 或 `gh` CLI，不用碰 token：

```bash
# 用 gh 登录（浏览器授权，不用贴 token）
gh auth login

cd cradar
git remote add origin https://github.com/perillaseed/cradar.git
git push -u origin main --force
# 工作流若被挡，单独确认你有 workflow 权限后再推一次即可
```

或直接用 **GitHub Desktop**：Add 本地 cradar 目录 → Publish/ Push。

---

## 本地先跑起来看（部署前）

```bash
cd cradar
pip install -r requirements.txt
python3 -m pytest tests/ -q          # 61 项测试
cd web && python3 -m http.server 8080
# 浏览器开 http://localhost:8080/index.html  （SW/离线要 http，别用 file://）
```

---

## 为什么选 GitHub Actions 而不是 Jekyll

- Jekyll 会吞掉下划线开头目录（`_data/` 等）并用 Liquid 解析 `{{ }}`，和前端模板/SW scope 冲突。
- 本项目 `web/.nojekyll` 已存在，即使误用 branch 部署也会跳过 Jekyll。
- 选 Actions 走的是你仓库里的 `cradar-data-sync.yml`，纯静态部署 + 每日构建，最省心。

---

## 常见坑

| 现象 | 原因 / 处理 |
|---|---|
| push 提示 workflow 相关 403 | token 缺 workflows 权限，代码已推成功；工作流按脚本提示手动补 |
| Pages 打开 404 | 还没部署完（等 1~2 分钟）或 Source 选错，确认选的是 GitHub Actions |
| 页面能开但 SW/离线不生效 | 用 http 访问，别用 file:// 直接开 |
| dubious ownership 报错 | deploy.sh 已自动加 safe.directory，无需手动 |
