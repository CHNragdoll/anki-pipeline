#!/usr/bin/env python3
"""Add the public exam download pages to the project-metrics Pages artifact."""
from html import escape
from html.parser import HTMLParser
from pathlib import Path
import json
import os
import re
import shutil
import sys
import xml.etree.ElementTree as ET

if __package__:
    from . import download_sources, interaction_catalog
    from .library.deck_directory import read_outlines, read_previews, render_directory, select_outline, trial_revision
    from .library.announcements import read_config, project
    from .project_download_slots import AUDITED_RELEASE, AUDITED_ZIP, asset_links, exam_download_table, readme_slots, slot_details
else:
    import download_sources, interaction_catalog
    from library.deck_directory import read_outlines, read_previews, render_directory, select_outline, trial_revision
    from library.announcements import read_config, project
    from project_download_slots import AUDITED_RELEASE, AUDITED_ZIP, asset_links, exam_download_table, readme_slots, slot_details

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://kaoyan.dad.ac.cn"
PAGES_MIRROR = "https://chnragdoll.github.io/anki-pipeline/"
REPO = "https://github.com/CHNragdoll/anki-pipeline"
RELEASES = f"{REPO}/releases"
DOWNLOAD_BADGES = "https://raw.githubusercontent.com/CHNragdoll/anki-pipeline/project-metrics"
WORKBOOK_FORMATS = (
    ("a4-adaptive", "A4 动态留白"),
    ("a4-2", "A4 每页最多两题"),
    ("a4-3", "A4 每页最多三题"),
    ("a5-1", "A5 横向一页一题"),
)
WORKBOOK_SUBJECTS = {
    301: ("math1", "math"), 302: ("math2", "math"), 303: ("math3", "math"),
    101: ("politics", "politics"), 408: ("cs408", "cs408"),
    199: ("management199", "management199"), 396: ("economics396", "economics396"),
}
WORKBOOK_NAMES = {
    301: "考研数学一历年真题做题本",
    302: "考研数学二历年真题做题本",
    303: "考研数学三历年真题做题本",
    101: "考研政治历年真题做题本",
    408: "考研408历年真题做题本（计算机）",
    199: "考研199管综历年真题做题本（管理类综合能力）",
    396: "考研396经综历年真题做题本（经济类综合能力）",
}
WORKBOOK_NOTE = (
    "初次下载可选 A4 动态留白版，紧凑版依据整本《真题与详解》分配作答空间。"
    "也可选择 A4 每页最多两题、最多三题，或 A5 横向一页一题。"
    "长题会减少同页题数或接续页。"
)
WORKBOOK_HELP = "199 和 396 写作沿用原尺寸作文格。打印时可选择对应纸型和 100% 实际大小。"
SITEMAP_NAMESPACE = "http://www.sitemaps.org/schemas/sitemap/0.9"

RELATED_EXAMS = {
    "math": f'数学 · <a href="{REPO}#math-downloads">历年真题 PDF 与 Anki</a>',
    "politics": f'政治 · <a href="{REPO}#考研历年真题-pdf-与-anki-下载">历年真题 PDF</a> · <a href="{REPO}#下载-anki-卡包">Anki 完整包</a>',
    "english": f'英语 · <a href="{REPO}#考研英语历年真题带答题卡pdf">英语一、英语二历年真题 PDF（带答题卡）</a>',
    "cs408": f'计算机 408 · <a href="{REPO}#考研历年真题-pdf-与-anki-下载">历年真题 PDF 与 Anki</a>',
    "management199": f'管综 · <a href="{REPO}#考研管综历年真题pdf-与-anki">历年真题 PDF 与 Anki</a>',
    "economics396": f'经综 · <a href="{REPO}#考研经综历年真题pdf-与-anki">历年真题 PDF 与 Anki</a>',
}


def related_resources(subject):
    exam_items = "\n".join(
        f"<li>{item}</li>" for key, item in RELATED_EXAMS.items() if key != subject
    )
    return f"""<section aria-labelledby="related-resources">
<h2 id="related-resources">更多考研资料</h2>
<ul>
{exam_items}
<li><a href="{REPO}#下载-anki-卡包">2028／2027／2026 红宝书 Anki</a></li>
<li><a href="{REPO}#下载-anki-卡包">刘晓艳考研英语词汇 Anki</a></li>
</ul>
</section>"""


PAGES = {
    "math": {
        "heading": "考研数学历年真题 PDF 下载（1987—2026）",
        "subtitle": "数学一、二、三",
        "eyebrow": "数学一 · 数学二 · 数学三",
        "intro": "收录数学一（301）、数学二（302）和数学三（303）历年真题。各科 PDF 合订本附 <strong>2027 考研数学考试大纲</strong>。",
        "subjects": (("数学一", 301), ("数学二", 302), ("数学三", 303)),
        "previews": {
            "math-covers-12.jpg": "数学一、数学二、数学三的 12 款 PDF 封面",
            "math-directory-syllabus.jpg": "可点击目录与 2027 考试大纲",
            "math-questions-figures.jpg": "真题试卷双页，含图形选项与矩阵",
            "math-answers-details.jpg": "答案速查与答案详解双页",
            "math-questions-solutions.jpg": "真题与详解双页，含解题步骤",
        },
    },
    "politics": {
        "heading": "考研政治历年真题 PDF 下载（2003—2026）",
        "subtitle": "思想政治理论 101",
        "eyebrow": "思想政治理论 · 101",
        "intro": "收录 2003—2026 年思想政治理论历年真题，提供四版 PDF、Anki 完整包及独立的 <strong>2027 考研政治考试大纲</strong>。2026-12-03 更新。政治四版 PDF 已同步 Issue #98 勘误及补充解析。<a href='https://github.com/CHNragdoll/anki-pipeline/releases/download/politics-exams/SHA256SUMS-PDF-101-20261203.txt'>PDF 校验清单</a>。",
        "subjects": (("思想政治理论", 101),),
        "previews": {
            "covers.png": "考研政治四款 PDF 封面",
            "politics-directory-syllabus.jpg": "合并版目录与 2027 考研政治考试大纲",
            "politics-questions.jpg": "2026 年真题试卷双页，展示单项选择题",
            "politics-answers-details.jpg": "2026 年答案速查与答案详解双页",
            "politics-questions-solutions.jpg": "2026 年真题与详解双页，展示材料分析题",
        },
    },
    "cs408": {
        "heading": "考研 408 历年真题 PDF 下载（2009—2027）",
        "subtitle": "计算机学科专业基础综合",
        "eyebrow": "计算机学科专业基础综合 · 408",
        "intro": "<a href='../resources/annual2027.cs408/'>2027 年单年 ZIP（回忆整理版）</a>。合订本收录 2009—2026 年考研 408 真题，提供四版 PDF、Anki 完整包及独立的 <strong>2027 考试大纲</strong>。2026 年试题为公开回忆整理版。",
        "subjects": (("计算机学科专业基础", 408),),
        "previews": {
            "cs408-covers.jpg": "考研 408 四款 PDF 封面",
            "cs408-questions-spread.jpg": "2026 年真题试卷双页，含数据通路配图",
            "cs408-solutions-spread.jpg": "2026 年真题与详解双页",
        },
    },
    "english": {
        "heading": "考研英语历年真题（带答题卡）PDF 下载（2000—2026）",
        "subtitle": "英语一、英语二",
        "eyebrow": "英语一 · 英语二",
        "intro": "收录 2010—2026 年英语一（201）、英语二（204）历年真题，附 2000—2009 年统考英语，提供真题试卷（带答题卡）、答案速查及两份独立的 <strong>2027 考试大纲</strong>。答案详解合订本现收录 <strong>2000—2001 年</strong>的分科前统考卷，英语一、英语二各 354 页。",
        "subjects": (("英语一", 201), ("英语二", 204)),
        "previews": {
            "english-details-covers.jpg": "英语一与英语二答案详解封面",
            "english-details-preface.jpg": "序言中的读法与词卡示例",
            "english-details-navigation.jpg": "配套下载与可点击目录",
            "english-details-cloze.jpg": "完形填空原文、译文、词义高亮与考频",
            "english-details-vocabulary.jpg": "真题例句、词形与词源树、近义词与反义词",
            "english-details-questions.jpg": "选项释义、原文定位、完整解析和错项辨析",
            "english-details-reading.jpg": "阅读总体分析、背景词汇与双栏原译文",
            "english-details-syntax.jpg": "难句分析与矢量句法结构图",
            "english-details-supplement.jpg": "语篇分析、错项辨析与考点补充",
            "english-details-translation.jpg": "英译汉原文、参考译文和段落解析",
            "english-details-translation-notes.jpg": "英译汉逐题拆解与译法",
            "english-details-writing.jpg": "作文题目重绘插图、审题和范文",
            "english-details-writing-notes.jpg": "作文参考结构、写作方法与点评",
            "english-covers-4.jpg": "英语一、英语二的四款 PDF 封面",
            "english-directory-syllabus.jpg": "英语一目录与 2027 考试大纲双页预览",
            "english-questions-spread.jpg": "2026 年英语二完形填空正文与选项双页预览",
            "english-answers-spread.jpg": "2026 年英语一与英语二答案速查双页预览",
            "english1-translation-answer-sheet.jpg": "2026 年英语一翻译题双页预览（带答题卡）",
            "english2-writing-answer-sheet.jpg": "2026 年英语二写作题双页预览（带答题卡）",
        },
        "note": (
            "真题试卷适合整卷练习，答案速查按题号以表格列出客观题选项。答案详解首批收录 2000 年公共统考卷，两册分开下载，逐年核查更新至最新年份。<br>"
            f' <a href="{REPO}/discussions/101">答案详解上线公告与双页图</a><br>'
            "<strong>2026-12-03 勘误更新</strong> · 英语一、英语二带答题卡试卷已修复 5 套试卷中的 6 处跨页断句，包括 2011 年英语一 Text 3 的 Toyota Motor。"
            f' <a href="{REPO}/discussions/92">更新公告</a>'
        ),
        "preview_note": "点击查看答案详解的封面、词汇、句法、试题、英译汉和写作双页实图，也可查看带答题卡的真题预览。",
    },
    "management199": {
        "heading": "考研管综历年真题 PDF 下载（2010—2026）",
        "subtitle": "管理类综合能力",
        "eyebrow": "管理类综合能力 · 199",
        "intro": "收录 2010—2026 年管理类综合能力历年真题，提供四版 PDF、独立的 <strong>2027 考试大纲</strong>和 Anki 卡包。2026-11-15 校订。管综 PDF 恢复多年份错位题目的原卷顺序，同步对应答案和解析，并校正公式与选项。<a href='https://github.com/CHNragdoll/anki-pipeline/releases/download/management199-exams/SHA256SUMS-PDF-199-20261115.txt'>PDF 校验清单</a>。",
        "subjects": (("管理类综合能力", 199),),
        "previews": {
            "covers.jpg": "管综四版 PDF 封面",
            "questions-spread.jpg": "2026 年真题试卷双页",
            "solutions-spread.jpg": "2026 年真题与详解双页",
        },
    },
    "economics396": {
        "heading": "考研经综历年真题 PDF 下载（2011—2027）",
        "subtitle": "经济类综合能力",
        "eyebrow": "经济类综合能力 · 396",
        "intro": "<a href='../resources/annual2027.economics396/'>2027 年单年 ZIP（回忆整理版，缺第 54、55 题）</a>。合订本收录 2011—2026 年经济类综合能力历年真题，提供四版 PDF、独立的 <strong>2027 考试大纲</strong>和 Anki 卡包。<strong>四版 PDF 和 Anki 卡包已补齐 2026 年卷第 42–44 题，详解版和卡包提供解题步骤。</strong>2026-11-15 修复 396 旧版答题卡及真题试卷内嵌答题卡的纸边黑线。2026-11-15 校订。经综 PDF 恢复经核对的题干、选项和写作材料，保留 2026 年第 42–44 题及详解。<a href='https://github.com/CHNragdoll/anki-pipeline/releases/download/economics396-exams/SHA256SUMS-PDF-396-20261115.txt'>上一版 PDF 校验清单</a>。2024 年第 52 题 C 项已更正为东线，真题试卷、真题与详解和 Anki 卡包已同步。<a href='https://github.com/CHNragdoll/anki-pipeline/issues/57'>勘误记录</a> · <a href='https://github.com/CHNragdoll/anki-pipeline/releases/download/economics396-exams/economics396-verification-20261115-issue57.json'>核验记录</a>。2025 年第 39、40、44 题在三份含答案 PDF 和 Anki 卡包中采用启航参考答案 E、B、C。<a href='https://github.com/CHNragdoll/anki-pipeline/issues/59'>勘误记录</a> · <a href='https://github.com/CHNragdoll/anki-pipeline/releases/download/economics396-exams/SHA256SUMS-PDF-396-20261116.txt'>最新 PDF 校验清单</a>。",
        "subjects": (("经济类综合能力", 396),),
        "previews": {
            "covers.jpg": "经综四版 PDF 封面",
            "questions-spread.jpg": "2026 年真题试卷双页",
            "solutions-spread.jpg": "2026 年真题与详解双页",
            "answer-card-spread.jpg": "2026 年答题卡双页",
        },
    },
}


def download_cell(label, url, *, show_badge=False, width=1):
    title = escape(label)
    if show_badge:
        badge = f"{DOWNLOAD_BADGES}/{Path(url).stem}-downloads.svg"
        title += f'<img class="download-badge" src="{escape(badge)}" alt="下载量">'
    span = ' colspan="2"' if width == 2 else ""
    return f'<td{span}><a href="{escape(url)}">{title}</a></td>'


def download_rows(readme, subject):
    table = {name: cells for name, _, cells in exam_download_table(readme)}
    download = f"{RELEASES}/download/{subject}-exams/"
    for name, number in PAGES[subject]["subjects"]:
        cells = table[f"{name} · {number}"]
        links = []
        index = 0
        for width, cell in cells:
            if cell == "/":
                links.append("<td>/</td>")
            else:
                match = re.match(r'<a href="(' + re.escape(download) + r'[\w.-]+)">([^<]+)</a>', cell)
                if not match or not match[1].endswith(".pdf" if index < 5 else ".apkg"):
                    raise ValueError(f"Invalid {name} download in column {index+1}")
                show_badge = width == 2 or index == 4 or (subject == "politics" and index < 4)
                links.append(download_cell(match[2], match[1], show_badge=show_badge, width=width))
            index += width
        yield f'<tr><th scope="row">{name}<small>{number}</small></th>{"".join(links)}</tr>'


def read_workbooks(readme):
    """Read the public workbook table from the same source as the main downloads."""
    section = readme.split("#### 做题本专项 PDF 下载\n", 1)[1]
    section = section.split("\n#### ", 1)[0]
    books = {}
    captions = json.loads((ROOT / "assets/workbook-pdf/captions.json").read_text())
    for line in section.splitlines():
        if not line.startswith("| ") or line.startswith("| 科目 ") or line.startswith("| ---"):
            continue
        name, *cells = (cell.strip() for cell in line.strip("|").split("|"))
        number = int(name.rsplit(" · ", 1)[1])
        key, subject = WORKBOOK_SUBJECTS[number]
        if len(cells) != len(WORKBOOK_FORMATS) or number in books:
            raise ValueError(f"Invalid workbook row for {name}")
        formats = []
        for cell, (variant, title) in zip(cells, WORKBOOK_FORMATS, strict=True):
            url_prefix = f"{RELEASES}/download/{subject}-exams/{key}-practice-workbook-{variant}-"
            match = re.fullmatch(r"\[([^\]]+)\]\((" + re.escape(url_prefix) + r"\d{8}(?:-r\d+)?\.pdf)\)", cell.split("<br/>", 1)[0])
            if not match:
                raise ValueError(f"Invalid {variant} workbook download for {name}")
            label, url = match.groups()
            filename = f"{key}-{variant}-spread.webp"
            formats.append((title, label, url, filename, captions[filename]))
        books[number] = (name, formats)
    if set(books) != set(WORKBOOK_SUBJECTS):
        raise ValueError("Missing workbook rows")
    return books


def workbook_section(books, numbers, preview_root):
    tables = []
    previews = []
    for number in numbers:
        name, formats = books[number]
        cols = []
        figures = []
        for title, label, url, filename, description in formats:
            href = f"{preview_root}{filename}"
            caption = f"{name} · {title} · {description}"
            cols.append(download_cell(label, url, show_badge=True))
            figures.append(
                f'<figure><a href="{escape(href)}"><img src="{escape(href)}" '
                f'alt="{escape(caption)}" loading="lazy"></a>'
                f'<figcaption>{escape(title)} · {escape(description)}</figcaption></figure>'
            )
        subject_key, _ = WORKBOOK_SUBJECTS[number]
        tables.append(f'<tr id="workbook-{subject_key}"><th scope="row">{escape(name)}</th>{"".join(cols)}</tr>')
        previews.append(
            f'<details{"" if len(numbers)>1 else " open"}><summary>{escape(name)}双页实图</summary>'
            f'<div class="gallery workbook-gallery">{"".join(figures)}</div></details>'
        )
    cols = "".join(f'<th scope="col">{escape(title)}</th>' for _, title in WORKBOOK_FORMATS)
    subject_links = "、".join(
        f'<a href="#workbook-{WORKBOOK_SUBJECTS[number][0]}">{escape(WORKBOOK_NAMES[number])}</a>'
        for number in numbers
    )
    return f"""<section aria-labelledby="workbook-downloads">
<h2 id="workbook-downloads">做题本专项 PDF 下载</h2>
<p>在下表下载{subject_links}。</p>
<p>{WORKBOOK_NOTE}</p>
<div class="table-scroll" role="region" aria-label="做题本版式下载表，可横向滚动" tabindex="0"><table>
<thead><tr><th scope="col">科目</th>{cols}</tr></thead>
<tbody>{''.join(tables)}</tbody></table></div>
<p class="note">{WORKBOOK_HELP}</p>
{''.join(previews)}
</section>"""


def render_workbook_hub(output, books, template):
    page = output / "workbooks"
    image_dir = page / "previews"
    image_dir.mkdir(parents=True, exist_ok=True)
    for _, formats in books.values():
        for _, _, _, filename, _ in formats:
            shutil.copyfile(ROOT / "assets/workbook-pdf" / filename, image_dir / filename)
    template = re.sub(r'<section aria-labelledby="downloads">.*?</section>', "", template, count=1, flags=re.S)
    template = re.sub(r'<section aria-labelledby="previews">.*?</section>', "", template, count=1, flags=re.S)
    replacements = {
        "TITLE": "考研历年真题做题本 PDF 下载｜七科四种版式",
        "DESCRIPTION": "下载考研数学一、数学二、数学三、政治、计算机408、199管综和396经综历年真题做题本 PDF。每科提供四种版式与双页实图。",
        "CANONICAL": f"{SITE}/workbooks/",
        "HEADING": "考研历年真题做题本",
        "EYEBROW": "数学一、二、三 · 政治 · 408 · 199 · 396",
        "INTRO": "按科目和纸型选择做题本，下载后可直接打印或在 PDF 阅读器中练习。",
        "RELEASE": f"{REPO}#workbook-downloads",
        "WORKBOOKS": workbook_section(books, tuple(books), "previews/"),
        "RELATED_RESOURCES": related_resources("workbooks"),
        "WORKBOOK_LINK": '<p><a href="../english/#hand-translation">下载英语一、英语二手译本</a></p>',
    }
    (page / "index.html").write_text(
        re.sub(r"__([A-Z_]+)__", lambda match: replacements[match[1]], template)
    )


def render_answer_sheets(output, readme, template):
    heading = "考研初试答题卡 PDF 下载"
    section = readme.split(f"#### {heading}\n", 1)[1]
    rows = []
    download = re.escape(f"{RELEASES}/download/answer-sheets/")
    for line in section.splitlines():
        if not line.startswith("|"):
            if rows:
                break
            continue
        if not line.startswith("| ") or line.startswith("| 科目 "):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) != 3:
            raise ValueError("Each answer-sheet row must contain two versions")
        links = []
        for cell in cells[1:]:
            if cell == "/":
                links.append("<td>/</td>")
                continue
            match = re.match(r"\[([^\]]+)\]\((" + download + r"[\w.-]+\.pdf)\)", cell)
            if not match:
                raise ValueError(f"Invalid answer-sheet download for {cells[0]}")
            links.append(f'<td><a href="{escape(match[2])}">{escape(match[1])}</a></td>')
        rows.append(f'<tr><th scope="row">{escape(cells[0])}</th>{"".join(links)}</tr>')
    if not rows:
        raise ValueError("Missing answer-sheet downloads")
    intro = "按科目提供旧版和新版矢量答题卡，支持打印，已加密并嵌入隐水印。"
    replacements = {
        "TITLE": heading,
        "DESCRIPTION": intro,
        "CANONICAL": f"{SITE}/answer-sheets/",
        "HEADING": heading,
        "EYEBROW": "旧版 · 新版",
        "INTRO": intro,
        "RELEASE": f"{RELEASES}/tag/answer-sheets",
        "DOWNLOAD_ROWS": "\n".join(rows),
        "RELATED_RESOURCES": related_resources("answer-sheets"),
        "WORKBOOKS": "",
        "WORKBOOK_LINK": "",
        "DOWNLOAD_NOTE": "396、311、333 和 306 的新版文字均为纯矢量路径。斜线表示该版本暂无对应文件。2026-11-15 修复 396 旧版答题卡及真题试卷内嵌答题卡的纸边黑线。",
        "EXTRA": "",
    }
    template = template.replace("PDF 与 Anki 下载</h2>", "答题卡 PDF 下载</h2>")
    template = re.sub(
        r"<thead>.*?</thead>",
        '<thead><tr><th scope="col">科目</th><th scope="col">旧版矢量 PDF</th>'
        '<th scope="col">新版矢量 PDF</th></tr></thead>',
        template,
        count=1,
    )
    template = re.sub(r'<section aria-labelledby="previews">.*?</section>', "", template, count=1, flags=re.S)
    page = output / "answer-sheets"
    page.mkdir(parents=True, exist_ok=True)
    (page / "index.html").write_text(
        re.sub(r"__([A-Z_]+)__", lambda match: replacements[match[1]], template)
    )


def source_tracking_flag():
    return 'data-source-tracking="1" ' if os.getenv("DOWNLOAD_ATTRIBUTION_ENABLED") == "1" else ""


def analytics_disclosure(measurement_id):
    channel = ('<p class="note" id="download-source-controls">下载按钮默认向本站匿名计数：仅保留时间、入口、公开页面路径、文件和次数，不保存 IP、Cookie 或身份，不发送给 Google。'
               '按请求计数，不表示传输完成。<label><input type="checkbox" id="download-source-allowed"> 允许匿名下载入口计数</label> '
               '<span id="download-source-state" role="status">未启用脚本时使用原始直链</span> · '
               '<a href="https://github.com/CHNragdoll/anki-pipeline/blob/main/docs/DIRECT_DOWNLOADS.md">所有文件的原始直链（不计入口）</a></p>'
               if source_tracking_flag() else '')
    if not measurement_id:
        return channel + '<input type="checkbox" hidden id="download-analytics-enabled">'
    return channel + (
        '<p class="note" id="download-analytics-controls">'
        '本站使用 Google Analytics 了解浏览、来源与资料下载点击。'
        '在允许的地区可默认向 Google 发送不读写分析 Cookie 的有限测量；'
        '其他地区及未知地区默认关闭。分析 Cookie 只在主动同意后使用，'
        '广告相关统计始终关闭。关闭统计不影响下载。'
        '<span id="download-analytics-state" role="status" aria-live="polite">当前：GA4 已关闭</span>。'
        '<label><input type="checkbox" id="download-analytics-enabled"> 允许分析 Cookie</label> '
        '<button type="button" id="download-analytics-limited">仅允许无 Cookie 统计</button> '
        '<button type="button" id="download-analytics-reject">关闭所有 GA4 统计</button> '
        '<a href="https://policies.google.com/technologies/partner-sites">Google 如何处理数据</a></p>'
    )


def analytics_notice():
    return (
        '<p class="note" id="download-analytics-notice" hidden>'
        '本站当前使用 Google Analytics 无 Cookie 有限测量（数据发往 Google）。'
        '<button type="button" id="download-analytics-reject-top">关闭统计</button> '
        '<a href="#download-analytics-controls">统计详情与设置</a></p>'
    )


def insert_analytics_notice(html):
    # The independent source disclosure, preference and direct links live in the
    # existing footer. Do not add a second banner above the page navigation.
    return re.sub(r"<body(?:\s[^>]*)?>", lambda match: match[0] + analytics_notice(), html, count=1)


def instrument_downloads(output, readme, measurement_id):
    tracking = bool(measurement_id or source_tracking_flag())
    if measurement_id and not re.fullmatch(r"G-[A-Z0-9]+", measurement_id):
        raise ValueError("Invalid GA4 measurement ID")
    slots = readme_slots(readme)
    if tracking:
        shutil.copyfile(ROOT / "scripts/exam_download_analytics.js", output / "download-analytics.js")

    def tag_link(match):
        link, = asset_links(match[2]) or (None,)
        slot = slots.get(link)
        if not slot:
            return match[0]
        marker = f' data-interaction-download="{escape(slot)}"'
        return match[0] + (f' data-download-slot="{escape(slot)}"' if tracking else "") + marker

    flag = source_tracking_flag()
    script = f'<script {flag}defer src="../download-analytics.js?v=6" data-measurement-id="{measurement_id}"></script>'
    disclosure = analytics_disclosure(measurement_id)
    for subject in (*PAGES, "answer-sheets", "workbooks"):
        page = output / subject / "index.html"
        html = re.sub(r"""<a href=(["'])([^"']+)\1""", tag_link, page.read_text())
        interaction_ui = '<link rel="stylesheet" href="../library/interactions.css?v=7"><script defer src="../library/interactions.js?v=6"></script>'
        html = html.replace("</head>", interaction_ui + "\n</head>", 1)
        if tracking:
            html = html.replace("</head>", script + "\n</head>", 1)
            html = insert_analytics_notice(html.replace("</footer>", disclosure + "</footer>", 1))
        page.write_text(html)


class SitemapPageMetadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonicals = []
        self.noindex = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "link" and "canonical" in (attrs.get("rel") or "").lower().split():
            self.canonicals.append(attrs.get("href"))
        if tag == "meta" and (attrs.get("name") or "").lower() in {"robots", "googlebot"}:
            directives = re.split(r"[,\s]+", (attrs.get("content") or "").lower())
            self.noindex |= "noindex" in directives or "none" in directives


def render_sitemaps(output, library_routes):
    urls = []
    for route in ("", *PAGES, "answer-sheets", "workbooks", *library_routes):
        page = output / route / "index.html"
        expected = f"{SITE}/{route}/" if route else SITE + "/"
        metadata = SitemapPageMetadata()
        metadata.feed(page.read_text(encoding="utf-8"))
        metadata.close()
        if metadata.canonicals != [expected] or metadata.noindex:
            raise ValueError(f"{route}/ needs one indexable self-canonical URL: {expected}")
        urls.append(expected)

    urlset = ET.Element("urlset", xmlns=SITEMAP_NAMESPACE)
    for url in urls:
        ET.SubElement(ET.SubElement(urlset, "url"), "loc").text = url
    ET.indent(urlset, space="  ")
    xml = ET.tostring(urlset, encoding="utf-8", xml_declaration=True)
    (output / "sitemap.xml").write_bytes(xml + b"\n")
    (output / "sitemap.txt").write_text("\n".join(urls) + "\n", encoding="utf-8")


def english_hand_translation_preview(page):
    previews = {
        "cover-toc": "英语一手译本封面与双栏目录第一页",
        "spread": "左为 2025 年 Text 1 逐句手译，右为 2026 年 Text 2 真题与复盘",
    }
    figures = []
    for kind, caption in previews.items():
        filename = f"english-hand-translation-{kind}.jpg"
        shutil.copyfile(ROOT / "assets/english-pdf" / filename, page / filename)
        figures.append(
            f'<figure><a href="{filename}"><img src="{filename}" alt="{caption}" loading="lazy"></a>'
            f'<figcaption>{caption}</figcaption></figure>'
        )
    return (
        '<section aria-labelledby="hand-translation">'
        '<h2 id="hand-translation">考研英语手译本</h2>'
        '<p>两册均为 A4 打印版，含逐句手译、真题复盘和英译汉。'
        '<a href="#downloads">下载英语一或英语二 PDF</a>。</p>'
        f'<div class="gallery workbook-gallery">{"".join(figures)}</div></section>'
    )


def audited_download_link():
    url = f"{RELEASES}/download/{AUDITED_RELEASE}/{AUDITED_ZIP}"
    badge = f"{DOWNLOAD_BADGES}/{Path(AUDITED_ZIP).stem}-downloads.svg"
    return (
        f'<p><a href="{url}">下载首轮核查版 PDF ZIP</a> '
        f'<a href="{url}"><img class="download-badge" src="{badge}" alt="下载量"></a> · '
        f'<a href="{RELEASES}/tag/{AUDITED_RELEASE}">查看 Release</a></p>'
    )


# In display order. The homepage uses the first four cards only.
FEATURED = (
    ("catalog/annual2027/", "年度真题", "2027 考研真题", "数政英 · 199 · 408 · 396", "library/math-politics-english.png"),
    ("catalog/notes/", "政治备考", "政治背诵笔记", "2027 版 · 715 页", "library/politics-study-notes-2027-cover-toc.jpg"),
    ("catalog/translation/", "英语专项", "英语手译本", "英语一、二 · A4 打印", "english/english-hand-translation-cover-toc.jpg"),
    ("resources/redbook2028.anki/", "英语词汇", "2028 红宝书 Anki", "6,593 词 · 正序与乱序", None),
)


def featured_cards(prefix, cards):
    deck = (ROOT / "scripts/library/deck.svg").read_text()
    links = []
    for route, category, title, caption, cover in cards:
        css = '' if cover else ' class="deck-row"'
        image = f'<img src="{prefix}{escape(cover)}" alt="">' if cover else f'<span class="deck-icon">{deck}</span>'
        action = '查看下载' if cover else '试学与下载'
        links.append(f'<a href="{prefix}{escape(route)}"{css}><span><small>{escape(category)}</small>'
                     f'<b>{escape(title)}</b>{escape(caption)}<i>{action} →</i></span>{image}</a>')
    return '<div class="features">' + "".join(links) + '</div>'


SHEET_SUBJECTS = {
    "politics": "politics", "math": "math", "management-199": "management199",
    "economics-396": "economics396", "english-1": "english", "english-2": "english",
    "english-writing": "english",
}

LIBRARY_PAGES = {
    "featured": "精选推荐",
    "math": "考研数学", "politics": "思想政治理论", "english": "考研英语",
    "cs408": "计算机专业基础", "management199": "管理类综合能力", "economics396": "经济类综合能力",
    "annual2027": "2027 考研真题", "notes": "政治背诵笔记", "translation": "英语手译本",
    "workbooks": "做题本", "sheet": "答题卡", "anki": "Anki 卡包",
    "review": "首轮核查版", "syllabus": "考试大纲", "all": "全部资料",
}


CATALOG_TITLES = {
    "featured": "考研精选资料｜2027 真题、政治背诵笔记、2028 红宝书 Anki 与英语手译本",
    "annual2027": "2027 考研真题与答案详解 PDF（考后回忆整理版）",
    "math": "考研数学一、二、三历年真题与答案详解 PDF",
    "english": "考研英语一、二历年真题与答案、手译本 PDF 和 2028 红宝书 Anki",
    "politics": "考研政治历年真题与答案详解、背诵笔记",
    "cs408": "考研 408 计算机专业基础历年真题与答案详解",
    "management199": "199 管理类综合能力历年真题与答案详解",
    "economics396": "396 经济类综合能力历年真题与答案详解",
    "all": "考研资料下载目录｜历年真题、做题本与 Anki 卡包",
}


def resource_group(slot):
    prefix, suffix = slot.split(".", 1)
    if suffix == "hand-translation":
        return "translation"
    if suffix == "study-notes-2027":
        return "notes"
    if prefix.startswith(("redbook", "liuxiaoyan")):
        return "anki"
    if prefix == "audited-exam-pdfs":
        return "review"
    return re.sub(r"^(math|english)\d$", r"\1", prefix)


def social(html, title, url, description, image):
    tags = {"og:title": title + " · Anki Pipeline", "og:url": url, "og:description": description,
            "og:image": SITE + "/" + image, "og:type": "website", "og:locale": "zh_CN"}
    meta = "".join(f'<meta property="{key}" content="{escape(value)}">\n' for key, value in tags.items())
    html = re.sub(r'<meta name="description"[^>]*>', lambda _: f'<meta name="description" content="{escape(description)}">', html)
    return html.replace("</head>", meta + '<meta name="twitter:card" content="summary_large_image"></head>')


def resource_groups(item):
    prefix, kind, *_ = item["id"].split(".")
    groups = {item["group"], re.sub(r"^(math|english)\d$", r"\1", prefix), "all"}
    if prefix == "sheet" and kind in SHEET_SUBJECTS:
        groups.add(SHEET_SUBJECTS[kind])
    if prefix.startswith(("redbook", "liux")):
        groups.add("english")
    if kind.startswith(("a4-", "a5-")):
        groups.add("workbooks")
    if kind in ("anki", "syllabus"):
        groups.add(kind)
    return sorted(groups.intersection(LIBRARY_PAGES))


def resource_summary(item):
    pdf = item.get("pdf")
    if pdf:
        method = "下载所在 ZIP 后解压。" if item.get("parent") else "可预览正文并下载 PDF。"
        return f"{item['label']}，{pdf['years']}，共 {pdf['total']} 页。{method}"
    if item.get("members"):
        return f"{item['label']}，共 {len(item['members'])} 份 PDF，可逐份预览，下载为 ZIP 整包。"
    return item["label"] + "。通过 GitHub Releases 免费下载。"


SUBJECT_GUIDES = {
    "math": "先按报考专业选数学一、二或三，再按年份做整卷。限时练习可用留白做题本，订正时按题号对照解题步骤。",
    "politics": "选择题可用答案速查逐题核分。复习分析题时，先圈出材料中的关键词，再对照详解和背诵笔记整理答题要点。",
    "english": "英语一和英语二分卷整理。精读时可用手译本逐句翻译，再回到原卷核对题干和选项。",
    "cs408": "408 包括数据结构、计算机组成原理、操作系统和计算机网络。复盘综合题时，可对照真题与详解版中的图表检查推导过程。",
    "management199": "199 管综包括数学基础、逻辑推理和写作。数学和逻辑可先查答案，写作可按论证有效性分析和论说文分开练习。",
    "economics396": "396 经综包括数学基础、逻辑推理和写作。2027 年回忆卷缺第 54、55 题，整卷计时练习可选历年合订本。",
}


def catalog_summary(group, title, rows):
    if group == "featured":
        return "2027 考研真题与详解、政治背诵笔记、2028 红宝书 Anki 正序版与乱序版、英语一和英语二手译本。选择资料查看详情或直接下载。"
    if group == "annual2027":
        return ("2027 考研真题与答案详解（考后回忆整理版），含数学一、二、三，英语一、二，政治、199 管综、408 计算机和 396 经综。"
                "可逐份预览 PDF，分四个 ZIP 下载。396 缺第 54、55 题。")
    papers = [row for row in rows if row["id"].endswith(".questions")]
    if group in PAGES and papers:
        subjects = "、".join(row["label"].split(" · ")[0] for row in papers)
        years = "、".join(dict.fromkeys(row["pdf"]["years"] for row in papers))
        answer_years = "、".join(dict.fromkeys(row["pdf"]["years"] for row in rows
                                              if row["id"].endswith(".answer-details")))
        answers = f"答案详解收录 {answer_years} 年。" if answer_years and years != answer_years else ""
        if group in ("cs408", "economics396"):
            answers += "2027 年回忆版另见年度真题。"
        if group == "english":
            answers += "早期试卷为分科前统考卷。词汇区提供 2028 红宝书正序版和乱序版。"
        return f"{subjects} · 历年真题收录 {years} 年。{answers}{SUBJECT_GUIDES[group]}"
    return f"{title}共 {len(rows)} 份资料，含" + "、".join(row["label"] for row in rows[:3]) + "。查看收录年份、预览和下载方式。"


def structured(html, data):
    payload = json.dumps({"@context": "https://schema.org", "inLanguage": "zh-CN", **data},
                         ensure_ascii=False).replace("<", r"\u003c")
    return html.replace("</head>", f'<script type="application/ld+json">{payload}</script>\n</head>')


def readable_catalog(items):
    links = "".join(f'<li><a href="../../resources/{row["id"]}/">{escape(row["label"])}</a></li>'
                    for row in items)
    return f"<ul>{links}</ul>" if links else ""


# Unknown paper IDs silently open mathematics I in the study app.
STUDY_PAPERS = {"math1", "math2", "math3", "politics", "management199", "economics396", "cs408"}
REDBOOK_OBJECT = "b71b4d8856ddf97fd689420b2a39cc0a51e4c9ae8686c2bcb544c2dd9c50b264"


REDBOOK_2028 = {"redbook2028": "正序版", "redbook2028shuffle": "乱序版"}


def continue_study(deck, title, item):
    name = title.partition(" · Anki")[0]
    route = ""
    if deck in REDBOOK_2028:
        name = "红宝书"
    elif deck == "redbook2027":
        name = "红宝书"
        route = f"words/{REDBOOK_OBJECT}"
    elif deck in STUDY_PAPERS:
        route = f"papers/{deck}"
    online = ""
    if route:
        online = (f'<a href="https://yanxishi.dad.ac.cn/yanxishi/app/#{route}" '
                  'target="_blank" rel="noopener">在研习室学习 ↗</a>')
        description = "可以直接在研习室在线学习，也可以下载完整卡包，在本地用 Anki 打开。"
    else:
        description = "下载完整卡包，在本地用 Anki 打开即可复习。"
    return (
        '<section class="continue-study">'
        f'<h2>继续学习{escape(name)}</h2><p>{description}</p>'
        f'{online} <a href="{escape(item["url"])}" data-download-slot="{escape(item["id"])}">下载 Anki 卡包</a>'
        '</section>\n'
    )


def library_pages(output, html, catalog):
    template = (ROOT / "scripts/library/page.html").read_text()
    template = template.replace("__ZIP_ICON__", (ROOT / "scripts/library/zip.svg").read_text())
    template = template.replace("__DECK_ICON__", (ROOT / "scripts/library/deck.svg").read_text())
    shell = html.split("<main>", 1)[0].replace(' class="active" aria-current="page"', '') + template + html[html.index("<footer"):]
    shell = shell.replace('href="./', 'href="../../').replace('src="./', 'src="../../')
    shell = shell.replace("'./analystic/'", "'../../analystic/'")
    paths = []
    outlines = read_outlines(ROOT / "scripts/library/deck-tree-v1.json")
    preview_source = ROOT / "scripts/library/candidate-trials"
    deck_previews = read_previews(ROOT / "scripts/library/deck-preview-v1.json", outlines, preview_source)


    def write(route, title, group, items, detail=""):
        directory = output / route
        directory.mkdir(parents=True, exist_ok=True)
        paths.append(route)
        content = shell.replace(f'href="{SITE}/"', f'href="{SITE}/{route}/"')
        current = "../../catalog/annual2027/" if group == "annual2027" else "../../"
        content = content.replace(f'<a href="{current}">', f'<a aria-current="location" href="{current}">', 1)
        page_title = title if detail else CATALOG_TITLES.get(group, "考研" + title + "下载")
        content = content.replace("__TITLE__", escape(title)).replace("__BACK__", (
            f'<a href="../../catalog/{group}/">{LIBRARY_PAGES[group]}</a> / 资料详情'
            if detail else escape(title)))
        pdf = items[0].get("pdf") if detail else None
        image = f"samples/{pdf['key']}/cover.webp" if pdf else "library/math-politics-english.png"
        url = f"{SITE}/{route}/"
        rows = items[0].get("members", []) if detail else items
        description = resource_summary(items[0]) if detail else catalog_summary(group, title, rows)
        if detail == "redbook2027.anki":
            description = "试学必考词 object，听英美发音，按释义和年份查看真题例句。"
        if detail.removesuffix(".anki") in REDBOOK_2028:
            description = ("收录 6,593 个单词、82 个单元，含英美发音及 2000—2027 年 46 套真题例句。"
                           "两版词表相同，选一种顺序学习即可。下方试学卡 object 取自正序版。")
            versions = []
            for key, label in REDBOOK_2028.items():
                if detail == key + ".anki":
                    versions.append(f'<strong aria-current="page">{label}</strong>')
                else:
                    versions.append(f'<a href="../../resources/{key}.anki/">{label}</a>')
            switch = '<div class="edition-switch" role="group" aria-label="选择红宝书版本">' + "".join(versions) + '</div>'
            content = content.replace('<p id="description"></p>', '<p id="description"></p>' + switch)
        guidance = ""
        if detail.endswith(".anki"):
            deck = detail.removesuffix(".anki")
            guidance = continue_study(deck, title, items[0])
            directory_html = render_directory(items[0], outlines, deck_previews)
            content = content.replace('<aside id="related"></aside>',
                                      '<div class="deck-rail">' + directory_html + '<aside id="related"></aside></div>')
            content = content.replace('</head>', '<link rel="stylesheet" href="../../library/deck-detail.css?v=2">'
                                      '<script defer src="../../library/deck-detail.js?v=1"></script></head>')
            _, candidate, pending = select_outline(items[0], outlines, deck_previews)
            if candidate:
                # Separate reviewed, versioned web previews from the actual release
                # URL, digest, size, stats, and all standard download paths.
                target = output / "library/candidate-trials" / trial_revision(candidate)
                shutil.copytree(preview_source / deck, target / deck, dirs_exist_ok=True)
                for helper in ("bridge.js", "height.js"):
                    shutil.copyfile(preview_source / helper, target / helper)
            if candidate or (ROOT / "scripts/library/trials" / deck / "front.html").is_file():
                # Sentence links open a separate app. Inheriting the card's opaque
                # origin would block its module scripts, even with rel="noopener".
                sentence_links = deck in REDBOOK_2028 or deck in {"redbook2026", "redbook2027", "liuxiaoyan2027"}
                preview = (ROOT / "scripts/library/trial.html").read_text().replace("__DECK__", deck)
                if candidate:
                    preview = preview.replace(
                        f"../../library/trials/{deck}/front.html",
                        f"../../library/candidate-trials/{trial_revision(candidate)}/{deck}/front.html")
                if pending:
                    preview = preview.replace("<h2>原卡试学</h2>",
                        '<h2>原卡试学 <span class="dt-preview-label">新版预览 · 待发布</span></h2>')

                switcher = ""
                if deck in REDBOOK_2028:
                    words = ("people", "point") if deck == "redbook2028" else ("social", "study")
                    buttons = "".join(
                        f'<button type="button" data-card="{deck + ("-" + word if i else "")}" '
                        f'aria-controls="trial-frame" aria-pressed="{str(i == 0).lower()}">{word}</button>'
                        for i, word in enumerate(words)
                    )
                    switcher = f'<div class="trial-words" role="group" aria-label="切换试学单词">{buttons}</div>'
                preview = preview.replace("__WORDS__", switcher).replace(
                    "__POPUP_POLICY__", " allow-popups-to-escape-sandbox" if sentence_links else ""
                )
                content = content.replace('<div id="results"></div>', '<div id="results"></div>' + preview)
        panel = ""
        if detail:
            slot = escape(items[0].get("parent") or items[0]["id"])
            shared = "整包共用评论区，各版本的留言都会保留。" if items[0].get("parent") or items[0].get("members") else "资料换版后，之前的留言也会保留。"
            panel = (f'<section class="ri-panel" id="resource-comments" data-slot="{slot}" aria-labelledby="resource-comments-heading">'
                     f'<h2 class="ri-panel-heading" id="resource-comments-heading">资料评论</h2><p class="ri-intro">{shared}</p>'
                     '<div data-ri-comments></div><noscript>请启用 JavaScript 以加载留言。</noscript></section>')
        content = content.replace("__INTERACTION_PANEL__", panel)
        content = content.replace("__CONTINUE_STUDY__", guidance)
        if pdf and not items[0].get("parent") and pdf["years"] not in title:
            page_title = f"{title}（{pdf['years']}）"
        content = content.replace("Anki Pipeline · 考研资料库", escape(page_title) + " · Anki Pipeline")
        content = social(content, page_title, url, description, image)
        fallback = readable_catalog(rows)
        schema = {"@type": "WebPage" if detail else "CollectionPage", "name": title,
                  "url": url, "description": description, "isPartOf": {"@id": SITE + "/#website"}}
        crumbs = [("考研资料库", SITE + "/")]
        if detail:
            crumbs.append((LIBRARY_PAGES[group], f"{SITE}/catalog/{group}/"))
            asset = items[0]
            label = "下载整包 ZIP" if asset.get("parent") else "下载资料"
            fallback = f'<a href="{escape(asset["url"])}">{label} · GitHub Releases</a>' + fallback
            release = asset["url"].split("/download/")[1].split("/")[0]
            source = f"{RELEASES}/tag/{release}"
            fallback += f' <a href="{escape(source)}">查看发布说明</a>'
            schema["mainEntity"] = {"@type": "LearningResource", "isBasedOn": source, "name": title,
                                    "description": description, "url": url, "isAccessibleForFree": True,
                                    "learningResourceType": LIBRARY_PAGES[group]}
            if pdf:
                schema["mainEntity"]["numberOfPages"] = pdf["total"]
                schema["mainEntity"]["image"] = f"{SITE}/{image}"
        else:
            schema["mainEntity"] = {"@type": "ItemList", "itemListElement": [
                {"@type": "ListItem", "position": n, "name": item["label"],
                 "url": f"{SITE}/resources/{item['id']}/"} for n, item in enumerate(rows, 1)]}
        if group == "featured":
            cards = featured_cards("../../", FEATURED)
            content = content.split('<p id="description">', 1)[0] + cards + '</main>' + content[content.index('<footer'):]
            schema["mainEntity"] = {"@type": "ItemList", "itemListElement": [
                {"@type": "ListItem", "position": n, "name": name, "url": f"{SITE}/{target}"}
                for n, (target, _, name, _, _) in enumerate(FEATURED, 1)]}
        crumbs.append((title, url))
        schema["breadcrumb"] = {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": n, "name": name, "item": link}
            for n, (name, link) in enumerate(crumbs, 1)]}
        content = structured(content, schema)
        content = content.replace('<p id="description"></p>', f'<p id="description">{escape(description)}</p>')
        content = content.replace('<div id="results"></div>', f'<div id="results">{fallback}</div>')
        payload = dict(catalog, items=items, group=group, detail=detail)
        content = content.replace("__CATALOG__", json.dumps(payload, ensure_ascii=False).replace("<", r"\u003c"))
        (directory / "index.html").write_text(content)

    for key, title in LIBRARY_PAGES.items():
        rows = [r for r in catalog["items"] if key in r["groups"]]
        write(f"catalog/{key}", title, key, rows)
    for item in catalog["items"]:
        write("resources/" + item["id"], item["label"], item["group"], [item], item["id"])
        for member in item.get("members", []):
            write("resources/" + member["id"], member["label"], item["group"], [member], member["id"])
    return paths


def pdf_years(slot):
    subject, kind = slot.split(".", 1)
    if subject == "sheet":
        return "2023 版" if kind.endswith(".old") else "2026 发布"
    if subject == "annual2027" or kind in ("syllabus", "study-notes-2027"):
        return "2027"
    if subject.startswith("english") and kind == "answer-details":
        return "2000—2001"
    first = {"math1": 1987, "math2": 1987, "math3": 1987, "english1": 2000,
             "english2": 2000, "politics": 2003, "cs408": 2009,
             "economics396": 2011, "management199": 2010}
    return f"{first[subject]}—2026"


def add_samples(output, items, files):
    source = ROOT / "assets/library-samples"
    samples = json.loads((source / "index.json").read_text())
    archives = json.loads((source / "archives.json").read_text())
    checksums = dict(re.findall(r'\[([^\]]+\.(?:pdf|zip))\]\(.*?\| \d+ \| `(\w+)`',
                               (ROOT / "docs/EXAM_DOWNLOAD_CHECKSUMS.md").read_text()))

    def copy_sample(sample, years):
        key = sample["digest"][:16]
        target = output / "samples" / key
        target.mkdir(parents=True, exist_ok=True)
        for filename in ["cover.webp", *(f"{page}.webp" for page in sample["pages"])]:
            shutil.copyfile(directory / key / filename, target / filename)
        return dict(key=key, years=years, total=sample["total"], pages=sample["pages"])

    for item in items:
        live = files.get(item["id"], {})
        name = live.get("name") or item["url"].rsplit("/", 1)[-1]
        directory = output.parent / "preview-cache" / live["digest"] if live.get("sample") else source
        digest = live.get("digest", checksums.get(name))
        if name.endswith(".pdf"):
            sample = live.get("sample") or samples.get(name)
            if not sample or sample["digest"] != digest:
                raise ValueError(f"Rebuild PDF samples for {name}")
            item["pdf"] = copy_sample(sample, sample.get("years") or pdf_years(item["id"]))
        elif item["group"] == "annual2027" and name.endswith(".zip"):
            archive = live.get("sample") or archives.get(name)
            if not archive or archive["digest"] != digest:
                raise ValueError(f"Rebuild ZIP samples for {name}")
            item["members"] = [
                dict(id=f"{item['id']}-{index:02}", parent=item["id"], label=sample["label"],
                     group=item["group"], url=item["url"], count=item["count"], file=item["file"],
                     pdf=copy_sample(sample, "2027"))
                for index, sample in enumerate(archive["members"], 1)
            ]


def render_library(output, readme, measurement_id):
    """Build the public catalog from the same asset identities as the dashboard."""
    from urllib.parse import quote

    home = output / "index.html"
    if home.exists():
        dashboard = home.read_text()
        if 'id="metrics-data"' in dashboard:
            stats = output / "analystic"
            stats.mkdir(exist_ok=True)
            # The public JSON files stay at the project root for existing clients.
            dashboard = dashboard.replace('href="./', 'href="../').replace(
                'href="history.json"', 'href="../history.json"'
            ).replace("fetch('snapshot.json?", "fetch('../snapshot.json?")
            (stats / "index.html").write_text(
                dashboard.replace("<nav>", '<nav><a href="../">资料首页</a>', 1)
            )
            (output / "stats.html").write_text(
                '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>项目数据</title>'
                '<script>location.replace("./analystic/"+location.search+location.hash)</script>'
                '<a href="./analystic/">打开项目数据</a></html>'
            )
    snapshot = output / "snapshot.json"
    data = json.loads(snapshot.read_text()) if snapshot.exists() else {}
    metrics = {row["id"]: row for row in data.get("download_slots", [])}
    assets = {(row["tag"], row["name"]): row["downloads"]
              for row in data.get("current_assets", []) if row.get("published", True)}
    public_path = output.parent / "public.json"
    public = json.loads(public_path.read_text()) if public_path.exists() else {}
    files = public.get("files", {})
    archive = data.get("history", {}).get("downloads", {}).get("assets", {})
    items = []
    for (tag, name), slot in sorted(readme_slots(readme).items(), key=lambda pair: pair[1]):
        live = files.get(slot, {})
        name = live.get("name", name)
        row = metrics.get(slot, {})
        points = row.get("points") or [{}]
        metadata = {k: live[k] for k in ("date", "size", "digest") if k in live}
        if live.get("assetId"):
            versions = [dict(date=x[2][:10], name=x[1]) for key in row.get("asset_ids", [])
                        if str(key) != str(live["assetId"]) and (x := archive.get(str(key)))
                        and len(x) > 2 and x[2]]
            metadata["versions"] = sorted(versions, key=lambda x: x["date"], reverse=True)[:6]
        items.append(dict(id=slot, file=metadata, label=row.get("label") or slot_details(slot)[0],
                          count=points[-1].get("total", assets.get((tag, name))),
                          url=f"{RELEASES}/download/{quote(tag, safe='')}/{quote(name, safe='')}"))
    source = ROOT / "scripts/library"
    target = output / "library"
    target.mkdir(exist_ok=True)
    shutil.copytree(source / "trials", target / "trials", dirs_exist_ok=True)
    # Use each package's own note type CSS on both faces.
    for side in (target / "trials").glob("*/*.html"):
        side.write_text(side.read_text().replace('../height.js"', '../height.js?v=4"'))
    shutil.copyfile(source / "favicon.ico", output / "favicon.ico")
    shutil.copyfile(source / "favicon-32.png", output / "favicon.png")
    shutil.copyfile(source / "touch.png", output / "apple-touch-icon.png")
    # Keep legacy icons for direct requests/search engines, but use a new,
    # project-specific URL in page markup to invalidate stale browser favicons.
    # All copies retain the original Anki Pipeline artwork.
    for original, versioned in (
        ("favicon.ico", "anki-pipeline-favicon-v20261228.ico"),
        ("favicon-32.png", "anki-pipeline-favicon-v20261228.png"),
        ("touch.png", "anki-pipeline-touch-v20261228.png"),
    ):
        shutil.copyfile(source / original, target / versioned)
    for filename in ("deck-detail.css", "deck-detail.js", "interactions.js", "interaction-comments.js", "interactions.css", "features.js", "features.css", "favicon-32.png", "books.svg", "home.js", "home.css", "brand.svg", "brand.png", "touch.png", "zip.svg"):
        shutil.copyfile(source / filename, target / filename)
    previews = {key: [f"./{key}/{name}" for name in config["previews"]][:4]
                for key, config in PAGES.items()}
    for image in ("199.png", "math-politics-english.png", "408.png", "396.png"):
        shutil.copyfile(ROOT / "assets/exams-2027" / image, target / image)
    previews["annual2027"] = ["./library/math-politics-english.png", "./library/199.png", "./library/408.png", "./library/396.png"]
    for kind in ("cover-toc", "spread"):
        filename = f"politics-study-notes-2027-{kind}.jpg"
        shutil.copyfile(ROOT / "assets/politics-pdf" / filename, target / filename)
        previews.setdefault("notes", []).append("./library/" + filename)
        previews.setdefault("translation", []).append(f"./english/english-hand-translation-{kind}.jpg")
    for item in items:
        item["group"] = resource_group(item["id"])
        item["groups"] = resource_groups(item)
        if item["group"] not in LIBRARY_PAGES or not re.fullmatch(r"[\w.-]+", item["id"]):
            raise ValueError(f"Missing library route for {item['id']}")
    add_samples(output, items, files)
    source_catalog = download_sources.manifest(readme, (item["url"] for item in items))
    source_catalog["details"] = {}
    subjects = {"math1":"数学一", "math2":"数学二", "math3":"数学三", "english1":"英语一",
                "english2":"英语二", "politics":"思想政治理论", "cs408":"计算机 408",
                "management199":"管理类综合 199", "economics396":"经济类综合 396",
                "redbook2026":"英语词汇", "redbook2027":"英语词汇", "liuxiaoyan2027":"英语词汇",
                **dict.fromkeys(REDBOOK_2028, "英语词汇")}
    for item in items:
        section, kind = item["id"].split(".", 1)
        subject = subjects.get(section) or LIBRARY_PAGES.get(item["group"], "未标注")
        if section == "annual2027":
            subject = subjects.get(kind, {"core":"数学／政治／英语合编", "englishErrata":"英语一"}.get(kind, subject))
        coverage = item.get("pdf", {}).get("years")
        if not coverage and item.get("members"):
            years = sorted({entry["pdf"]["years"] for entry in item["members"] if entry.get("pdf")})
            coverage = "、".join(years) if years else None
        if not coverage and section.startswith(("redbook", "liuxiaoyan")):
            edition = re.search(r"20[0-9]{2}", section)
            coverage = edition[0] + " 版" if edition else None
        source_catalog["details"][item["url"].removeprefix(download_sources.RELEASE)] = {
            "subject":subject, "coverage":coverage or "未标注"}
    (output / "download-source-catalog.json").write_text(json.dumps(source_catalog, ensure_ascii=False))
    news = project(read_config(source / "announcements.json"), public.get("discussions", []), "discussions" in public)
    import hashlib
    config_raw = (source / "announcements.json").read_bytes()
    news["announcementConfigSha"] = hashlib.sha1(f"blob {len(config_raw)}".encode() + bytes([0]) + config_raw).hexdigest()
    news["issues"] = public.get("issues", [])
    (target / "news.json").write_text(json.dumps(news, ensure_ascii=False))

    catalog = dict(items=items, previews=previews, updated=data.get("collected_at"), titles=LIBRARY_PAGES)
    counts = {item["id"]: item["count"] for item in items}
    (target / "interaction-slots.json").write_text(json.dumps(interaction_catalog.build(items, files, (ROOT / "docs/EXAM_DOWNLOAD_CHECKSUMS.md").read_text()), ensure_ascii=False))
    (target / "downloads.json").write_text(json.dumps(dict(updated=catalog["updated"], counts=counts)))
    html = (source / "home.html").read_text().replace("__SITE__", SITE).replace("__REPO__", REPO)
    if measurement_id or source_tracking_flag():
        html = insert_analytics_notice(html.replace("</footer>", analytics_disclosure(measurement_id) + "</footer>"))
        html = html.replace("</head>", f'<script {source_tracking_flag()}defer src="./download-analytics.js?v=6" data-measurement-id="{measurement_id}"></script></head>')
    title = "2028 考研资料合集｜历年真题与答案详解、PDF 和 Anki 卡包下载"
    description = ("2028 考研备考资料，含 2027 考研真题（考后回忆整理版）及数学、政治、英语、408、199、396 历年真题与答案详解。"
                   "在线预览 PDF，免费下载做题本、政治背诵笔记、英语手译本和 2028 红宝书 Anki 正序版、乱序版。")
    html = html.replace("__FEATURED__", featured_cards("./", FEATURED[:4]))
    landing = social(html, title, SITE + "/", description, "library/math-politics-english.png")
    landing = landing.replace("Anki Pipeline · 考研资料库", title + " · Anki Pipeline")
    landing = structured(landing, {"@type": "WebSite", "@id": SITE + "/#website", "url": SITE + "/",
                                   "name": "Anki Pipeline 考研资料库", "description": description,
                                   "sameAs": [REPO, PAGES_MIRROR]})
    links = "".join(f'<a href="./catalog/{key}/">{escape(name)}</a>' for key, name in LIBRARY_PAGES.items())
    landing = landing.replace('<div id="subjects" class="grid"></div>', f'<div id="subjects" class="grid">{links}</div>')
    home.write_text(landing.replace("__CATALOG__", json.dumps(catalog, ensure_ascii=False).replace("<", r"\u003c")))

    return library_pages(output, html, catalog)

def render(output, measurement_id=""):
    readme = download_sources.original((ROOT / "README.md").read_text())
    template = (ROOT / "scripts/exam_download_page.html").read_text().replace("__AUDITED_LINK__", audited_download_link())
    books = read_workbooks(readme)
    workbook_header = "做题本 PDF（动态留白）"
    for subject, config in PAGES.items():
        page = output / subject
        page.mkdir(parents=True, exist_ok=True)
        figures = []
        for filename, caption in config["previews"].items():
            shutil.copyfile(ROOT / f"assets/{subject}-pdf" / filename, page / filename)
            figures.append(
                f'<figure><a href="{filename}"><img src="{filename}" alt="{caption}" loading="lazy"></a>'
                f'<figcaption>{caption}</figcaption></figure>'
            )
        syllabus_links = re.findall(
            r"\[(\d{4} 考研[^\]（）]+考试大纲 PDF)（(\d+ 页)）\]\(("
            + re.escape(f"{RELEASES}/download/{subject}-exams/") + r"[\w.-]+\.pdf)\)",
            readme,
        )
        if len(syllabus_links) != len(config["subjects"]):
            raise ValueError(f"Missing or duplicate standalone syllabus links for {subject}")
        syllabus_items = "".join(
            f'<li><a href="{escape(url)}">{escape(label)} · {escape(pages)}</a></li>'
            for label, pages, url in syllabus_links
        )
        workbook_numbers = tuple(number for _, number in config["subjects"] if number in books)
        replacements = {
            "TITLE": config["heading"] + "｜" + config["subtitle"],
            "DESCRIPTION": re.sub(r"<[^>]+>", "", config["intro"]),
            "CANONICAL": f"{SITE}/{subject}/",
            "HEADING": config["heading"],
            "EYEBROW": config["eyebrow"],
            "INTRO": config["intro"] + "</p><p>" + SUBJECT_GUIDES[subject]
                     + f' <a href="../catalog/{subject}/">按资料类型筛选与预览</a>',
            "RELEASE": f"{RELEASES}/tag/{subject}-exams",
            "DOWNLOAD_ROWS": "\n".join(download_rows(readme, subject)),
            "RELATED_RESOURCES": related_resources(subject),
            "WORKBOOKS": workbook_section(books, workbook_numbers, "../workbooks/previews/") if workbook_numbers else "",
            "WORKBOOK_LINK": '<p><a href="#workbook-downloads">下载本学科做题本</a></p>' if workbook_numbers else "",

            "PREVIEWS": "\n".join(figures),
            "DOWNLOAD_NOTE": config.get("note", "真题试卷适合整卷练习，答案速查用于对答案。答案详解提供解题步骤，真题与详解把试题和解析收在同一册。Anki 卡包按年份与题型组织。"),
            "PREVIEW_NOTE": config.get("preview_note", "点击图片查看大图。双页图展示目录、试卷、答案和解析的实际排版。"),
            "EXTRA": f'<h3>独立考试大纲</h3><ul class="syllabus">{syllabus_items}</ul>',
        }
        page_template = template
        if subject == "english":
            page_template = template.replace(workbook_header, "手译本 PDF")
            replacements["RELATED_RESOURCES"] = (
                english_hand_translation_preview(page) + replacements["RELATED_RESOURCES"]
            )
        (page / "index.html").write_text(
            re.sub(r"__([A-Z_]+)__", lambda match: replacements[match[1]], page_template)
        )
    render_answer_sheets(output, readme, template)
    render_workbook_hub(output, books, template)
    instrument_downloads(output, readme, measurement_id)
    routes = render_library(output, readme, measurement_id)
    render_sitemaps(output, routes)
    # The same validated, indexable public page set is our path allowlist. Never
    # accept free-form browser URLs, private dashboard paths, or user query/hash.
    catalog_path=output / "download-source-catalog.json"
    catalog=json.loads(catalog_path.read_text())
    catalog["pages"]=["/" if not route else f"/{route}/" for route in ("", *PAGES, "answer-sheets", "workbooks", *routes)]
    if len(catalog["pages"])>1000:raise ValueError("download page manifest exceeds safe route bound")
    catalog_path.write_text(json.dumps(catalog,ensure_ascii=False))
    for verification in (ROOT / "assets/pages-verification").glob("google*.html"):
        shutil.copyfile(verification, output / verification.name)


if __name__ == "__main__":
    render(Path(sys.argv[1]), os.environ.get("GA4_MEASUREMENT_ID", ""))
