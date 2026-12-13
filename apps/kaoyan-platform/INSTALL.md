# 研习室 · 本地试用
本机需 Docker Desktop 或 Docker Engine 和 Compose v2。首次运行需要联网获取镜像和 Python 依赖。在解压目录打开终端。

macOS / Linux 执行 `sh start.sh`。Windows PowerShell 首次执行以下命令。

```powershell
if (-not (Test-Path .env)) { "STUDY_PASSWORD=$([guid]::NewGuid().ToString('N'))" | Set-Content .env -Encoding ascii }
docker compose up -d --build
```

浏览器打开 http://127.0.0.1:8780 。停止用 `docker compose stop`，再次启动用 `docker compose start`。本机单人版，请勿同时启动多份同名项目，不要删除 .env 和 PostgreSQL 数据卷。重装或更新前先备份学习数据。服务默认仅限当前电脑。

九科原卷与配套详解来自 CHNragdoll/anki-pipeline 的公开发行文件。英语详解仅包括 2000、2001 年。支持逐页笔记、收藏和复习标记。SVG 仍能被另存或识别。浏览器需连接本地服务。此包仅供本地试用。

首页支持逐题练习、选择题判分、主观题自评及错题重练。点击「原卷阅读」可回到逐页版。答题记录保存在本机 PostgreSQL。部分英语题需要配合原卷，未提供完整听力音频及逐题详解。

## 本地资料书架
在项目根目录用安装了 PyMuPDF 的 Python 运行 `python3 tools/notes.py "2027考研政治-考点背诵版-Callout版.pdf" "高数基础篇.pdf"`，两个参数按顺序指向本地原件。政治仅保留封面、单独附加的考试大纲和目录索引。解压配套 Callout 版源码，安装 fonttools、lxml、XeLaTeX 和 dvisvgm，再运行 `python3 tools/note_flow.py /path/to/目录含notes.tex` 生成字形路径和段落。构建使用 macOS 符号字体。重新创建 web 容器即可加载目录。原 PDF 放在 books 之外。书架页码使用现有 PostgreSQL reading 表，按 notes-politics、notes-math 与 2027 版次区分，换版前需匹配页码或分配新版标识。
