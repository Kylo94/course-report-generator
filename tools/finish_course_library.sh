#!/usr/bin/env bash
# 收尾守护：等待全量抓取+提炼完成后，自动导入各方向课程库并重建对应模板。
# 与 build_all_course_library.sh 配合使用；本脚本只依赖磁盘上的 refined JSON。
set -u
cd "$(dirname "$0")/.."

LOG=/tmp/finish_library.log
BUILD_LOG=/tmp/build_all.log
echo "收尾守护启动 $(date '+%H:%M:%S')" > "$LOG"

# 等待 build_all 完成（最多等 4 小时，每 30 秒检查一次）
 waited=0
while ! grep -q "ALL_DONE" "$BUILD_LOG" 2>/dev/null; do
  if [ "$waited" -ge 14400 ]; then
    echo "超时：build_all 未在 4 小时内完成 $(date '+%H:%M:%S')" >> "$LOG"
    exit 1
  fi
  sleep 30
  waited=$((waited + 30))
done
echo "检测到全量抓取完成，开始导入+重建 $(date '+%H:%M:%S')" >> "$LOG"

# 已建立模板映射的方向（python 已完成，跳过）
SUBJECTS=("c++" "3D打印" "scratch" "单片机" "大颗粒" "小颗粒" "无人机" "智趣科创" "考级")

for subj in "${SUBJECTS[@]}"; do
  d="data/course_import/$subj/refined"
  n=$(ls "$d"/*.json 2>/dev/null | wc -l | tr -d ' ')
  if [ "$n" -eq 0 ]; then
    echo "跳过 $subj（无提炼数据）" >> "$LOG"
    continue
  fi
  echo "[$subj] 导入 $n 份 $(date '+%H:%M:%S')" >> "$LOG"
  uv run python tools/import_refined.py --subject "$subj" --clear >> "$LOG" 2>&1
  echo "[$subj] 重建模板 $(date '+%H:%M:%S')" >> "$LOG"
  uv run python tools/rebuild_templates_from_library.py --only "$subj" >> "$LOG" 2>&1
done

echo "全部导入+模板重建完成 $(date '+%H:%M:%S')" >> "$LOG"
