"""Link concepts by chapter and bookmark title in 高等数学复习笔记."""
import json
from pathlib import Path
root = Path(__file__).resolve().parents[1]
toc = json.loads((root/'books/notes.json').read_text())['math']['toc']
links = [((1, '2. 复合函数'), (2, '（2）复合函数求导法.')),
         ((1, '4. 利用洛必达法则求极限'), (3, '定理（柯西中值定理）')),
         ((1, '5. 利用泰勒公式求极限'), (3, '定理（皮亚诺型余项泰勒公式）')),
         ((2, '4. 连续、可导、可微之间的关系'), (8, '连续、可偏导及可微之间的关系')),
         ((2, '（2）复合函数求导法.'), (8, '一、复合函数微分法')),
         ((2, '三、高阶导数'), (8, '3. 高阶偏导数')),
         ((3, '3. 函数的最大值与最小值'), (8, '第三节 多元函数的极值与最值')),
         ((4, '2. 不定积分'), (5, '1. 牛顿—莱布尼茨公式')),
         ((4, '1. 第一换元积分法'), (5, '2. 换元积分法')),
         ((4, '3. 分部积分法'), (5, '3. 分部积分法')),
         ((5, '三、积分上限函数'), (2, '（一）利用导数定义求极限')),
         ((6, '1. 平面图形的面积'), (9, '1. 二重积分的概念')),
         ((6, '2. 旋转体体积'), (12, '第一节 三重积分')),
         ((7, '5. 全微分方程（仅数学一要求）'), (8, '四、全微分')),
         ((8, '1. 偏导数的定义'), (12, '1. 方向导数')),
         ((8, '2. 二元函数偏导数的几何意义'), (11, '1. 曲面的切平面与法线')),
         ((9, '2. 利用极坐标计算'), (12, '第一节 三重积分')),
         ((10, '二、级数的审敛准则'), (1, '2. 无穷小的比较')),
         ((10, '三、函数的幂级数展开'), (3, '几个常用的泰勒公式（拉格朗日型余项）.')),
         ((11, '2. 向量积'), (12, '2. 通量')),
         ((11, '2. 曲线的切线与法平面'), (3, '7. 曲线的弧微分与曲率（数学三不要求）')),
         ((12, '（2）格林公式.'), (9, '1. 二重积分的概念')),
         ((12, '2. 梯度'), (11, '1. 曲面的切平面与法线'))]
rows, lookup = [], {}
chapter = 0
for i,(level,title,page) in enumerate(toc):
    if level==1:
        if title.startswith('附录'): break
        if not title.startswith('第'): continue
        chapter+=1
    if not chapter: continue
    lookup.setdefault((chapter,title),len(rows))
    rows.append(dict(title=title,level=level,page=page,id=f'math-{i}'))
assert chapter==12
pairs = [[lookup[a],lookup[b]] for a,b in links]
(root/'web/src/calculus.json').write_text(json.dumps(dict(rows=rows,pairs=pairs),ensure_ascii=False,indent=1)+'\n')
print(len(rows),len(pairs))
