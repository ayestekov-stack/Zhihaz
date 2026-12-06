# -*- coding: utf-8 -*-
"""Раскрой и схема сборки по parts.json (из gen_kitchen.py).
Выдаёт raskroy.html (страница) и raskroy_pila.csv (заявка в распил)."""
import json, csv, math, html
from collections import OrderedDict, defaultdict

P = json.load(open("parts.json", encoding="utf-8"))

SHEET_L, SHEET_W, TRIM, KERF = 2800, 2070, 10, 4     # лист ЛДСП/ХДФ, обпил по краю, пропил
MATN = {"ldsp": "ЛДСП 16 под дерево", "ldsp_w": "ЛДСП 16 белая", "hdf": "ХДФ 4", "mdf": "МДФ 18", "top": "Столешница 38"}

def g(v):
    return f"{v:g}".replace(".", ",")

def dims(p):
    x0, x1, y0, y1, z0, z1 = p["box"]
    return x1 - x0, y1 - y0, z1 - z0

def cut_size(p):
    d = sorted(dims(p), reverse=True)
    return round(d[0], 1), round(d[1], 1)

# ---------- кромка: список (длина, тип) по правилам
def edges(p):
    if not p["mat"].startswith("ldsp"):
        return []
    n, k = p["name"], p["kind"]
    dx, dy, dz = dims(p)
    if n.startswith("Опора"):
        return []
    if ": бок" in n:
        return [(dz, "2")]                     # верхняя кромка бока ящика
    if ": зад" in n or ": перед" in n:
        return [(dx, "2")]
    if n.startswith("Царга передняя"):
        return [(dx, "2")]
    if n.startswith("Царга задняя"):
        return []
    if n.startswith("Панель короба"):
        return [(dx, "2"), (dx, "2"), (dy, "2"), (dy, "2")]
    if k == "V":                                 # боковины, стойки: передняя кромка
        return [(dy, "2")]
    if k == "H":                                 # дно, крыша, полки: передняя кромка
        return [(dx, "2")]
    return []

def edge_code(p, L, W):
    out = defaultdict(lambda: {"Д": 0, "Ш": 0})
    for ln, t in edges(p):
        side = "Д" if abs(ln - L) < 0.6 else "Ш"
        out[t][side] += 1
    def fmt(t):
        o = out.get(t)
        if not o:
            return ""
        return " ".join(f"{s}{c}" for s, c in o.items() if c)
    return fmt("2"), fmt("0,4")

EDGE_T = 1          # толщина кромки, мм: вычитается из чистового размера, получается размер в распил

def saw_size(p, L, W):
    """Размер в распил: кромка на длинной стороне (Д) уменьшает ширину, на короткой (Ш) — длину."""
    nd = ns = 0
    for ln, _ in edges(p):
        if abs(ln - L) < 0.6: nd += 1
        else: ns += 1
    return round(L - EDGE_T * ns, 1), round(W - EDGE_T * nd, 1)

# ---------- строки раскроя: по модулям, одинаковые детали складываются
rows = []
idx = {}
for i, p in enumerate(P):
    if p["mat"] == "appl":
        continue
    L, W = cut_size(p)
    key = (p["module"], p["name"], p["mat"], L, W)
    if key not in idx:
        e2, e04 = edge_code(p, L, W)
        idx[key] = len(rows)
        Ls, Ws = saw_size(p, L, W)
        # L, W — размеры в распил (по ним раскрой и карты), L0, W0 — чистовые, с кромкой
        rows.append(dict(module=p["module"], name=p["name"], mat=p["mat"], L=Ls, W=Ws, L0=L, W0=W, qty=0,
                         e2=e2, e04=e04, parts=[]))
    r = rows[idx[key]]
    r["qty"] += 1
    r["parts"].append(i)
order = {"ldsp_w": 0, "ldsp": 0.5, "hdf": 1, "mdf": 2, "top": 3}
rows.sort(key=lambda r: order[r["mat"]])          # стабильная: внутри материала — по модулям
for n, r in enumerate(rows, 1):
    r["no"] = n
part_no = {}
for r in rows:
    for i in r["parts"]:
        part_no[i] = r["no"]

# ---------- длина кромки
edge_m = defaultdict(float)
for i, p in enumerate(P):
    for ln, t in edges(p):
        edge_m[p["mat"]] += ln / 1000          # кромка в цвет ЛДСП: белая или под дерево

# ---------- раскладка на листы: гильотина полосами (FFDH), повороты разрешены (белая ЛДСП без текстуры)
def pack(pieces, UL, UW, rot):
    sheets = []
    for L, W, no in pieces:
        opts = [(L, W)] + ([(W, L)] if rot and L <= UW and W != L else [])
        placed = False
        for sh in sheets:
            for st in sh["strips"]:            # сначала дозаполняем полосы, в любой ориентации
                for a, b in opts:
                    if b <= st["h"] and st["x"] + a <= UL:
                        st["items"].append((st["x"], st["y"], a, b, no)); st["x"] += a + KERF
                        placed = True; break
                if placed: break
            if placed: break
        if not placed:
            for sh in sheets:
                a, b = L, W
                if sh["y"] + b <= UW:
                    sh["strips"].append({"y": sh["y"], "h": b, "x": a + KERF, "items": [(0, sh["y"], a, b, no)]})
                    sh["y"] += b + KERF; placed = True; break
        if not placed:
            sheets.append({"y": W + KERF, "strips": [{"y": 0, "h": W, "x": L + KERF, "items": [(0, 0, L, W, no)]}]})
    return sheets

def nest(mat):
    pieces = []
    for r in rows:
        if r["mat"] == mat:
            pieces += [(r["L"], r["W"], r["no"])] * r["qty"]
    UL, UW = SHEET_L - 2 * TRIM, SHEET_W - 2 * TRIM
    best = None
    for key in (lambda t: (t[1], t[0]), lambda t: (t[0], t[1]), lambda t: t[0] * t[1]):
        for rot in ((False,) if mat == "ldsp" else (True, False)):   # у дерева текстура вдоль длины листа, без поворота
            sh = pack(sorted(pieces, key=key, reverse=True), UL, UW, rot)
            score = (len(sh), -max(sum(it[2] * it[3] for st in s_["strips"] for it in st["items"]) for s_ in sh))
            if best is None or score < best[0]:
                best = (score, sh)
    out = []
    for sh in best[1]:
        items = [it for st in sh["strips"] for it in st["items"]]
        used = sum(L * W for _, _, L, W, _ in items)
        out.append((items, used / (SHEET_L * SHEET_W)))
    out.sort(key=lambda t: -t[1])
    return out

nest_wood = nest("ldsp")
nest_white = nest("ldsp_w")
nest_hdf = nest("hdf")

def sheet_svg(items, fill, ink):
    s = [f'<svg viewBox="-20 -20 {SHEET_L + 40} {SHEET_W + 40}" class="sheet" role="img" aria-label="Карта листа">',
         f'<rect x="0" y="0" width="{SHEET_L}" height="{SHEET_W}" class="sh-bg"/>']
    for x, y, L, W, no in items:
        X, Y = x + TRIM, y + TRIM
        s.append(f'<rect x="{X}" y="{Y}" width="{L}" height="{W}" class="pc {fill}"/>')
        fs = max(34, min(78, W * 0.32, L * 0.16))
        cx, cy = X + L / 2, Y + W / 2
        lab = f"{g(L)}×{g(W)}"
        if W >= 150 and L >= 260:
            s.append(f'<text x="{cx}" y="{cy - fs * 0.15}" class="pn" font-size="{fs * 1.1:.0f}">{no}</text>')
            s.append(f'<text x="{cx}" y="{cy + fs * 0.95}" class="ps" font-size="{fs * 0.62:.0f}">{lab}</text>')
        else:
            s.append(f'<text x="{cx}" y="{cy + fs * 0.35}" class="pn" font-size="{fs:.0f}">{no}</text>')
    s.append("</svg>")
    return "".join(s)

# ---------- схема сборки: косоугольная проекция модуля, номера деталей из раскроя
K = 0.45; CA, SA = math.cos(math.radians(35)), math.sin(math.radians(35))

def proj(x, y, z, zmax):
    d = (zmax - z) * K
    return x + d * CA, y + d * SA

def module_svg(mod):
    ids = [i for i, p in enumerate(P) if p["module"] == mod and p["mat"] != "mdf"]
    if not ids:
        return ""
    zmax = max(P[i]["box"][5] for i in ids)
    boxes = {i: P[i]["box"] for i in ids}
    def before(a, b):            # a рисуется раньше b, если a ниже по разделяющей оси
        A, B = boxes[a], boxes[b]
        if A[1] <= B[0] + 0.01: return True
        if B[1] <= A[0] + 0.01: return False
        if A[3] <= B[2] + 0.01: return True
        if B[3] <= A[2] + 0.01: return False
        if A[5] <= B[4] + 0.01: return False      # A дальше от зрителя по Z? нет: Z растёт к зрителю
        if B[5] <= A[4] + 0.01: return True
        return None
    # исправление: по Z зритель спереди (большие Z ближе), значит дальний (меньший Z) рисуем раньше
    def before_z(a, b):
        A, B = boxes[a], boxes[b]
        r = None
        if A[5] <= B[4] + 0.01: r = True
        elif B[5] <= A[4] + 0.01: r = False
        return r
    def bb(i):
        x0, x1, y0, y1, z0, z1 = boxes[i]
        pts = [proj(x, y, z, zmax) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
        return min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts)
    BB = {i: bb(i) for i in ids}
    def overl(a, b):
        A, B = BB[a], BB[b]
        return A[0] < B[1] and B[0] < A[1] and A[2] < B[3] and B[2] < A[3]
    succ = defaultdict(set); indeg = {i: 0 for i in ids}
    for ai in range(len(ids)):
        for bi in range(ai + 1, len(ids)):
            a, b = ids[ai], ids[bi]
            if not overl(a, b):
                continue
            A, B = boxes[a], boxes[b]
            r = None
            for lo, hi in ((0, 1), (2, 3), (4, 5)):
                if A[hi] <= B[lo] + 0.01: r = True; break
                if B[hi] <= A[lo] + 0.01: r = False; break
            if r is None:
                continue
            u, v = (a, b) if r else (b, a)
            if v not in succ[u]:
                succ[u].add(v); indeg[v] += 1
    order_ = []
    ready = sorted([i for i in ids if indeg[i] == 0], key=lambda i: sum(boxes[i]))
    while ready:
        u = ready.pop(0); order_.append(u)
        for v in sorted(succ[u], key=lambda i: sum(boxes[i])):
            indeg[v] -= 1
            if indeg[v] == 0:
                ready.append(v)
        ready.sort(key=lambda i: sum(boxes[i]))
    order_ += [i for i in ids if i not in order_]
    allx = [v for i in ids for v in BB[i][:2]]; ally = [v for i in ids for v in BB[i][2:]]
    X0, X1, Y0, Y1 = min(allx), max(allx), min(ally), max(ally)
    pad = 60
    W, H = X1 - X0 + 2 * pad, Y1 - Y0 + 2 * pad
    def T(pt):
        return f"{pt[0] - X0 + pad:.1f},{Y1 - pt[1] + pad:.1f}"
    out = [f'<svg viewBox="0 0 {W:.0f} {H:.0f}" class="iso" role="img" aria-label="Схема модуля {html.escape(mod)}">']
    labels = []
    for i in order_:
        p = P[i]; x0, x1, y0, y1, z0, z1 = p["box"]
        cls = {"ldsp": "f-wood", "ldsp_w": "f-ldsp", "hdf": "f-hdf", "top": "f-top", "appl": "f-appl"}[p["mat"]]
        if ": " in p["name"] or p["name"].startswith("Внутренний"):
            cls += " f-drw"
        faces = [
            [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
            [(x0, y1, z1), (x1, y1, z1), (x1, y1, z0), (x0, y1, z0)],
            [(x1, y0, z1), (x1, y0, z0), (x1, y1, z0), (x1, y1, z1)],
        ]
        for fi, f in enumerate(faces):
            pts = " ".join(T(proj(*v, zmax)) for v in f)
            out.append(f'<polygon points="{pts}" class="{cls} s{fi}"/>')
        if p["mat"] != "appl":
            c = proj((x0 + x1) / 2, (y0 + y1) / 2, z1, zmax)
            labels.append((c, part_no[i]))
    seen = set()
    for c, no in labels:
        key = (round(c[0] / 30), round(c[1] / 30), no)
        if key in seen:
            continue
        seen.add(key)
        cx, cy = c[0] - X0 + pad, Y1 - c[1] + pad
        out.append(f'<g class="tag"><circle cx="{cx:.1f}" cy="{cy:.1f}" r="27"/>'
                   f'<text x="{cx:.1f}" y="{cy + 10:.1f}">{no}</text></g>')
    out.append("</svg>")
    return "".join(out)

# ---------- шаги сборки по типам модулей
CONF = "конфирмат 7×50"
STEPS = {
 "Варочная 80": [
  "Дно ставится между боковинами: по 3 конфирмата 7×50 с каждой стороны.",
  "Передняя царга кладётся плашмя сверху спереди, задняя ставится на ребро сзади: по 2 конфирмата на конец.",
  "Сверьте диагонали корпуса (разница не больше 2 мм) и прибейте ХДФ гвоздями 2×20 с шагом 100–120 мм. ХДФ держит геометрию.",
  "Ножки 100 мм, 4 шт., саморезами 4×16 к дну, в 50 мм от углов.",
  "Направляющие 450 мм полного выдвижения, обе пары. Разметка на внутренней стороне каждой боковины до сборки, от нижнего торца боковины: нижняя направляющая низом на 34 мм (ось 56,5), верхняя низом на 394 мм (ось 416,5). Передний конец вровень с передней кромкой боковины, направляющая параллельно низу боковины.",
  "Короба ящиков 500, направляющие 450: часть направляющей на ящик крепится к боку ящика спереди, вровень с его передней стенкой. Ящик выдвигается на 450, задние 50 мм остаются в корпусе, это нормально.",
  "Ящики: бока по краям, перед и зад между ними, по 2 конфирмата на угол. Проверьте диагональ и подшейте дно ХДФ гвоздями снизу.",
  "Верхний ящик невысокий (борт 200): под варочной панелью остаётся 126 мм. Сверьте с глубиной корпуса вашей панели.",
  "Фасады ящиков крепятся саморезами 4×30 изнутри ящика, зазор между фасадами 3 мм.",
 ],
 "Ящики 60": [
  "Корпус собирается как у варочной: дно между боковинами (3 конфирмата на сторону), царги, ХДФ, 4 ножки.",
  "Нижний ящик (борт 250) на направляющих 500: низ направляющей на 34 мм от нижнего торца боковины.",
  "Верхний наружный ящик (борт 140) на направляющих 450: низ направляющей на 394 мм от нижнего торца боковины. Короб 500, направляющая крепится к нему спереди, вровень с передней стенкой.",
  "Внутренний ящик (борт 100) на своих направляющих 450, низ направляющей на 580 мм от нижнего торца боковины, прямо под столешницей. Передний конец направляющей отступает на 24 мм от кромки. Передняя стенка утоплена на 24 мм от края корпуса, чтобы за ней закрывался верхний фасад.",
  "Проверьте ход: при открытом верхнем фасаде внутренний ящик должен выдвигаться, не задевая царгу.",
  "Фасады крепятся на нижний и верхний наружные ящики, зазор 3 мм.",
 ],
 "Мойка 80": [
  "Дно между боковинами: по 3 конфирмата на сторону. Передняя и задняя царги по 2 конфирмата.",
  "Задней стенки нет. Перед установкой проверьте диагонали и закрепите корпус к соседним стяжками, чтобы он не сложился.",
  "Кромку дна и низа боковин можно дополнительно защитить от воды силиконом.",
  "4 ножки, 4 петли 110° с доводчиком (по 2 на дверцу).",
 ],
 "Пенал-духовка 60": [
  "Вентиляция: дно, крыша и обе неподвижные полки на 45 мм короче сзади (глубина 515). Ставятся вровень с передним краем боковин, сзади до стены остаётся щель 45 мм на всю ширину. Так за духовкой получается сквозной канал от цоколя до антресоли.",
  "Дно и крыша между боковинами: по 3 конфирмата на сторону.",
  "Неподвижные полки на 846 и 1462 мм по 3 конфирмата на сторону. Между ними ниша под духовку 568 × 600, до стены 560.",
  "ХДФ двумя частями: ниже 858 и выше 1464, прибивается к боковинам. За духовкой стенки нет, там канал и розетка.",
  "4 ножки. Съёмные полки на полкодержателях (4 на полку), отступают от стены на 50 мм, чтобы не перекрывать канал.",
  "Петли: нижний фасад 2, фасад над духовкой 2.",
  "Духовку ставят после установки пенала на место, крепят саморезами через её рамку к боковинам.",
 ],
 "Пенал-шкаф 60": [
  "Дно и крыша между боковинами: по 3 конфирмата на сторону.",
  "Неподвижные полки на 843 и 1600 мм по 3 конфирмата на сторону. Полка 1600 держит корпус за длинной дверцей.",
  "ХДФ одним листом 2256 × 596, гвозди с шагом 100–120 мм.",
  "4 ножки, съёмные полки на полкодержателях.",
  "Петли: нижний фасад 2, верхний фасад 1497 мм 4 петли. Закажите его с выпрямителем фасада.",
 ],
 "Антресоль 60 (1)": [
  "Дно и крыша между боковинами: по 3 конфирмата на сторону, ХДФ сзади.",
  "Антресоль ставится на крышу пенала-духовки и стягивается с ней 4 саморезами 4×30 снизу через крышу пенала.",
  "1 съёмная полка, 2 петли.",
  "Вентиляция: дно и крыша на 45 мм короче сзади, щели совпадают со щелью в крыше пенала. Тёплый воздух уходит наверх за верхний добор. Съёмная полка отступает от стены на 50 мм.",
 ],
 "Антресоль 60 (2)": [
  "Так же, как первая антресоль, ставится на пенал-шкаф.",
  "Обе антресоли между собой стягиваются межсекционными стяжками (2 шт.).",
 ],
 "Навесной 80 с вытяжкой": [
  "Крыша и полка 1760 между боковинами по 2 конфирмата на сторону. В крыше и полке 1760 отверстие Ø160 под трубу, центр на 154 мм от задней кромки корпуса (с учётом ХДФ: 158 от стены).",
  "Две половины дна 135,5 × 300 крепятся к боковинам по 2 конфирмата. Между ними зазор 497 мм на всю глубину.",
  "Стойки короба ставятся на половины дна вплотную к краю зазора, саморезами 4×40 снизу через дно и сверху через полку 1760. Стойки и полка связывают половины дна между собой.",
  "ХДФ сзади, проверив диагонали. Навесы 2 шт. в верхние углы.",
  "Вытяжку заводят снизу в зазор: её нижняя панель ложится на половины дна, крепится саморезами из комплекта.",
  "Панель короба ставится последней, на уголках к стойкам, чтобы её можно было снять.",
  "Съёмные полки с отверстием Ø160, по 4 полкодержателя. Петли: 4 на дверцу.",
 ],
 "Навесной 80 (1)": [
  "Дно, крыша и неподвижная полка 1994 между боковинами: по 2 конфирмата на сторону.",
  "Проверьте диагонали и прибейте ХДФ.",
  "Навесы регулируемые, 2 шт., в верхние углы корпуса.",
  "3 съёмные полки на полкодержателях. Петли: 4 на дверцу 1357 мм.",
 ],
 "Навесной 80 (2)": ["Так же, как навесной 80 (1)."],
 "Навесной 40": ["Так же, как навесной 80 (1), одна дверца на 4 петлях."],
 "Доборы": [
  "Каждый добор заранее собирается с опорой в уголок (Г-образно): шканты 8×30 с клеем или мебельные уголки изнутри.",
  "Верхний добор над навесными из двух частей, стык на 1660 (над стыком навесных). Его опора тоже из двух частей со стыком на 860, она перекрывает стык добора.",
  "Узел крепится саморезами 4×30 изнутри шкафа через боковину или крышу. Снаружи крепежа не видно.",
  "Перед креплением добор подрезают по стене или потолку, если они неровные.",
  "В верхнем доборе над пеналом-духовкой вырез 500 × 30 под вентрешётку (2910–3410 мм от левой стены, 15 мм от потолка). Через неё выходит горячий воздух из канала за духовкой, не закрывайте её.",
 ],
 "Опоры доборов": ["Ставятся вместе с доборами, см. выше."],
 "Цоколь": ["Цоколь крепится на клипсы к передним ножкам, стык двух частей на 2060.", "В правой части цоколя под пеналом-духовкой вырез 500 × 60 под вентрешётку (от 2910 до 3410 мм от левой стены, по высоте 18–78 мм). Через неё к каналу за духовкой идёт холодный воздух."],
 "Столешница": [
  "Столешница 2860 × 600 × 38, берётся длиной 3000/3050 и подрезается. Торец у стены и у пенала закрывается торцевой планкой или кромкой.",
  "Вырезы под мойку и варочную по шаблонам из инструкций техники. Срезы обработайте силиконом.",
  "Крепится к передним царгам саморезами 4×30 снизу, через каждые 300–400 мм.",
 ],
}
INSTALL = [
 "Разметьте на стене уровень пола под ножки, линию верха столешницы 858 мм и низа навесных 1460 мм.",
 "Поставьте пеналы и нижние корпуса на ножки, выставьте по уровню. Стяните соседние корпуса межсекционными стяжками, по 4 на пару.",
 "Поставьте антресоли на пеналы. Пеналы с антресолями закрепите к стене уголками.",
 "Уложите и закрепите столешницу, подключите мойку и варочную.",
 "Закрепите монтажную шину для навесов на стене. Высоту шины считают по инструкции навесов так, чтобы низ навесных был на 1460 мм.",
 "Повесьте навесные, выставьте их навесами и стяните между собой.",
 "Установите вытяжку и трубу в навесной с вытяжкой, затем панель короба.",
 "Поставьте доборы с опорами: сначала боковые, потом верхние.",
 "Навесьте фасады, отрегулируйте петли и ящики, зазоры 3 мм. Поставьте цоколь.",
]

# ---------- фурнитура (подсчёт по деталям)
conf = 0; shelf_pins = 0; hinges = 0
for i, p in enumerate(P):
    n, k, mat = p["name"], p["kind"], p["mat"]
    dx, dy, dz = dims(p)
    if mat.startswith("ldsp") and k == "H" and not n.startswith(("Полка съёмная", "Опора")) and ": " not in n:
        conf += 2 * (3 if dz >= 450 else 2) if not n.startswith("Дно лев") and not n.startswith("Дно прав") else 2
    if n.startswith("Царга задняя"):
        conf += 4
    if n.startswith("Полка съёмная"):
        shelf_pins += 4
    if mat == "mdf" and p.get("open", {}).get("t") == "door":
        hinges += 2 if dy <= 900 else (3 if dy <= 1200 else 4)
drawers = sorted({p["open"]["g"] for p in P if p.get("open", {}).get("t") == "drawer" and p["mat"] != "mdf"})
conf += 8 * len(drawers)
HW = [
 ("Конфирмат 7×50", f"{math.ceil(conf * 1.1)} шт.", f"по расчёту {conf} + 10% запас"),
 ("Петля накладная 110° с доводчиком", f"{hinges} шт.", "по 2 на дверцу до 900 мм, 4 на высокие"),
 ("Направляющие полного выдвижения 500 мм, с доводчиком", "1 пара", "нижний ящик «Ящики 60»"),
 ("Направляющие полного выдвижения 450 мм, с доводчиком", "4 пары", "2 ящика варочной, верхний и внутренний ящики «Ящики 60»"),
 ("Полкодержатель", f"{shelf_pins} шт.", "по 4 на съёмную полку"),
 ("Ножка регулируемая 100 мм", "20 шт.", "по 4 на 3 нижних корпуса и 2 пенала"),
 ("Клипса цоколя", "10 шт.", "на передние ножки"),
 ("Навес регулируемый для навесных", "8 шт.", "по 2 на 4 навесных"),
 ("Монтажная шина", "3 м", "навесные стоят на длине 2800"),
 ("Стяжка межсекционная", "24 шт.", "нижние, пеналы, антресоли, навесные"),
 ("Выпрямитель фасада", "1 шт.", "фасад пенала-шкафа 1497 мм"),
 ("Вентрешётка 500×60 для цоколя", "1 шт.", "под пеналом-духовкой, в цвет цоколя"),
 ("Вентрешётка 500×30 для верхнего добора", "1 шт.", "над пеналом-духовкой, выход горячего воздуха"),
 ("Шкант 8×30 + клей ПВА", "40 шт.", "сборка доборов с опорами"),
 ("Саморезы 4×16, 4×30, 4×40", "по 1 уп.", "ножки, фасады, доборы, столешница"),
 ("Гвозди 2×20 или скобы для ХДФ", "1 уп.", "задние стенки и дно ящиков"),
]

# ---------- CSV в распил
with open("raskroy_pila.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f, delimiter=";")
    w.writerow(["№", "Материал", "Длина в распил", "Ширина в распил", "Кол-во", "Кромка 1 мм", "Чистовой размер (с кромкой)", "Модуль", "Деталь"])
    for r in rows:
        if r["mat"] in ("ldsp", "ldsp_w", "hdf"):
            w.writerow([r["no"], MATN[r["mat"]], g(r["L"]), g(r["W"]), r["qty"], r["e2"], f'{g(r["L0"])}×{g(r["W0"])}', r["module"], r["name"]])

# ---------- HTML
E = html.escape
def table(mat, edge=True):
    h = ['<div class="tw"><table><thead><tr><th>№</th><th>Модуль</th><th>Деталь</th>'
         '<th class="n">Длина в распил</th><th class="n">Ширина в распил</th><th class="n">Шт.</th>']
    if edge:
        h.append('<th>Кромка 1 мм</th><th class="n">Чистовой</th>')
    h.append('</tr></thead><tbody>')
    for r in rows:
        if r["mat"] != mat:
            continue
        h.append(f'<tr><td class="no">{r["no"]}</td><td>{E(r["module"])}</td><td>{E(r["name"])}</td>'
                 f'<td class="n">{g(r["L"])}</td><td class="n">{g(r["W"])}</td><td class="n">{r["qty"]}</td>')
        if edge:
            h.append(f'<td class="e2">{r["e2"]}</td><td class="n">{g(r["L0"])}×{g(r["W0"])}</td>')
        h.append('</tr>')
    h.append('</tbody></table></div>')
    return "".join(h)

def area(mat):
    return sum(r["L"] * r["W"] * r["qty"] for r in rows if r["mat"] == mat) / 1e6

def sheets_html(nst, fill):
    h = ['<div class="sheets">']
    for k, (items, eff) in enumerate(nst, 1):
        h.append(f'<figure><figcaption><b>Лист {k}</b><span>{len(items)} дет. · заполнение {eff * 100:.0f}%</span></figcaption>'
                 f'{sheet_svg(items, fill, "")}</figure>')
    h.append('</div>')
    return "".join(h)

mods = list(OrderedDict.fromkeys(p["module"] for p in P))
cards = []
for m in mods:
    if m in ("Опоры доборов",):
        continue
    svg = module_svg(m) if m not in ("Доборы", "Цоколь", "Столешница") else ""
    steps = "".join(f"<li>{E(s)}</li>" for s in STEPS.get(m, []))
    nums = sorted({part_no[i] for i, p in enumerate(P) if p["module"] == m and p["mat"] != "appl"})
    rng = f"детали {nums[0]}–{nums[-1]}" if nums else ""
    cards.append(f'<article class="mod{" wide" if not svg else ""}"><header><h3>{E(m)}</h3><span>{len(nums)} поз.</span></header>'
                 f'{f"<div class=fig>{svg}</div>" if svg else ""}<ol>{steps}</ol></article>')

n_wood, n_white, n_hdf = len(nest_wood), len(nest_white), len(nest_hdf)
mdf_rows = [r for r in rows if r["mat"] == "mdf"]
page = f"""<title>Раскрой кухни 4120</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;600&display=swap">
<style>
/* Чертёжный лист: светлая бумага, графитовые линии, кромка 1 мм выделена охрой */
:root {{
  --paper:#f6f7f5; --card:#ffffff; --ink:#1f2a2e; --mute:#5d6a6f; --rule:#d5dbd9;
  --ldsp:#eceae4; --ldsp-s:#d7d4cc; --wood:#c49a6c; --wood-s:#a87f55; --hdf:#d8c3a5; --hdf-s:#c2a983; --top:#8a6a4c;
  --accent:#b5651d; --tag:#1f2a2e; --tag-fg:#ffffff;
  --sans:"IBM Plex Sans", "Segoe UI", system-ui, sans-serif; --mono:"IBM Plex Mono", ui-monospace, Consolas, monospace;
}}
@media (prefers-color-scheme: dark) {{ :root:not([data-theme="light"]) {{
  --paper:#161b1d; --card:#1e2427; --ink:#e4e9e7; --mute:#9aa6aa; --rule:#333d41;
  --ldsp:#5a5f61; --ldsp-s:#474c4e; --wood:#8a6644; --wood-s:#6f5236; --hdf:#6b5a44; --hdf-s:#57483a; --top:#6e5540;
  --accent:#e09a55; --tag:#e4e9e7; --tag-fg:#161b1d; color-scheme:dark; }} }}
:root[data-theme="dark"] {{
  --paper:#161b1d; --card:#1e2427; --ink:#e4e9e7; --mute:#9aa6aa; --rule:#333d41;
  --ldsp:#5a5f61; --ldsp-s:#474c4e; --wood:#8a6644; --wood-s:#6f5236; --hdf:#6b5a44; --hdf-s:#57483a; --top:#6e5540;
  --accent:#e09a55; --tag:#e4e9e7; --tag-fg:#161b1d; color-scheme:dark; }}
body {{ background:var(--paper); color:var(--ink); font:15px/1.55 var(--sans); }}
.wrap {{ max-width:1180px; margin:0 auto; padding-block:28px 64px;
  padding-left:max(16px, env(safe-area-inset-left, 0px)); padding-right:max(16px, env(safe-area-inset-right, 0px)); }}
h1 {{ font-size:30px; line-height:1.15; margin:0 0 6px; letter-spacing:-.01em; text-wrap:balance; }}
h2 {{ font-size:21px; margin:44px 0 6px; padding-top:18px; border-top:2px solid var(--ink); text-wrap:balance; }}
h3 {{ font-size:16px; margin:0; }}
.lead {{ color:var(--mute); max-width:68ch; margin:0; }}
.sum {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(160px, 1fr)); gap:1px; background:var(--rule);
  border:1px solid var(--rule); margin:22px 0 0; }}
.sum div {{ background:var(--card); padding:12px 14px; }}
.sum b {{ display:block; font:600 24px/1.1 var(--mono); font-variant-numeric:tabular-nums; }}
.sum span {{ color:var(--mute); font-size:13px; }}
.note {{ color:var(--mute); font-size:14px; max-width:75ch; }}
.tw {{ overflow-x:auto; border:1px solid var(--rule); background:var(--card); margin-top:12px; }}
table {{ border-collapse:collapse; width:100%; font-size:14px; }}
th, td {{ padding:6px 10px; border-bottom:1px solid var(--rule); text-align:left; vertical-align:top; }}
th {{ font-size:12px; text-transform:uppercase; letter-spacing:.05em; color:var(--mute); font-weight:600; white-space:nowrap; }}
td.n, th.n {{ text-align:right; font-family:var(--mono); font-variant-numeric:tabular-nums; white-space:nowrap; }}
td.no {{ font:600 14px var(--mono); }}
td.e2 {{ color:var(--accent); font:600 13px var(--mono); white-space:nowrap; }}
td.e04 {{ font:13px var(--mono); white-space:nowrap; }}
.sheets {{ display:grid; grid-template-columns:repeat(auto-fill, minmax(min(100%, 520px), 1fr)); gap:18px; margin-top:16px; }}
figure {{ margin:0; background:var(--card); border:1px solid var(--rule); padding:10px; min-width:0; }}
figcaption {{ display:flex; justify-content:space-between; gap:8px; font-size:13px; color:var(--mute); margin-bottom:6px; }}
figcaption b {{ color:var(--ink); }}
svg.sheet {{ width:100%; height:auto; display:block; }}
.sh-bg {{ fill:none; stroke:var(--mute); stroke-width:4; stroke-dasharray:24 14; }}
.pc {{ stroke:var(--ink); stroke-width:3; }}
.pc.l {{ fill:var(--ldsp); }} .pc.w {{ fill:var(--wood); }} .pc.h {{ fill:var(--hdf); }}
.pn {{ fill:var(--ink); font-family:var(--mono); font-weight:600; text-anchor:middle; }}
.ps {{ fill:var(--mute); font-family:var(--mono); text-anchor:middle; }}
.mods {{ display:grid; grid-template-columns:repeat(auto-fill, minmax(min(100%, 340px), 1fr)); gap:18px; margin-top:16px; }}
.mod {{ background:var(--card); border:1px solid var(--rule); padding:14px; display:flex; flex-direction:column; gap:10px; min-width:0; }}
.mod header {{ display:flex; justify-content:space-between; align-items:baseline; gap:8px; }}
.mod header span {{ color:var(--mute); font:12px var(--mono); }}
.mod ol {{ margin:0; padding-left:20px; font-size:14px; display:grid; gap:4px; }}
.fig {{ background:var(--paper); border:1px solid var(--rule); padding:6px; }}
svg.iso {{ width:100%; height:auto; max-height:420px; display:block; }}
.f-ldsp {{ fill:var(--ldsp); stroke:var(--ink); stroke-width:2.5; stroke-linejoin:round; }}
.f-ldsp.s1 {{ fill:var(--ldsp-s); }} .f-ldsp.s2 {{ fill:var(--ldsp-s); }}
.f-wood {{ fill:var(--wood); stroke:var(--ink); stroke-width:2.5; stroke-linejoin:round; }}
.f-wood.s1, .f-wood.s2 {{ fill:var(--wood-s); }}
.f-hdf {{ fill:var(--hdf); stroke:var(--ink); stroke-width:2; opacity:.55; }}
.f-top {{ fill:var(--top); stroke:var(--ink); stroke-width:2.5; }}
.f-appl {{ fill:var(--mute); stroke:var(--ink); stroke-width:2; opacity:.6; }}
.f-drw {{ stroke-dasharray:10 6; }}
.tag circle {{ fill:var(--tag); }}
.tag text {{ fill:var(--tag-fg); font:600 28px var(--mono); text-anchor:middle; }}
.install {{ margin:12px 0 0; padding-left:22px; display:grid; gap:6px; max-width:80ch; }}
.legend {{ display:flex; flex-wrap:wrap; gap:16px; font-size:13px; color:var(--mute); margin-top:10px; }}
.legend i {{ display:inline-block; width:14px; height:14px; vertical-align:-2px; margin-right:6px; border:1px solid var(--ink); }}
</style>
<div class="wrap">
<h1>Раскрой и сборка кухни 4120</h1>
<p class="lead">Все размеры в миллиметрах. Детали ЛДСП даны <b>в распил</b>, то есть без кромки: кромка 1 мм вычтена (Д1 — минус 1 из ширины, Ш1 — минус 1 из длины). Рядом для проверки чистовой размер с кромкой. ХДФ, фасады и столешница без кромки, их размер распила равен готовому. Номер детали один и тот же в таблице, на картах листов и на схемах сборки.</p>
<div class="sum">
 <div><b>{n_white}</b><span>листа ЛДСП 16 белой ({SHEET_L}×{SHEET_W}), навесные</span></div>
 <div><b>{n_wood}</b><span>листов ЛДСП 16 под дерево, остальные корпуса</span></div>
 <div><b>{n_hdf}</b><span>листа ХДФ 4 ({SHEET_L}×{SHEET_W})</span></div>
 <div><b>{edge_m['ldsp_w'] * 1.1:.0f} м</b><span>кромки 1 мм белой, с запасом 10%</span></div>
 <div><b>{edge_m['ldsp'] * 1.1:.0f} м</b><span>кромки 1 мм под дерево, с запасом 10%</span></div>
 <div><b>{area('mdf'):.1f} м²</b><span>фасадов и доборов МДФ, {sum(r['qty'] for r in mdf_rows)} шт.</span></div>
</div>

<h2>1. ЛДСП 16 мм</h2>
<p class="note">Два декора: <b>белая</b> на навесные шкафы и опоры их доборов, <b>под дерево</b> на все остальные корпуса (нижние, пеналы, антресоли, ящики, остальные опоры). Кромка в цвет декора. Обозначения кромки: Д1 одна длинная сторона, Ш1 одна короткая, Д2 Ш2 по периметру. Кромка везде 1 мм ПВХ: на передних торцах корпусов и полок, на верхних краях ящиков и на передних царгах. Задние и скрытые торцы без кромки.</p>
<h3 style="margin-top:22px">1а. ЛДСП белая, площадь {area('ldsp_w'):.1f} м²</h3>
{table('ldsp_w')}
{sheets_html(nest_white, "l")}
<h3 style="margin-top:28px">1б. ЛДСП под дерево, площадь {area('ldsp'):.1f} м²</h3>
<p class="note">Текстура идёт вдоль первого размера (длины) детали: у боковин вертикально, у полок, дна и царг слева направо. Поэтому на картах детали не поворачиваются, длина детали вдоль длины листа. Скажите это цеху.</p>
{table('ldsp')}
{sheets_html(nest_wood, "w")}
<p class="note">Карты листов — ориентир для подсчёта: обпил по {TRIM} мм с каждого края, пропил {KERF} мм. Точную карту сделает программа цеха.</p>

<h2>2. ХДФ 4 мм</h2>
<p class="note">Задние стенки и днища ящиков. Площадь {area('hdf'):.1f} м².</p>
{table('hdf', False)}
{sheets_html(nest_hdf, "h")}

<h2>3. Фасады и доборы МДФ 18 мм</h2>
<p class="note">Заказываются в фасадном цеху по этим размерам. Покрытие одинаковое с обеих сторон. Фасаду пенала-шкафа 1497 мм нужен выпрямитель. Верхний добор над навесными из двух частей: целиком 2860 не помещается в лист 2800.</p>
{table('mdf', False)}

<h2>4. Столешница</h2>
{table('top', False)}

<h2>5. Фурнитура</h2>
<div class="tw"><table><thead><tr><th>Что</th><th class="n">Кол-во</th><th>Откуда</th></tr></thead><tbody>
{''.join(f'<tr><td>{E(a)}</td><td class="n">{E(b)}</td><td>{E(c)}</td></tr>' for a, b, c in HW)}
</tbody></table></div>

<h2>6. Схема сборки</h2>
<p class="note">На схемах фасады сняты, в кружках номера деталей из таблиц. Пунктир — ящики.</p>
<div class="legend"><span><i style="background:var(--ldsp)"></i>ЛДСП белая</span><span><i style="background:var(--wood)"></i>ЛДСП под дерево</span><span><i style="background:var(--hdf)"></i>ХДФ</span><span><i style="background:var(--mute)"></i>техника</span></div>
<h3 style="margin-top:18px">Порядок установки на месте</h3>
<ol class="install">{''.join(f'<li>{E(s)}</li>' for s in INSTALL)}</ol>
<div class="mods">{''.join(cards)}</div>
</div>
"""
open("raskroy.html", "w", encoding="utf-8").write(page)
print("белая", n_white, [f"{e*100:.0f}%" for _, e in nest_white], "дерево", n_wood, [f"{e*100:.0f}%" for _, e in nest_wood], "ХДФ", n_hdf, [f"{e*100:.0f}%" for _, e in nest_hdf])
print("кромка бел", round(edge_m['ldsp_w'], 1), "дер", round(edge_m['ldsp'], 1), "конф", conf, "петли", hinges, "полкодерж", shelf_pins, "ящики", len(drawers))
print("строк", len(rows))

# ---------- отдельная страница: только схема сборки
import re
STYLE = re.search(r"<style>.*?</style>", page, re.S).group(0)
STYLE = STYLE.replace("</style>", """
.mod .tw {{ margin-top:0; }}
.mod table {{ font-size:13px; }}
.mod th, .mod td {{ padding:4px 8px; }}
.toc {{ display:flex; flex-wrap:wrap; gap:6px 14px; margin-top:16px; font-size:14px; }}
.toc a {{ color:var(--ink); }}
.mod {{ scroll-margin-top:16px; }}
@media print {{ .mod {{ break-inside:avoid; }} h2 {{ break-after:avoid; }} }}
</style>""".replace("{{", "{").replace("}}", "}"))
MATS = {"ldsp": "дерево", "ldsp_w": "белая", "hdf": "ХДФ", "mdf": "МДФ", "top": "столешн."}
def mod_parts(ms):
    rs = [r for r in rows if r["module"] in ms]
    if not rs:
        return ""
    body = "".join(f'<tr><td class="no">{r["no"]}</td><td>{E(r["name"])}</td><td class="n">{g(r["L0"])}×{g(r["W0"])}</td>'
                   f'<td class="n">{r["qty"]}</td><td>{MATS[r["mat"]]}</td></tr>' for r in rs)
    return ('<div class="tw"><table><thead><tr><th>№</th><th>Деталь</th><th class="n">Размер</th><th class="n">Шт.</th>'
            f'<th>Материал</th></tr></thead><tbody>{body}</tbody></table></div>')
scards, toc = [], []
for k, m in enumerate([m for m in mods if m != "Опоры доборов"], 1):
    svg = module_svg(m) if m not in ("Доборы", "Цоколь", "Столешница") else ""
    ms = (m, "Опоры доборов") if m == "Доборы" else (m,)
    steps = "".join(f"<li>{E(s)}</li>" for s in STEPS.get(m, []) + (STEPS.get("Опоры доборов", []) if m == "Доборы" else []))
    toc.append(f'<a href="#m{k}">{E(m)}</a>')
    scards.append(f'<article class="mod" id="m{k}"><header><h3>{k}. {E(m)}</h3></header>'
                  f'{f"<div class=fig>{svg}</div>" if svg else ""}<ol>{steps}</ol>{mod_parts(ms)}</article>')
sb = f"""<title>Схема сборки кухни 4120</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;600&display=swap">
{STYLE}
<div class="wrap">
<h1>Схема сборки кухни 4120</h1>
<p class="lead">Сначала каждый корпус собирают на полу по его карточке, потом ставят на место в порядке из раздела 3. На схемах фасады сняты, в кружках номера деталей. Номера те же, что в раскрое и на наклейках цеха. Размеры в таблицах чистовые, с кромкой.</p>
<div class="legend"><span><i style="background:var(--ldsp)"></i>ЛДСП белая</span><span><i style="background:var(--wood)"></i>ЛДСП под дерево</span><span><i style="background:var(--hdf)"></i>ХДФ</span><span><i style="background:var(--mute)"></i>техника</span><span>пунктир — ящики</span></div>
<nav class="toc">{''.join(toc)}</nav>

<h2>1. Фурнитура и крепёж</h2>
<div class="tw"><table><thead><tr><th>Что</th><th class="n">Кол-во</th><th>Куда</th></tr></thead><tbody>
{''.join(f'<tr><td>{E(a)}</td><td class="n">{E(b)}</td><td>{E(c)}</td></tr>' for a, b, c in HW)}
</tbody></table></div>

<h2>2. Сборка корпусов</h2>
<div class="mods">{''.join(scards)}</div>

<h2>3. Установка на месте</h2>
<ol class="install">{''.join(f'<li>{E(s)}</li>' for s in INSTALL)}</ol>
</div>
"""
open("sborka.html", "w", encoding="utf-8").write(sb)
print("сборка: модулей", len(scards))
