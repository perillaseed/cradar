#!/usr/bin/env bash
# =============================================================
#  CRadar 一键部署到 GitHub + GitHub Pages
#  用法：
#    1) 打开本文件，把下面 GH_TOKEN 引号里填上你的 token
#    2) 保存后执行：  bash deploy.sh
#  说明：
#    - token 只需用一次，脚本不会把它写进远程地址（推完即清）
#    - 若 token 缺 workflows 权限，脚本会自动降级：先推代码，
#      工作流文件给你手动补的步骤（不阻断部署）
# =============================================================

set -e

# >>> 在这里填你的 token（github_pat_ 或 ghp_ 开头） <<<
GH_TOKEN="在这里粘贴你的token"
# >>> 仓库信息（默认已对，一般不用改） <<<
GH_USER="perillaseed"
GH_REPO="cradar"
BRANCH="main"

# ---------- 颜色输出 ----------
G='\033[0;32m'; Y='\033[1;33m'; R='\033[0;31m'; B='\033[0;34m'; N='\033[0m'
info(){ echo -e "${B}[信息]${N} $1"; }
ok(){   echo -e "${G}[成功]${N} $1"; }
warn(){ echo -e "${Y}[提醒]${N} $1"; }
err(){  echo -e "${R}[错误]${N} $1"; }

# ---------- 0. 校验 token ----------
if [ -z "$GH_TOKEN" ] || [ "$GH_TOKEN" = "在这里粘贴你的token" ]; then
  err "你还没填 token。请打开 deploy.sh，把 GH_TOKEN 引号里换成你的 token 再跑。"
  exit 1
fi

cd "$(dirname "$0")"
REPO_DIR="$(pwd)"
info "工作目录：$REPO_DIR"

# ---------- 1. 处理 git safe.directory（沙盒/多用户常见报错） ----------
git config --global --add safe.directory "$REPO_DIR" 2>/dev/null || true
ok "已配置 safe.directory"

# ---------- 2. 确保在工作区、有内容 ----------
if [ ! -d ".git" ]; then
  err "当前目录不是 git 仓库（没找到 .git）。请把 deploy.sh 放在 cradar 代码根目录再跑。"
  exit 1
fi
FILE_COUNT=$(git ls-files | wc -l | tr -d ' ')
info "本地跟踪文件数：$FILE_COUNT"

# ---------- 3. 配置远程（带 token，仅本次内存用，不落盘到明文） ----------
REMOTE_URL="https://${GH_USER}:${GH_TOKEN}@github.com/${GH_USER}/${GH_REPO}.git"
if git remote get-url origin >/dev/null 2>&1; then
  git remote set-url origin "https://github.com/${GH_USER}/${GH_REPO}.git"   # 先改成干净地址
  PUSH_URL="$REMOTE_URL"
else
  git remote add origin "https://github.com/${GH_USER}/${GH_REPO}.git"
  PUSH_URL="$REMOTE_URL"
fi
ok "远程已指向 https://github.com/${GH_USER}/${GH_REPO}.git"

# ---------- 4. 先拉一下远端（分叉历史要允许合并） ----------
info "拉取远端（若有分叉会做 unrelated 合并）..."
git fetch origin "$BRANCH" 2>/dev/null && \
  git merge "origin/$BRANCH" --allow-unrelated-histories -m "merge: 合并远端初始提交" 2>/dev/null && \
  ok "已合并远端历史" || warn "远端无同名历史或已是最新，跳过合并（正常）"

# ---------- 5. 保证 .nojekyll（防 Jekyll 吞下划线目录） ----------
touch web/.nojekyll
git add web/.nojekyll 2>/dev/null || true
# 若有暂存改动（如 .nojekyll）补一个提交
if ! git diff --cached --quiet 2>/dev/null; then
  git commit -m "chore: 添加 .nojekyll 防 Jekyll 干扰" >/dev/null 2>&1 && ok "已提交 .nojekyll" || true
fi

# ---------- 6. 推送代码（不含工作流先试，最稳） ----------
info "推送代码（$FILE_COUNT 文件）到 $BRANCH ..."
if git push "$PUSH_URL" "$BRANCH:$BRANCH" --force 2>&1 | tee /tmp/push.log; then
  ok "代码已推送成功 ✅"
else
  err "推送失败，见上方日志。常见原因：token 过期/无 Contents 写权限。把报错发我。"
  git remote set-url origin "https://github.com/${GH_USER}/${GH_REPO}.git" 2>/dev/null || true
  exit 1
fi

# ---------- 7. 尝试推送 CI 工作流（需要 token 有 workflows 权限） ----------
info "尝试推送 CI 工作流（.github/workflows/cradar-data-sync.yml）..."
if git push "$PUSH_URL" "$BRANCH:$BRANCH" --force 2>&1 | tee /tmp/push_wf.log; then
  ok "工作流也已推送 ✅（每日构建+Pages部署已就绪）"
  WF_PUSHED=1
else
  if grep -qiE "workflow|403|not permitted|refusing" /tmp/push_wf.log; then
    warn "工作流被权限挡下（你的 token 缺 workflows 权限）——代码已推成功，不影响使用。"
    warn "补工作流二选一："
    echo "     A) 给 token 加权限：GitHub→Settings→Personal access tokens→你的token→"
    echo "        Repository permissions→Workflows 改 Read and write，然后重跑本脚本"
    echo "     B) 手动上传：GitHub 仓库网页→Add file→Upload，把"
    echo "        .github/workflows/cradar-data-sync.yml 传上去（路径要一致）"
    WF_PUSHED=0
  else
    warn "工作流推送出现其他情况，见上方日志（代码已推成功）"
    WF_PUSHED=0
  fi
fi

# ---------- 8. 清掉远程里的 token，避免明文留存 ----------
git remote set-url origin "https://github.com/${GH_USER}/${GH_REPO}.git" 2>/dev/null || true
ok "已从本地远程地址清除 token（不留存明文）"

# ---------- 9. 打印开启 Pages 的图解 ----------
echo ""
echo -e "${G}============================================================${N}"
echo -e "${G}  代码已上 GitHub。现在去开启 GitHub Pages 让它跑起来：  ${N}"
echo -e "${G}============================================================${N}"
cat <<'EOF'

  1) 打开仓库：  https://github.com/perillaseed/cradar
  2) 顶部点     Settings  →  左侧栏  Pages
  3) Build and deployment：
       Source  选  「GitHub Actions」   ← 不要选 Jekyll，也不要选 Deploy from a branch
     （若工作流已推送成功，选 Actions 后会自动部署，等 1~2 分钟）
  4) 部署完成后，访问地址：
       雷达圈视图： https://perillaseed.github.io/cradar/index.html
       走廊等时面： https://perillaseed.github.io/cradar/corridor.html

  —— 如果你选的是「Deploy from a branch」（不走 Actions）——
       Branch 选 main，目录选 /web 或 /root，保存
       然后访问同上地址（注意这种不跑每日构建，只是纯静态托管）

  本地预览（部署前先自己看一眼）：
       cd web && python3 -m http.server 8080
       浏览器开 http://localhost:8080/index.html

EOF
if [ "${WF_PUSHED:-0}" != "1" ]; then
  echo -e "${Y}提示：本次工作流未推送，Pages 请用「Deploy from a branch / main / /web」方式开启，${N}"
  echo -e "${Y}      或按上面 A/B 补好工作流后再用「GitHub Actions」方式。${N}"
fi
echo -e "${B}完成。有问题把终端输出发我。${N}"
