# -*- coding: utf-8 -*-
"""Раскрой в Excel: kitchen_raskroy.xlsx.
Берёт детали и раскладку листов из gen_raskroy.py (он же пересобирает raskroy.html и raskroy_pila.csv)."""
import math
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.comments import Comment

import gen_raskroy as R

FONT = "Arial"
f_norm = Font(name=FONT, size=10)
f_bold = Font(name=FONT, size=10, bold=True)
f_head = Font(name=FONT, size=10, bold=True, color="FFFFFF")
f_title = Font(name=FONT, size=14, bold=True)
f_note = Font(name=FONT, size=9, italic=True, color="555555")
f_input = Font(name=FONT, size=10, color="0000FF")      # введённые размеры — синие
fill_head = PatternFill("solid", fgColor="2F3B40")
fill_total = PatternFill("solid", fgColor="E8EBEA")
thin = Side(style="thin", color="9AA4A6")
box = Border(left=thin, right=thin, top=thin, bottom=thin)
center = Alignment(horizontal="center", vertical="center", wrap_text=True)

wb = Workbook()
ws0 = wb.active
ws0.title = "Сводка"

def edge_mm(r):
    p = R.P[r["parts"][0]]
    return round(sum(ln for ln, _ in R.edges(p)), 1)

def table_sheet(title, mats, heading, note, edge=True):
    ws = wb.create_sheet(title)
    ws["A1"] = heading; ws["A1"].font = f_title
    ws["A2"] = note; ws["A2"].font = f_note
    heads = ["№", "Модуль", "Деталь", "Материал", "Длина в распил, мм", "Ширина в распил, мм", "Кол-во", "Площадь, м²"]
    if edge:
        heads += ["Кромка 2 мм", "Кромка на 1 дет., мм", "Кромка всего, м", "Чистовой размер (с кромкой)"]
    for c, h in enumerate(heads, 1):
        cell = ws.cell(row=4, column=c, value=h)
        cell.font = f_head; cell.fill = fill_head; cell.alignment = center; cell.border = box
    r0 = 5
    rr = r0
    for r in R.rows:
        if r["mat"] not in mats:
            continue
        vals = [r["no"], r["module"], r["name"], R.MATN[r["mat"]], r["L"], r["W"], r["qty"]]
        for c, v in enumerate(vals, 1):
            cell = ws.cell(row=rr, column=c, value=v)
            cell.font = f_input if c in (5, 6, 7) else f_norm
            cell.border = box
        ws.cell(row=rr, column=8, value=f"=E{rr}*F{rr}*G{rr}/1000000").number_format = "0.000"
        ws.cell(row=rr, column=8).font = f_norm; ws.cell(row=rr, column=8).border = box
        if edge:
            ws.cell(row=rr, column=9, value=r["e2"]).font = f_norm
            ws.cell(row=rr, column=10, value=edge_mm(r)).font = f_input
            ws.cell(row=rr, column=11, value=f"=G{rr}*J{rr}/1000").number_format = "0.00"
            ws.cell(row=rr, column=12, value=f'{R.g(r["L0"])}×{R.g(r["W0"])}').font = f_norm
            for c in (9, 10, 11, 12):
                ws.cell(row=rr, column=c).border = box
            ws.cell(row=rr, column=11).font = f_norm
        for c in (5, 6):
            ws.cell(row=rr, column=c).number_format = "0.#"
        rr += 1
    last = rr - 1
    ws.cell(row=rr, column=3, value="Итого").font = f_bold
    ws.cell(row=rr, column=7, value=f"=SUM(G{r0}:G{last})")
    ws.cell(row=rr, column=8, value=f"=SUM(H{r0}:H{last})").number_format = "0.00"
    if edge:
        ws.cell(row=rr, column=11, value=f"=SUM(K{r0}:K{last})").number_format = "0.0"
    for c in range(1, len(heads) + 1):
        cell = ws.cell(row=rr, column=c)
        cell.fill = fill_total; cell.border = box
        if cell.font != f_bold:
            cell.font = f_bold
    widths = [5, 24, 46, 20, 12, 12, 8, 12, 12, 13, 13, 18]
    for i, w in enumerate(widths[:len(heads)], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A5"
    return ws, rr

note_size = ("Размеры в распил, в мм, без кромки: кромка 2 мм уже вычтена (Д1 — минус 2 из ширины, Ш1 — минус 2 из длины). "
             "Последний столбец — чистовой размер с кромкой, для проверки. Синим — размеры из модели; площадь и итоги считаются формулами.")
ws_w, tw = table_sheet("ЛДСП белая", ("ldsp_w",), "ЛДСП 16 белая — навесные шкафы", note_size)
ws_d, td = table_sheet("ЛДСП дерево", ("ldsp",), "ЛДСП 16 под дерево — нижние, пеналы, антресоли, ящики",
                       note_size + " Текстура вдоль длины детали: при раскрое не поворачивать.")
ws_h, th = table_sheet("ХДФ", ("hdf",), "ХДФ 4 мм — задние стенки и днища ящиков", note_size, edge=False)
ws_f, tf = table_sheet("Фасады МДФ", ("mdf",), "Фасады, доборы и цоколь — МДФ 18 мм",
                       "Заказываются в фасадном цеху. Покрытие одинаковое с обеих сторон. Зазор между фасадами 3 мм уже учтён. "
                       "Фасаду пенала-шкафа 1497 мм нужен выпрямитель. Верхний добор над навесными из двух частей (стык на 1660).",
                       edge=False)
ws_t, tt = table_sheet("Столешница", ("top",), "Столешница 38 мм",
                       "Покупается длиной 3000/3050 и подрезается до 2860. Вырезы под мойку и варочную — по шаблонам из инструкций техники.",
                       edge=False)

# ---------- фурнитура
ws_hw = wb.create_sheet("Фурнитура")
ws_hw["A1"] = "Фурнитура и крепёж"; ws_hw["A1"].font = f_title
for c, h in enumerate(["Что", "Кол-во", "Откуда"], 1):
    cell = ws_hw.cell(row=3, column=c, value=h); cell.font = f_head; cell.fill = fill_head; cell.border = box
for i, (a, b, c) in enumerate(R.HW, 4):
    for j, v in enumerate((a, b, c), 1):
        cell = ws_hw.cell(row=i, column=j, value=v); cell.font = f_norm; cell.border = box
ws_hw.column_dimensions["A"].width = 50; ws_hw.column_dimensions["B"].width = 12; ws_hw.column_dimensions["C"].width = 50

# ---------- карты листов: клетка = 20 мм
G = 20
COLS = math.ceil(R.SHEET_L / G)          # 140
ROWS_ = math.ceil(R.SHEET_W / G)         # 104
COLORS = {"ldsp_w": "F1F0EB", "ldsp": "C9A273", "hdf": "DCC7A8"}
waste = PatternFill("solid", fgColor="FFFFFF")
edge_side = Side(style="thin", color="1F2A2E")
outline = Side(style="medium", color="1F2A2E")

def map_sheet(title, nst, mat, label):
    ws = wb.create_sheet(title)
    ws.sheet_view.zoomScale = 60
    ws.column_dimensions["A"].width = 2
    for c in range(2, COLS + 3):
        ws.column_dimensions[get_column_letter(c)].width = 1.6
    pfill = PatternFill("solid", fgColor=COLORS[mat])
    row = 1
    ws.cell(row=row, column=2, value=f"Карта раскроя: {label}. Лист {R.SHEET_L}×{R.SHEET_W}, клетка = {G} мм, "
            f"обпил {R.TRIM} мм, пропил {R.KERF} мм. Номер на детали = № в таблице.").font = f_bold
    row += 2
    for k, (items, eff) in enumerate(nst, 1):
        ws.cell(row=row, column=2, value=f"Лист {k} — {len(items)} дет., заполнение {eff * 100:.0f}%").font = f_bold
        row += 1
        top = row
        for rr in range(top, top + ROWS_):
            ws.row_dimensions[rr].height = 9
        # контур листа
        for c in range(2, 2 + COLS):
            ws.cell(row=top, column=c).border = Border(top=outline)
            ws.cell(row=top + ROWS_ - 1, column=c).border = Border(bottom=outline)
        for rr in range(top, top + ROWS_):
            l = ws.cell(row=rr, column=2); l.border = Border(left=outline, top=l.border.top, bottom=l.border.bottom)
            r_ = ws.cell(row=rr, column=1 + COLS); r_.border = Border(right=outline, top=r_.border.top, bottom=r_.border.bottom)
        for x, y, L, W, no in items:
            X0, Y0 = x + R.TRIM, y + R.TRIM
            c0 = 2 + int(X0 // G); c1 = 2 + int((X0 + L) // G) - 1
            r0_ = top + int(Y0 // G); r1 = top + int((Y0 + W) // G) - 1
            c1 = max(c1, c0); r1 = max(r1, r0_)
            for rr in range(r0_, r1 + 1):
                for cc in range(c0, c1 + 1):
                    cell = ws.cell(row=rr, column=cc)
                    cell.fill = pfill
                    cell.border = Border(left=edge_side if cc == c0 else None, right=edge_side if cc == c1 else None,
                                         top=edge_side if rr == r0_ else None, bottom=edge_side if rr == r1 else None)
            ws.merge_cells(start_row=r0_, start_column=c0, end_row=r1, end_column=c1)
            a = ws.cell(row=r0_, column=c0)
            lab = f"№{no}  {R.g(L)}×{R.g(W)}" if (c1 - c0) >= 12 and (r1 - r0_) >= 3 else f"{no}"
            a.value = lab
            a.font = Font(name=FONT, size=9 if lab.startswith("№") else 7, bold=True)
            a.alignment = center
        row = top + ROWS_ + 3
    return ws

map_sheet("Карта ЛДСП белая", R.nest_white, "ldsp_w", "ЛДСП 16 белая")
map_sheet("Карта ЛДСП дерево", R.nest_wood, "ldsp", "ЛДСП 16 под дерево (детали не поворачиваются)")
map_sheet("Карта ХДФ", R.nest_hdf, "hdf", "ХДФ 4 мм")

# ---------- сводка (формулы ссылаются на листы)
ws0["A1"] = "Кухня 4120 — раскрой"; ws0["A1"].font = f_title
ws0["A2"] = "Итоги считаются формулами из листов. Число листов — по картам раскроя (ориентир, точную карту сделает цех)."
ws0["A2"].font = f_note
for c, h in enumerate(["Материал", "Деталей, шт.", "Площадь, м²", "Листов", "Кромка 2 мм с запасом 10%, м"], 1):
    cell = ws0.cell(row=4, column=c, value=h); cell.font = f_head; cell.fill = fill_head; cell.alignment = center; cell.border = box
summary = [
    ("ЛДСП 16 белая", "'ЛДСП белая'", tw, len(R.nest_white), True),
    ("ЛДСП 16 под дерево", "'ЛДСП дерево'", td, len(R.nest_wood), True),
    ("ХДФ 4", "ХДФ", th, len(R.nest_hdf), False),
    ("МДФ 18: фасады, доборы, цоколь", "'Фасады МДФ'", tf, None, False),
    ("Столешница 38", "Столешница", tt, None, False),
]
for i, (name, sh, trow, sheets, has_edge) in enumerate(summary, 5):
    ws0.cell(row=i, column=1, value=name)
    ws0.cell(row=i, column=2, value=f"={sh}!G{trow}")
    ws0.cell(row=i, column=3, value=f"={sh}!H{trow}").number_format = "0.00"
    c4 = ws0.cell(row=i, column=4, value=sheets if sheets is not None else "—")
    if sheets is not None:
        c4.font = f_input
        c4.comment = Comment(f"Из карты раскроя: лист {R.SHEET_L}×{R.SHEET_W}, обпил {R.TRIM}, пропил {R.KERF}.", "Claude")
    if has_edge:
        ws0.cell(row=i, column=5, value=f"={sh}!K{trow}*1.1").number_format = "0"
    else:
        ws0.cell(row=i, column=5, value="—")
    for c in range(1, 6):
        cell = ws0.cell(row=i, column=c); cell.border = box
        if c != 4 or sheets is None:
            cell.font = f_norm if c != 1 else f_bold
ws0["A11"] = "Листы книги"
ws0["A11"].font = f_bold
for i, t in enumerate(["ЛДСП белая, ЛДСП дерево, ХДФ — детали в распил с кромкой",
                       "Фасады МДФ — размеры фасадов, доборов и цоколя для фасадного цеха",
                       "Столешница, Фурнитура",
                       "Карта ЛДСП белая, Карта ЛДСП дерево, Карта ХДФ — раскладка деталей на листах"], 12):
    ws0.cell(row=i, column=1, value=t).font = f_norm
ws0.column_dimensions["A"].width = 38
for c in "BCDE":
    ws0.column_dimensions[c].width = 16
ws0.column_dimensions["E"].width = 26

wb.save("kitchen_raskroy.xlsx")
print("ok", tw, td, th, tf, tt)
