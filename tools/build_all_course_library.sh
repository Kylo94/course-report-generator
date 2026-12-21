#!/usr/bin/env bash
# 全量建立课程库：依次抓取并 AI 提炼所有课程方向的 PPT 讲义。
# python 方向已单独处理，这里从 c++ 开始。
set -u
cd "$(dirname "$0")/.."

SUBJECTS=("c++" "3D打印" "scratch" "单片机" "大颗粒" "小颗粒" "无人机" "智趣科创" "考级" "节假日|假期班")

for subj in "${SUBJECTS[@]}"; do
  echo "===== CRAWL $subj $(date '+%H:%M:%S') ====="
  uv run python tools/build_course_library.py crawl --subject "$subj" --workers 2 --wait 3000
  echo "===== REFINE $subj $(date '+%H:%M:%S') ====="
  uv run python tools/build_course_library.py refine --subject "$subj" --workers 6
done
echo "ALL_DONE $(date '+%H:%M:%S')"
