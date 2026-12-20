# 2027 年考研数学勘误

**已更正 4 道题，涉及数学（一）第 5、16、18 题和数学（三）第 21 题。** 两科的真题试卷、答案速查、答案详解、真题与详解共 8 份 PDF 已同步更新。数学二、政治和英语保持原样。

这四题的旧解与旧题面自洽。修订依据为两组外源的题面交叉核对，仍待官方原卷确认。特别是数一第 18 题，两份材料均写作 $z\le1$，方向仍取下侧。数一第 13 题的速查与详解均已核实为 $(-1,3)$。

**如有异议，欢迎直接在[数学勘误 #130](https://github.com/CHNragdoll/anki-pipeline/issues/130) 下评论。** 请注明科目、题号和具体疑问，有原卷截图或推导也欢迎一并附上。

- [数学勘误记录 · 6 页 PDF](https://github.com/CHNragdoll/anki-pipeline/releases/download/exams-2027/2027-math-errata.pdf) [![Downloads](https://raw.githubusercontent.com/CHNragdoll/anki-pipeline/project-metrics/2027-math-errata-downloads.svg)](https://github.com/CHNragdoll/anki-pipeline/releases/download/exams-2027/2027-math-errata.pdf)
- [下载数政英包 · 25 份 PDF](https://github.com/CHNragdoll/anki-pipeline/releases/download/exams-2027/2027-math-politics-english.zip) [![Downloads](https://raw.githubusercontent.com/CHNragdoll/anki-pipeline/project-metrics/2027-math-politics-english-downloads.svg)](https://github.com/CHNragdoll/anki-pipeline/releases/download/exams-2027/2027-math-politics-english.zip)
- [发布公告 #126](https://github.com/CHNragdoll/anki-pipeline/discussions/126) · [数学勘误 #130](https://github.com/CHNragdoll/anki-pipeline/issues/130) · [发行页](https://github.com/CHNragdoll/anki-pipeline/releases/tag/exams-2027)

## 三版逐题核查表

“我的版本”指修订前的版本。外源 1 为试题解析合册，外源 2 为试卷与答案分册。“试”和“答”后的页码按 PDF 物理页计算，含封面。表中建议修改的四题均已处理。

| 我的版本 | 外源 1 | 外源 2 | 修改建议 |
| --- | --- | --- | --- |
| **数一第 5 题**（试 p2／答 p3）：求 $P\cdot A^*$，选 A，按原题面正确。 | p2：求 $(PA)^*$，选 D。 | 试 p1／答 p1：求 $(PA)^*$，选 D。 | **直接替换。** 改求 $(PA)^*$，答案改 **D**。详解改为 $(PA)^*=-A^*P$，交换前两列后整体取负。 |
| **数一第 13 题**（试 p3／答 p6）：已写 **(−1, 3)**。 | p4：同题式，错答 (0, 2)。 | 试 p2／答 p1：答 **(−1, 3)**，两端都发散。 | **我的试卷和详解不改。** 答案速查如有另册，确认仍为 (−1, 3)。 |
| **数一第 16 题**（试 p4／答 p7–8）：所求第一项是 $\lvert X\rvert\le a$，详解答“不唯一”，按原题面正确。 | p4：所求第一项是 $X\le a$，答 $\frac16$。 | 试 p2／答 p1：同外源 1，答 $\frac16$。 | **只去掉所求式里的绝对值**，已知条件不动。答案改为 **1/6**，原反例段换成偶对称解法。 |
| **数一第 17 题、数二第 19 题、数三第 19 题**（试均 p4／答分别 p8、p9、p9）：增量法，结论 $a=-b$、$b\ge0$。 | 分别 p5、p6、p6：$f_{xx}$ 多一个整体负号，最后参数范围正确。 | 答分别 p1、p2、p1：参数范围一致，数三转引同题。 | **我的版本不改**，不照搬外源 1 的错误中间式。 |
| **数一第 18 题**（试 p4／答 p8–9）：$z\ge1$、取下侧，答 $-\frac{9\pi}{8}-\frac23$，按原题面正确。 | p5–6：$z\le1$、取下侧，答 $\frac{9\pi}{8}-\frac23$。 | 试 p2／答 p2：$z\le1$，答 $\frac{9\pi}{8}-\frac23$。 | **直接替换。** 改为 $z\le1$，保留“下侧”；答案改为 $\frac{9\pi}{8}-\frac23$。详解同步改为 $z=1$ 补面朝上、球面下侧即外侧。 |
| **数一第 20 题**（试 p4／答 p10）：已用 $F(x)=x^2 f''(x)$ 的零点 $0$ 和 $\xi$。 | p7–8：第（2）问误把 $f'$ 的零点当成 $f''$ 的零点。 | 试 p2／答 p2：也用 $0$ 和 $\xi$，证明成立。 | **我的版本不改**。 |
| **数二第 16 题**（试 p3／答 p8）：行列式分解用正号，根数为 1。 | p4：答 1，未展开。 | 试 p2／答 p1：答 1，因式分解多一个整体负号。 | **我的版本不改**。若写行列式原值要用正号；若只写等零方程，整体变号不影响根。 |
| **数二第 20 题**（试 p4／答 p9–10）：用积分因子，不除以 $f'$。 | p6–8：直接除以 $f'$，未说明非零。 | 试 p2／答 p2：也省略 $f'$ 非零依据。 | **保留我的证明**，三版最终结果一致。 |
| **数二第 21 题**（试 p4／答 p10–11）：已写 $f'\le0$，面积 $\frac{\pi^2}{2}-4$。 | p8：负半轴误写 $f'<0$，面积正确。 | 试 p2／答 p2：写 $f'\le0$，面积一致。 | **我的版本不改**。$x=-\frac{\pi}{2}$ 时 $f'=0$，不能写逐点严格小于。 |
| **数三第 3、4 题**（试 p2／答 p3）：答 C、B，分别给出了分母下界和对称配对。 | p1–2：答案相同，无详细推导。 | 试 p1／答 p1：答案相同，两题均省略关键论证。 | **保留我的详解**。第 3 题要控制分母远离 0；第 4 题要配对 $x$ 与 $\pi-x$。 |
| **数三第 20 题（2）**（试 p5／答 p9–10）：求 $D_t$，详解给一般体积函数。 | p7–8：同样求 $D_t$，给一般式。 | 试 p2／答 p2：只求 $D_\pi$，答 $\frac{3\pi^2}{4}+2\pi$。 | **保留我的题面和通式**。$D_\pi$ 只是 $t=\pi$ 的特例。 |
| **数三第 21 题**（试 p5／答 p10–11）：第二个平方项是 $2x_2^2$，详解判定无解，按原题面正确。 | p8–9：写 $2x_3^2$，答 $a=0$，标准形 $4y_1^2$。 | 试 p3／答 p2：同外源 1，另给正交变换。 | **改为 $2x_3^2$**，同步换掉旧版无解证明，给出 **$a=0$、正交变换、标准形 $4y_1^2$**。 |
