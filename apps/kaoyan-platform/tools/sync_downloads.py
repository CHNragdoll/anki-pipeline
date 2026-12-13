"""Refresh direct links from the published README and official Anki website at build time."""
from pathlib import Path
import json,re,subprocess

repo='CHNragdoll/anki-pipeline'
def fetch(*args):
    return subprocess.check_output(args,text=True)
readme=fetch('gh','api',f'repos/{repo}/readme','-H','Accept: application/vnd.github.raw+json')
assets={a['browser_download_url']:a['size'] for r in json.loads(fetch('gh','api',f'repos/{repo}/releases?per_page=100')) if not r['draft'] for a in r['assets']}
links=list(dict.fromkeys(re.findall(r'https://github.com/CHNragdoll/anki-pipeline/releases/download/[^ )">]+?\.(?:pdf|apkg)',readme)))
subjects=dict(math1='数学一',math2='数学二',math3='数学三',politics='政治',english1='英语一',english2='英语二',cs408='计算机 408',management199='管综 199',economics396='经综 396')
sheets={'english-1':'英语一','english-2':'英语二','english-writing':'英语写作','law-law':'法硕（法学）','law-nonlaw':'法硕（非法学）','math':'数学','politics':'政治','education':'教育学','economics':'经综','management':'管综','medicine':'医学','psychology':'心理学','school-specific':'自命题'}
labels={'questions':'真题试卷','answers':'答案速查','answer-details':'答案详解','solutions':'真题与详解','syllabus':'考试大纲','hand-translation':'手译本','study-notes':'政治背诵笔记','a4-adaptive':'A4 自适应','a4-2':'A4 每页两题','a4-3':'A4 每页三题','a5-1':'A5 每页一题'}
rows=[]
for url in links:
    f=url.split('/')[-1].lower()
    subject=next((v for k,v in subjects.items() if k in f),'')
    if 'answer-sheet' in f:
        subject=f.split('-answer-sheet')[0]
        for k,v in sheets.items():
            if subject.startswith(k):
                subject=v+subject[len(k):].replace('-basic','基础').replace('-comprehensive','综合').replace('-',' ').upper()
                break
        group='答题卡'
        label='2023 年' if '2023' in f else '合集'
    elif 'redbook' in f or 'liuxiaoyan' in f:
        group='英语词汇'
        subject='英语红宝书' if 'redbook' in f else '刘晓艳考研英语'
        label=f[:4]+' 年版'
    elif f.endswith('apkg'):
        group='真题卡包'
        label='完整包'
    else:
        group='做题本' if 'workbook' in f else '真题与笔记'
        label=next(v for k,v in labels.items() if k in f)
    if not subject:raise ValueError(f)
    rows.append(dict(group=group,subject=subject,label=label,url=url,size=assets[url]))
clients=[]
html=fetch('curl','-fsSL','https://apps.ankiweb.net/')
for url in re.findall('href="(https://[^"]+)"',html):
    for key,os,label in [('win-x64.msi','Windows','x64'),('win-arm64.msi','Windows','ARM64'),('mac-apple.dmg','macOS','Apple 芯片'),('mac-intel.dmg','macOS','Intel'),('linux-x86_64.tar.zst','Linux','x86_64'),('linux-aarch64.tar.zst','Linux','ARM64'),('id373493387','iPhone / iPad','AnkiMobile'),('com.ichi2.anki','Android','AnkiDroid')]:
        if url.endswith(key):
            clients.append(dict(group='客户端',subject=os,label=label,url=url,size=0))
if len(clients)<8 or len(rows)<114:raise ValueError('Check upstream catalog before updating')
out=Path(__file__).resolve().parents[1]/'web/src/downloads.json'
out.write_text(json.dumps(rows+clients,ensure_ascii=False,indent=1)+'\n')
