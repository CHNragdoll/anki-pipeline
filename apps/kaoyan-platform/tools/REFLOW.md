# 刷题 SVG 重排复检

在项目根目录运行。保留与现有题目 ID 对应的原始快照、同版本浏览器和 KaTeX。题目正文、公式以及代码的处理只在本机离线构建阶段进行。不要将原始快照、数据库或脚本依赖中的私有资料放入前端。

- 题面、选项、解析和材料按真实行框切分。普通文字可在字间或词间折行，中文句末标点跟随前字。
- 分式使用上下结构，保留单位、代码中的斜杠。分式、根号和矩阵内部不切。KaTeX 物理行之间的同一公式以标记 4 连接，能完整放下时为下一片预留空间。长式可在 KaTeX 允许的运算符处换行。
- 代码块保留缩进和独立横向滚动。题目和解析的放大视图保留原图。

已有 books/drill、layout.json、code408 和各科 flow 索引时，使用全新的临时目录生成像素检测数据。需本地 exam-library、Pygments、PyMuPDF、BeautifulSoup 和 Playwright。先完成构建再重启 web，避免使用不匹配的索引。

```sh
set -e
work=$(mktemp -d)
for s in math1 math2 math3 cs408; do
  python3 tools/stacked.py "$SNAPSHOT" "$s"
  python3 tools/formula_rows.py "$SNAPSHOT" "$s" "$work"
done
python3 tools/scan_ink.py "$work/base"
python3 tools/scan_ink.py "$work/stack" --stacked
python3 tools/find_tight_rows.py "$work"
for s in math1 math2 math3 cs408; do
  python3 tools/stacked.py "$SNAPSHOT" "$s" "$work/risk.json"
done
python3 tools/scan_ink.py "$work/spaced" --spaced
python3 tools/ink_bounds.py "$work/base" "$work/stack" "$work/spaced" "$work"/ky-formula-*.gz
(cd web && npm run build)
docker compose up -d --build --no-deps web
node tools/qa_layout.mjs 8780
python3 tools/qa_resize.py 8780 math1 math2 math3 cs408 politics english1 english2 management199 economics396
```

全量检查验证切片边界、宽高、几何重叠和内容覆盖，无法判断所有语义断点是否自然。人工抽看数学一 2026 第 1 题第二步，检查括号内没有从加号后拆开。交卷测试只在隔离测试库运行。

## 展开式公式与补充题面

在基础索引生成后运行下列步骤。数学和 408 的 KaTeX 公式使用 displaystyle，正文分子分母也保持展开，上下标跟随 TeX 的字号层级。199、396 沿用上游已描边的图形。英语写作题面、配图和图注从与原卷 SHA-256 一致的发行 PDF 读取，题目和材料关联取自只读题库快照。2026 年 408 使用结构化原卷和解答，基础索引纳入这一年后应取消同年补充，避免重复。

```sh
set -e
work=$(mktemp -d)
for s in math1 math2 math3 cs408; do
  python3 tools/stacked.py "$SNAPSHOT" "$s" --display
done
python3 tools/supplement.py cs408
python3 tools/supplement.py english "$PDF_DIR"
python3 tools/scan_ink.py "$work/display" --display
python3 tools/display_bounds.py "$work/display"
# 重建并启动测试服务后
node tools/qa_layout.mjs 18780
python3 tools/qa_display.py 18780 chromium
```

指数中的求和、连乘按展示样式上下排列，同时保留上标字号。增量更新三套数学时，对 math1、math2、math3 逐一执行 `python3 tools/stacked.py "$SNAPSHOT" "$s" --display --limits`，接着执行 `python3 tools/scan_ink.py "$work/limits" --limits` 和 `python3 tools/display_bounds.py "$work/limits" --limits`，整体发布 limits 目录和 limits-bounds.gz。全量重建时不要混用旧增量覆盖层。
