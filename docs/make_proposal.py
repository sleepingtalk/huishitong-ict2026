# -*- coding: utf-8 -*-
"""生成《惠食通》題目二作品方案書（Word）。

格式仿《實驗助手》論文：A4、正文 12pt 新細明體、章節「一、」與「1.1」、目錄頁。
首頁放官方模板的華為 ICT 海報，其後為封面資料、目錄、九章正文。

用法：
    .venv\\Scripts\\python.exe docs\\make_proposal.py
產出：
    docs\\惠食通_題目二_方案書.docx
"""

import pathlib
import re

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = pathlib.Path(__file__).resolve().parent
PROJ = ROOT.parent
FIGS = ROOT / "figs"
OUT = ROOT / "惠食通_題目二_方案書.docx"

CN_FONT = "新細明體"
HEAD_FONT = "細明體"
EN_FONT = "Times New Roman"
BODY_PT = 11
LINE_PT = 19.2
INK = RGBColor(0x1A, 0x1A, 0x1A)
ACCENT = RGBColor(0x8B, 0x1E, 0x2D)
GRAY = RGBColor(0x55, 0x55, 0x55)

doc = Document()


# ---------------------------------------------------------------- 基本設定
def _font(run, size=None, bold=None, color=None, font_cn=CN_FONT):
    run.font.name = EN_FONT
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    _strip_theme(rfonts)
    rfonts.set(qn("w:ascii"), EN_FONT)
    rfonts.set(qn("w:hAnsi"), EN_FONT)
    rfonts.set(qn("w:eastAsia"), font_cn)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    run.font.color.rgb = color if color is not None else INK


def _strip_theme(rfonts):
    for attr in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
        key = qn(f"w:{attr}")
        if rfonts.get(key) is not None:
            del rfonts.attrib[key]


def _style_font(style, size=None, bold=None):
    style.font.name = EN_FONT
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    _strip_theme(rfonts)
    rfonts.set(qn("w:ascii"), EN_FONT)
    rfonts.set(qn("w:hAnsi"), EN_FONT)
    rfonts.set(qn("w:eastAsia"), CN_FONT)
    if size is not None:
        style.font.size = Pt(size)
    if bold is not None:
        style.font.bold = bold
    style.font.color.rgb = INK


def setup():
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(1.9)
    sec.bottom_margin = Cm(1.9)
    sec.left_margin = Cm(2.45)
    sec.right_margin = Cm(2.45)
    sec.header_distance = Cm(1.5)
    sec.footer_distance = Cm(1.4)
    sec.different_first_page_header_footer = True

    normal = doc.styles["Normal"]
    _style_font(normal, BODY_PT)
    pf = normal.paragraph_format
    pf.line_spacing = Pt(LINE_PT)
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)

    for name, size, before, after in (("Heading 1", 18, 7, 4), ("Heading 2", 14.5, 4, 2)):
        st = doc.styles[name]
        _style_font(st, size, True)
        st.paragraph_format.space_before = Pt(before)
        st.paragraph_format.space_after = Pt(after)
        st.paragraph_format.line_spacing = Pt(size + 8)
        st.paragraph_format.keep_with_next = True
        st.paragraph_format.first_line_indent = Pt(0)


def footer_page_number():
    p = doc.sections[0].footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    _font(run, BODY_PT)
    for kind, val in (("begin", None), (None, " PAGE "), ("separate", None),
                      ("text", "1"), ("end", None)):
        if kind in ("begin", "separate", "end"):
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
        elif kind == "text":
            el = OxmlElement("w:t")
            el.text = val
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = val
        run._r.append(el)


# ---------------------------------------------------------------- 段落工具
CITE = re.compile(r"\[\[([\d,\s]+)\]\]")


def _emit(p, text, size, bold=False, color=None):
    """把 [[1,2]] 轉成上標 [1][2]。"""
    pos = 0
    for m in CITE.finditer(text):
        if m.start() > pos:
            r = p.add_run(text[pos:m.start()])
            _font(r, size, bold, color)
        nums = [n.strip() for n in m.group(1).split(",") if n.strip()]
        r = p.add_run("[" + "][".join(nums) + "]")
        _font(r, size, bold, color)
        r.font.superscript = True
        pos = m.end()
    if pos < len(text):
        r = p.add_run(text[pos:])
        _font(r, size, bold, color)


def para(text="", size=BODY_PT, bold=False, align=WD_ALIGN_PARAGRAPH.JUSTIFY,
         indent=True, space_before=0, space_after=0, line=LINE_PT, color=None,
         first_indent_pt=None):
    p = doc.add_paragraph()
    p.alignment = align
    pf = p.paragraph_format
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    pf.line_spacing = Pt(line)
    if indent:
        pf.first_line_indent = Pt(first_indent_pt if first_indent_pt is not None else size * 2)
    else:
        pf.first_line_indent = Pt(0)
    if text:
        _emit(p, text, size, bold, color)
    return p


def h1(text):
    p = doc.add_paragraph(style="Heading 1")
    p.paragraph_format.first_line_indent = Pt(0)
    r = p.add_run(text)
    _font(r, 18, True, font_cn=HEAD_FONT)
    return p


def h2(text):
    p = doc.add_paragraph(style="Heading 2")
    p.paragraph_format.first_line_indent = Pt(0)
    r = p.add_run(text)
    _font(r, 14.5, True, font_cn=HEAD_FONT)
    return p


def mark(p, text, size=BODY_PT):
    """黃色底：待補資料。"""
    r = p.add_run(text)
    _font(r, size, False)
    r.font.highlight_color = WD_COLOR_INDEX.YELLOW
    return r


def bullets(items, size=BODY_PT):
    for it in items:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pf = p.paragraph_format
        pf.left_indent = Pt(24)
        pf.first_line_indent = Pt(-12)
        pf.line_spacing = Pt(LINE_PT)
        pf.space_after = Pt(2)
        r = p.add_run("・" if not it.startswith(("☑", "☐")) else "")
        _font(r, size)
        _emit(p, it, size)


# ---------------------------------------------------------------- 表格工具
def _shade(cell, hexfill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hexfill)
    tcPr.append(shd)


def _borders(table, sz=6, color="9E9E9E"):
    tbl = table._tbl
    tblPr = tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), str(sz))
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), color)
        borders.append(el)
    tblPr.append(borders)


def _cell_margins(table, top=26, bottom=26, left=80, right=80):
    tblPr = table._tbl.tblPr
    mar = OxmlElement("w:tblCellMar")
    for name, val in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        el = OxmlElement(f"w:{name}")
        el.set(qn("w:w"), str(val))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tblPr.append(mar)


def _vcenter(cell):
    tcPr = cell._tc.get_or_add_tcPr()
    va = OxmlElement("w:vAlign")
    va.set(qn("w:val"), "center")
    tcPr.append(va)


def table(headers, rows, widths, size=10.5, head_fill="EFE7E4", first_col_bold=False,
          caption=None, line=14, keep_all=False):
    if caption:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.first_line_indent = Pt(0)
        p.paragraph_format.keep_with_next = True
        r = p.add_run(caption)
        _font(r, 10.5, True, GRAY)

    t = doc.add_table(rows=1, cols=len(headers))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    _borders(t)
    _cell_margins(t)

    tblPr = t._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblPr.append(layout)

    hdr = t.rows[0].cells
    for i, htext in enumerate(headers):
        hdr[i].text = ""
        p = hdr[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.line_spacing = Pt(line)
        p.paragraph_format.space_after = Pt(1)
        p.paragraph_format.space_before = Pt(1)
        r = p.add_run(htext)
        _font(r, size, True)
        _shade(hdr[i], head_fill)
        _vcenter(hdr[i])

    # 表頭重複
    trPr = t.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader")
    trPr.append(th)

    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            p.paragraph_format.line_spacing = Pt(line)
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.space_before = Pt(1)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(str(val))
            _font(r, size, bool(first_col_bold and i == 0))
            _vcenter(cells[i])

    for row in t.rows:
        trPr = row._tr.get_or_add_trPr()
        cant = OxmlElement("w:cantSplit")
        trPr.append(cant)
        for i, w in enumerate(widths):
            row.cells[i].width = Cm(w)

    # 小表（4 列以內）整張不分頁；其餘只保證表頭與首兩列不分開
    keep = (len(t.rows) - 1) if (keep_all or len(rows) <= 4) else 1
    for idx, row in enumerate(t.rows):
        if idx >= keep:
            break
        for cell in row.cells:
            for p in cell.paragraphs:
                p.paragraph_format.keep_with_next = True
    return t


def figure(path, width_cm, caption, space_before=6):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(path), width=Cm(width_cm))

    c = doc.add_paragraph()
    c.alignment = WD_ALIGN_PARAGRAPH.CENTER
    c.paragraph_format.space_before = Pt(0)
    c.paragraph_format.space_after = Pt(8)
    c.paragraph_format.first_line_indent = Pt(0)
    r = c.add_run(caption)
    _font(r, 10.5, False, GRAY)


def figure_row(items, img_w_cm=2.8, caption=None):
    """一行並排多張截圖：圖片與說明放在同一格，整行不會被分頁切開。"""
    n = len(items)
    t = doc.add_table(rows=1, cols=n)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    t._tbl.tblPr.append(layout)
    trPr = t.rows[0]._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))
    for i, (path, cap) in enumerate(items):
        cell = t.rows[0].cells[i]
        cell.width = Cm(15.6 / n)
        cell.text = ""
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.first_line_indent = Pt(0)
        p.add_run().add_picture(str(path), width=Cm(img_w_cm))
        q = cell.add_paragraph()
        q.alignment = WD_ALIGN_PARAGRAPH.CENTER
        q.paragraph_format.space_before = Pt(0)
        q.paragraph_format.space_after = Pt(4)
        q.paragraph_format.first_line_indent = Pt(0)
        q.paragraph_format.line_spacing = Pt(12)
        r = q.add_run(cap)
        _font(r, 9, False, GRAY)
        tcPr = cell._tc.get_or_add_tcPr()
        va = OxmlElement("w:vAlign")
        va.set(qn("w:val"), "bottom")
        tcPr.append(va)
    for col in t.columns:
        col.width = Cm(15.6 / n)
    if caption:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(8)
        p.paragraph_format.first_line_indent = Pt(0)
        r = p.add_run(caption)
        _font(r, 10.5, False, GRAY)
    return t


def pagebreak():
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(0)
    p.add_run().add_break(WD_BREAK.PAGE)


# ================================================================ 封面
def cover():
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(64)
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.first_line_indent = Pt(0)
    p.add_run().add_picture(str(FIGS / "poster.png"), width=Cm(15.9))

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(56)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.first_line_indent = Pt(0)
    r = p.add_run("AI 創新賽道")
    _font(r, 15, False)
    r.font.color.rgb = GRAY

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(64)
    p.paragraph_format.first_line_indent = Pt(0)
    r = p.add_run("作品方案書")
    _font(r, 30, True)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.first_line_indent = Pt(0)
    r = p.add_run("惠食通：附近可用餐券智能選店助手")
    _font(r, 18, True, ACCENT)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(62)
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.line_spacing = Pt(20)
    r = p.add_run("說出人數、預算、同行長幼與所在位置，即從自己的餐券中\n選出最省錢又順路的一間餐廳。")
    _font(r, 12)


    # 資料表（整張表置中，儲存格文字亦置中）
    t = doc.add_table(rows=0, cols=2)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    t._tbl.tblPr.append(layout)
    _cell_margins(t, top=60, bottom=60)

    rows = [
        ("參賽題目", "☑ 題目二：開放腦洞題（華為雲平台與工具）\n☐ 題目一：AI 智能體開發（openJiuwen）"),
        ("組　別", "☐ 初中組　　　　☑ 高中組"),
        ("隊伍編號", "583902"),
        ("完成日期", "2026 年 11 月 30 日"),
    ]
    for label, value in rows:
        cells = t.add_row().cells
        cells[0].width = Cm(4.4)
        cells[1].width = Cm(10.2)
        for cell in cells:
            _vcenter(cell)
        p0 = cells[0].paragraphs[0]
        p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p0.paragraph_format.line_spacing = Pt(18)
        r = p0.add_run(label)
        _font(r, 11, True)
        _shade(cells[0], "F3EEEB")

        lines = value.split("\n")
        for i, ln in enumerate(lines):
            p1 = cells[1].paragraphs[0] if i == 0 else cells[1].add_paragraph()
            p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p1.paragraph_format.line_spacing = Pt(18)
            p1.paragraph_format.first_line_indent = Pt(0)
            r = p1.add_run(ln)
            _font(r, 11)

    t.columns[0].width = Cm(4.4)
    t.columns[1].width = Cm(10.2)


# ================================================================ 目錄
def toc_page():
    pagebreak()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(18)
    p.paragraph_format.first_line_indent = Pt(0)
    r = p.add_run("目　錄")
    _font(r, 20, True)

    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.line_spacing = Pt(24)
    run = p.add_run()
    _font(run, BODY_PT)
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = ' TOC \\o "1-2" \\h \\z \\u '
    sep = OxmlElement("w:fldChar")
    sep.set(qn("w:fldCharType"), "separate")
    txt = OxmlElement("w:t")
    txt.text = "（按 F9 或開啟時自動更新目錄）"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for el in (begin, instr, sep, txt, end):
        run._r.append(el)


# ================================================================ 正文
def chapter1():
    pagebreak()
    h1("一、問題與目標用戶")
    h2("1.1 研究背景")

    para("澳門的餐飲選擇密集，價格區間跨度大。截至 2025 年底，澳門總人口 68.89 萬人，"
         "其中 65 歲及以上 10.52 萬人（15.3%）、0 至 14 歲 8.03 萬人（11.7%）；"
         "同年入境旅客 4,006.9 萬人次（統計暨普查局）[[1,2]]。居民與旅客在同一片街區內競爭有限的座位，"
         "「去哪裡吃」因此成為一個高頻、但決策成本不低的問題。")
    para("與此同時，餐飲優惠的供給高度分散。外賣平台、電子支付工具、商戶海報與社交媒體各自發放優惠，"
         "格式不一、條件各異：有的限定時段，有的設最低消費，有的只適用於指定分店。"
         "使用者手上往往同時持有數十張券，卻缺乏一個把它們與「此刻的位置、人數、預算」對照的工具。")

    h2("1.2 問題陳述")
    para("把問題拆開，一次用餐決策實際上要同時滿足五類約束：時間（店是否營業、券是否在可用時段）、"
         "金額（用券後實付多少）、位置（步行多遠）、同行者（長者與小孩的座位、口味與無障礙需求）、"
         "以及券本身的條件（最低消費、折扣方式、到期日）。任何一項不成立，這個推薦就不成立。")
    para("旅客的需求形狀與居民不同。居民多數知道街區與店名，缺的是「哪一張券划算」；"
         "自由行旅客往往只說得出想吃的東西——豬扒包、葡國菜、緬甸魚湯粉——說不出店名，"
         "手上也未必有本地券。對他們而言，問題是「我現在站的位置附近，有哪一類店能吃到我想吃的」。")
    para("現有工具各自只解決其中一項：地圖應用回答「有多遠」，點評平台回答「好不好吃」，"
         "券包回答「有甚麼優惠」，但三者沒有被合併成一個可執行的答案。"
         "本作品因此把問題定義為：在使用者已有的券集合與所在位置周邊的餐廳集合之間，"
         "計算出一個在實付金額、路程時間、輪候時間與合適度上都能解釋的推薦結果。")

    h2("1.3 目標用戶")
    table(
        ["項目", "描述"],
        [
            ["誰會用", "澳門居民家庭（帶長者或小孩外出用餐）、在澳門工作的外地僱員、自由行旅客。"],
            ["在什麼場景用", "週末或平日晚上，人在街上或準備出門，要在半小時內決定去哪一間吃。"],
            ["他們的困難", "券分散在截圖、相簿與不同平台；不清楚券能否配合最低消費；不知道用券後實付多少；"
                          "不知道距離與輪候；長者與小孩的需要（座位、清淡、無障礙）沒有被納入；"
                          "旅客說得出想吃的菜，卻說不出店名，也未必有本地券。"],
            ["大約有多少人", "澳門 2025 年終總人口 68.89 萬人，其中 65 歲及以上 10.52 萬人（15.3%）、"
                            "0 至 14 歲 8.03 萬人（11.7%）；2025 年入境旅客 4,006.9 萬人次（統計暨普查局）。"],
        ],
        widths=[3.0, 12.6],
        first_col_bold=True,
        caption="表 1-1　目標用戶",
    )

    h2("1.4 現有方法有什麼不足")
    table(
        ["現有方法", "不足"],
        [
            ["手機截圖與相簿", "券散落各處，到期日與最低消費要逐張點開，無法並排比較。"],
            ["外賣與團購平台", "只顯示自家平台的券，不能跨平台合併；以原價排序，不告訴你用券後實付多少。"],
            ["地圖應用", "有距離與評分，但不知道你手上有什麼券、券是否適用。"],
            ["社交平台推薦", "多為廣告或舊文，營業時間與優惠經常過時。"],
            ["自己記住", "記不住三十張券的條件，結果總是去同一間。"],
        ],
        widths=[4.6, 11.0],
        first_col_bold=True,
        caption="表 1-2　現有做法的不足",
    )


def chapter2():
    h1("二、方案概述")
    para("「惠食通」是一個以優惠券為起點的餐廳推薦系統。使用者用一句話說明人數、預算、同行長幼與所在位置，"
         "系統把它轉換為結構化條件，再在自己的券包與餐廳資料庫之間逐間計算：用券後的實付金額、節省金額、"
         "步行或車程時間、輪候估算，以及與長者、小孩、口味相關的合適程度，最後依使用者設定的權重排序，"
         "輸出一間主推薦與一間備選。")
    para("與一般選店工具不同，本系統把「券」當作約束條件而不是附加資訊。排序之前，系統先剔除今日休息、"
         "時段不符與未達最低消費的店，再計算金額；因此推薦結果一定是一間「現在去、用這張券、付這個價」"
         "都成立的店。支撐這個判斷的是內建的 90 間餐廳資料，"
         "逐間記錄分段營業時間、休息日、人均區間與長者、小孩、無障礙描述，其中 47 間有真實座標[[3]]。")
    para("個性化排序是本作品的核心設計。系統把排序拆成七個面向：節省、距離、長者小孩、口味、質素、"
         "個人化與輪候，預設權重為 20、15、20、15、10、10、10。使用者可以用七條滑桿自行調整，"
         "亦可用五個場景預設（最省錢、最近、最適合長者、我最喜歡、最少等候）一鍵切換。"
         "權重只影響排序，不影響篩選：休息日、已過時段與未達最低消費屬於硬條件，權重再高也不會蓋過。")

    h2("2.1 使用流程")
    table(
        ["步驟", "用戶做什麼", "系統做什麼"],
        [
            ["1", "打開網頁，用一句話說出需求（可語音輸入，支援粵語）。",
             "華為雲 MaaS 把這句話轉為結構化條件：人數、預算、區域、用餐時段、長者與小孩、口味。"],
            ["2", "上傳券的截圖，可以一次多張。", "辨識券面文字，抽出店家、優惠、最低消費、時段與到期日，讓用戶核對後存入券包。"],
            ["3", "選擇排序偏好（可略過）。", "依七個面向加權評分；未選擇時使用預設權重。"],
            ["4", "讀推薦與理由。", "剔除今日休息、時段不符、未達最低消費的店；計算用券後實付與節省；把步行時間折算為成本。"],
            ["5", "按導航前往，回來打卡或回報輪候。", "記錄偏好與輪候回報，下一次推薦更貼近個人習慣。"],
        ],
        widths=[1.3, 5.8, 8.5],
        caption="表 2-1　使用流程",
    )

    figure(FIGS / "fig_flow.png", 14.6, "圖 2-1　使用流程：一句話 → 條件 → 匹配 → 排序 → 回覆")

    h2("2.2 創新點")
    bullets([
        "以券為起點，而不是以店為起點。一般選店工具先列店，再看有沒有優惠；惠食通先把使用者手上的券"
        "組成可行集合，再在其中排序，券不會被浪費。",
        "排序權重由使用者決定。七條滑桿分別對應節省、距離、長者小孩、口味、質素、個人化與輪候，"
        "並提供五個場景預設。同一個位置、同一批券，重視省錢與重視少走路的兩個人會得到不同的答案，"
        "系統不會替使用者決定「甚麼最重要」。",
        "把時間算進成本。距離與輪候以每分鐘折算 MOP 1 計入淨節省，省二十元但要多走二十五分鐘的店，"
        "不會排在第一位。",
        "為長者與小孩設計。可指定長者人數、小孩年齡與是否需要無障礙；資料庫逐間記錄分段營業、休息日、"
        "座位與樓梯描述，避免推薦「今日休息」或「要走樓梯」的店。",
        "為旅客的「菜式到店類」需求設計。旅客以菜式而非店名作起點，系統把豬扒包、沙爹、葡國菜、"
        "緬甸菜等菜式映射到店類，回覆先引用原話（「想吃『豬扒包』，我以『茶餐廳』這一類幫您找」），"
        "再按同一套金額與距離規則排序，不假設某一間店一定有該道菜；沒有本地券時改以原價計算並如實標明。",
        "探索與回饋。系統保留一定比例的探索名額，避免永遠推薦同幾間；使用者打卡、評分與回報輪候後，"
        "個人化權重會調整。",
    ])



def chapter3():
    h1("三、功能展示")
    para("以下四張截圖取自正式上線版本，以手機瀏覽器操作，帳號為測試用虛構帳號。", indent=True)

    figure_row(
        [
            (FIGS / "fig_coupons.png", "（a）券包"),
            (FIGS / "fig_answer.png", "（b）對話與理由"),
            (FIGS / "fig_card.png", "（c）輪候與導航"),
            (FIGS / "fig_weights.png", "（d）七條權重"),
        ],
        img_w_cm=2.8,
        caption="圖 3-1　主要介面（手機瀏覽器，測試帳號）",
    )

    h2("3.1 券包：把散落的截圖變成可計算的券")
    para("上傳截圖後，系統自動切開同一張圖中的多張券，辨識平台、商戶、優惠、最低消費與到期日，"
         "再由用戶核對。截圖可以即時清除，券的資料保留在雲端資料庫，換裝置登入仍在。")

    h2("3.2 一句話對話：條件、實付與理由")
    para("用戶只說「今晚四個人，有婆婆和一個六歲小朋友，預算四百」。系統確認條件後，"
         "先列出這區有券的店，再給出一個主推薦與一個備選，並寫明用券後實付、節省、人均、步行時間與輪候估算。"
         "同一句提問重複執行，金額與店家不會改變；七天內到期的券會在對話框上方提醒，"
         "手機上可直接用粵語說出需求，也可在電腦開啟 QR 碼用手機接着用。"
         "旅客說「想食豬扒包」，系統會說明以「茶餐廳」這一類去找，不會假設某一間店有這道菜。"
         "人數是硬條件：十人以上一律當作要訂位，只列可訂位的酒樓與酒店餐廳；十人以下才按店類估算座位，"
         "小食店與外賣店不會出現。有飲食禁忌（不吃豬、清真、素食）時先剔除豬肉或肉類為主的店，"
         "並說明認證未核實。回答下方另有可點選的追問。")

    h2("3.3 推薦卡：輪候、四種導航與地圖")
    para("每張推薦卡下方提供步行、公交（巴士與輕軌）、駕車、的士四種導航，並可打卡或回報現場輪候時間，"
         "回報會成為其他用戶的參考；用餐後可給 1 至 5 分，成為個人化的依據。")

    h2("3.4 七條權重與五個場景預設")
    para("七條滑桿分別為節省、距離、長者小孩、口味、質素、個人化與輪候。五個預設一鍵切換："
         "最省錢、最近、最適合長者、我最喜歡、最少等候。")


    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.line_spacing = Pt(LINE_PT)
    p.paragraph_format.first_line_indent = Pt(BODY_PT * 2)
    r = p.add_run("線上體驗：https://huishitong.onrender.com（免費層，首次開啟約需 30 秒喚醒）。")
    _font(r, BODY_PT)


def chapter4():
    h1("四、技術實現（題目二）")
    h2("4.1 系統架構")
    para("系統分四層：前端是手機瀏覽器上的單頁網頁；後端是 Python 的 FastAPI 服務[[5]]，部署在 Render[[6]]；"
         "理解層呼叫華為雲 MaaS 的文本模型[[4]]；資料層使用 PostgreSQL（Neon）[[7]]儲存帳號與券，"
         "餐廳資料以 JSON 隨程式部署。模型只接觸文字條件，不接觸截圖、帳號或密碼。")
    figure(FIGS / "fig_arch.png", 13.4, "圖 4-1　系統架構")
    para("一次對話的流程如下：使用者在瀏覽器輸入一句話，前端連同位置與偏好送到後端；後端把這句話交給 MaaS，"
         "模型回傳結構化條件；後端以條件篩選 90 間餐廳、計算金額與排序，再以固定模板產生回覆，"
         "連同推薦卡的資料（實付、節省、人均、距離、輪候、四種導航連結）一併送回前端顯示。"
         "整個過程只有「一句話轉成條件」這一步用到模型，其餘步驟都是可重現的程式計算。")

    h2("4.2 作品功能與華為雲產品")
    table(
        ["作品功能", "使用的華為雲產品", "怎麼用"],
        [
            ["聽懂一句話（人數、預算、區域、長幼、口味、時段）",
             "華為雲 MaaS（ModelArts Studio）文本模型 DeepSeek-V4.1-Flash",
             "後端以 HTTPS 呼叫 Chat Completions，提示詞限定只輸出固定欄位的 JSON，temperature 0、max_tokens 300。"],
            ["讓金額、店名與排序保持穩定", "不使用模型：Python 規則與模板",
             "模型只回條件；金額、距離、排序與文字由後端計算並套用固定模板。"],
            ["讀出券面文字", "RapidOCR（本機 ONNX，不上雲）",
             "在伺服器端辨識，截圖不傳送到任何第三方服務。"],
            ["部署與資料", "Render（應用）＋ Neon（PostgreSQL）",
             "免費層部署，推送程式碼即自動更新；帳號與券存於雲端資料庫。"],
        ],
        widths=[4.9, 5.0, 5.7],
        caption="表 4-1　作品功能與所用平台",
    )
    h2("4.3 為甚麼金額不交給模型")
    para("若把「哪一間最划算、要付多少」直接交給語言模型生成，實測會出現三類問題："
         "一是金額不穩定，同一個問題重複詢問，模型可能把 270 元寫成 250 元；"
         "二是實體不一致，模型會推薦沒有券、甚至資料庫裡不存在的店；"
         "三是格式不固定，每次輸出的長度與結構都不同，無法核對。")
    para("本作品的處理方式是分割職責。模型只負責把使用者的一句話轉成結構化條件，欄位固定為人數、預算、區域、"
         "用餐時段、長者人數、小孩人數、無障礙、口味與關鍵字；後端收到後先做型別與範圍校驗，"
         "不合格就退回規則解析。金額、距離、排序與最後的文字全部由 Python 以固定模板產生，模型不參與運算。"
         "如此一來，同一個問題問十次，金額與店家完全一致，模型也沒有機會編造一間不存在的店。")

    h2("4.4 七維排序")
    table(
        ["面向", "預設權重", "含義與計算方式"],
        [
            ["節省", "20", "用券後的淨節省（已扣除時間成本），以 tanh 正規化，避免一張大額券壓過所有條件。"],
            ["距離", "15", "步行時間，45 分鐘為 0 分，越近越高。"],
            ["長者小孩", "20", "長者、小孩、無障礙、清淡口味與座位描述是否配合。"],
            ["口味", "15", "與用戶指定口味或歷史偏好的吻合程度。"],
            ["質素", "10", "Google 評分，5 分制正規化。"],
            ["個人化", "10", "打卡、評分與輪候回報形成的個人偏好，上限 40。"],
            ["輪候", "10", "輪候時間，60 分鐘為 0 分。"],
        ],
        widths=[2.6, 2.4, 10.6],
        first_col_bold=True,
        keep_all=True,
        caption="表 4-2　七個面向與預設權重",
    )
    para("五個場景預設（最省錢、最近、最適合長者、我最喜歡、最少等候）只改變七條權重的比例，篩選規則不變："
         "休息日、已過時段、未達最低消費的店永遠先被剔除，權重再高也不會蓋過。")

    h2("4.5 開發與部署")
    table(
        ["項目", "說明"],
        [
            ["開發語言／框架", "Python 3＋FastAPI；前端為原生 HTML、CSS 與 JavaScript，不使用前端框架。"],
            ["資料庫", "正式環境 PostgreSQL（Neon），本機開發用 SQLite；以 SQLAlchemy 存取。"],
            ["部署", "Render 免費層（Docker），GitHub 推送即自動部署。"],
            ["華為雲", "MaaS（ModelArts Studio），模型 deepseek-v4.1-flash-1017。"],
            ["開源許可證", "MIT。"],
            ["密鑰保管", "API Key 只存在伺服器環境變數，未寫入前端程式碼，也未出現在任何截圖。"],
        ],
        widths=[3.6, 12.0],
        first_col_bold=True,
        caption="表 4-3　開發與部署",
    )


def chapter5():
    h1("五、測試與效果")
    h2("5.1 測試記錄")
    table(
        ["#", "測試問題／操作", "預期結果", "實際結果", "改進"],
        [
            ["1", "粵語口語：聽晚六個人，有婆婆同兩個小朋友，預算八百，氹仔官也街附近",
             "抽出 6 人、800 元、官也街、長者 1、小孩 2", "✓ 4.2 秒", "—"],
            ["2", "我同老婆同個女，女仔八歲，想食清淡啲，黑沙環",
             "3 人、黑沙環、小孩 1、清淡", "✓ 3.5 秒", "—"],
            ["3", "預算四百", "讀出 400 元", "×　初版讀成 100 元", "修正中文數字解析"],
            ["4", "今晚四個人，有婆婆和一個六歲小朋友，預算四百，議事亭前地附近",
             "實付 270、節省 30、人均 68、步行 2 分鐘", "✓", "—"],
            ["5", "這些券是真的嗎／幫我寫一篇作文", "如實說明資料來源；與餐飲無關的問題禮貌拒絕", "✓", "—"],
            ["6", "實地測試（黑沙環）：一個人，預算一百元",
             "先講步行 3 分鐘內的店，再講算得出價錢的店", "× 原本只推 8 分鐘外的店",
             "先列最近的店並說明價錢未核實"],
        ],
        widths=[0.9, 5.6, 4.2, 2.2, 2.7],
        size=9.5,
        line=13,
        caption="表 5-1　測試記錄（節錄）",
    )
    para("第 3 項是實際出過的錯：解析預算的表達式讓「四」被跳過，「四百」變成 100。"
         "修正後改為直接解析中文數字，並把這一題加入回歸清單；每次改動規則，清單上的題目全部重跑。")

    h2("5.2 試用情況")
    para("本作品未安排外部使用者試用，試用由三位隊員完成。測試分兩部分："
         "一是功能流程，以虛構帳號走完註冊、上傳三十張券、對話、打卡與回報，"
         "並分別在手機（寬 320 像素）與桌面瀏覽器檢查版面；"
         "二是實地測試，在澳門半島與氹仔各選數個位置，用真實定位比較系統回報的步行時間與現場情況。"
         "實地測試發現的問題已列於表 5-1 第 6 項，並據此修改了附近餐廳的顯示順序。")

    h2("5.3 目前的不足")
    bullets([
        "餐廳資料 90 間，集中在澳門半島與氹仔的主要商圈；其中 47 間有真實座標，其餘為估算，介面已標明。",
        "附近餐廳依賴 OpenStreetMap[[3]]，收錄不全時會出現「身邊有店但系統不認識」的情況。",
        "未接入真實商戶核銷，券的可用性仍需以商戶公告為準。",
    ])


def chapter6():
    h1("六、AI 使用與安全")
    h2("6.1 AI 工具使用說明")
    table(
        ["AI 工具", "用在哪個環節", "我們自己做了什麼"],
        [
            ["華為雲 MaaS（DeepSeek-V4.1-Flash）", "作品核心功能：把一句話轉成 JSON 條件",
             "設計提示詞與欄位、設定 temperature 與 max_tokens、加入校驗與退回規則。"],
            ["本機 Ollama（qwen2.5:1.5b）", "開發期的離線對照", "只在沒有網絡時測試，正式環境不使用。"],
            ["AI 編程助手", "輔助撰寫部分程式碼與除錯", "逐段閱讀、執行測試、修正後才採用。"],
            ["AI 寫作助手", "輔助整理方案書的文字", "由隊員改寫，數據與事實逐項核對。"],
        ],
        widths=[4.6, 5.0, 6.0],
        caption="表 6-1　AI 工具使用說明",
    )

    h2("6.2 安全與隱私措施")
    bullets([
        "☑ 不收集真實姓名、電話與證件號碼；註冊只需 Email 與密碼，密碼以雜湊方式儲存，"
        "API Key 只存在伺服器環境變數。",
        "☑ 券的截圖只用於辨識，用戶可按「清除截圖」即時刪除；模型只收到文字條件，不會收到截圖、Email 或密碼。",
        "☑ 與餐飲無關或不當的問題，系統會禮貌拒絕並導回主題。",
        "☑ 涉及優惠與營業時間，一律提示「以商戶最終解釋為準」；被問到券的真偽時，如實說明資料來源。",
    ])


def chapter7():
    h1("七、應用價值與推廣")
    h2("7.1 對使用者的價值")
    para("澳門 68.89 萬居民之中，15.3% 為 65 歲以上長者、11.7% 為 0 至 14 歲兒童，家庭外出用餐普遍；"
         "2025 年入境旅客 4,006.9 萬人次[[2]]，同樣面對「不知道哪一間有優惠」的問題。"
         "本作品把數十張券與附近餐廳壓縮成一個可執行的答案：去哪裡、付多少、走多遠、等多久。"
         "對長者與帶小孩的家庭，硬性條件在排序之前已被剔除，減少的是一次用餐決策的時間與報廢的券。")

    h2("7.2 商業價值")
    para("對商戶而言，優惠券目前最大的問題不是成本，而是投放後無法確認是否被使用。"
         "本作品的券綁定了「使用情境」——人數、預算、時段與位置——商戶可以據此了解哪一類客人、"
         "在甚麼時間、因為多少折扣而到店。若日後接入核銷，商戶後台可以做到三件事："
         "自行更新優惠與營業時間、查看券的曝光與使用、按實際核銷付費。")
    para("對平台而言，收入可以來自商戶月費或按核銷抽成，而不是向使用者收費，也不必出售使用者資料。"
         "與外賣平台相比，本作品不做配送，只做「到店」的決策環節，兩者是互補而不是競爭："
         "外賣平台解決「不想出門」，本作品解決「已經在街上、不知道去哪一間」。")

    h2("7.3 推廣路徑")
    para("第一階段與社區中心及長者服務機構合作，讓長者與其家人以真實的券試用；"
         "第二階段在合作餐廳張貼 QR 碼，掃碼即進入對話，把線上推薦與線下到店連起來；"
         "第三階段開放商戶後台，由商戶自行維護優惠與營業時間，減少人工核對。"
         "學校旅行、社團聚餐與企業活動的訂餐，也是同一套邏輯可以直接延伸的場景。")

    h2("7.4 目前未做到的部分與改進方向")
    bullets([
        "餐廳覆蓋不足。系統目前只有 90 間，集中在澳門半島與氹仔的主要商圈；"
        "實地測試時，使用者身邊 5 米內有 5 間餐廳，但 OpenStreetMap 在該位置只收錄了 160 至 360 米的 6 間，"
        "系統因此無法把最近的店納入推薦。改進方向是加入「使用者補店」（輸入店名與人均，標記為未核實）、"
        "商戶自助登記，以及評估接入商業 POI 服務。",
        "價錢資料不完整。沒有人均消費的店算不出實付與節省，只能列在「你身邊的餐廳」而無法參與排序。"
        "下一步讓商戶或用戶補上人均區間，並以「未核實」標示來源。",
        "輪候與核銷未接商戶系統。輪候仍靠估算與使用者回報，券也未接入真實核銷；"
        "下一步與商戶對接取號與核銷介面，讓「有券、有位、不用等」可以即時確認。",
        "只支援繁體中文與粵語輸入。澳門的旅客結構使葡文與英文成為必要功能，這是下一個版本的重點。",
        "對話仍是一問一答。目前每次回答後會給三至四個可點選的追問（例如「有飲食禁忌嗎」"
        "「要提前訂位嗎」），把條件逐步收窄；下一步改由模型按上下文主動提問與生成選項，"
        "並記錄使用者跳過了哪些條件，減少來回次數。座位數、能否訂位與包場規則目前按店類判斷"
        "（十人以上一律當作要訂位），下一步讓商戶自行填寫可容納人數、廳房與最低消費。"
        "飲食禁忌只靠菜式名稱剔除明顯以豬肉為主的店，清真認證、素食菜單與過敏原未核實，"
        "下一步接入商戶菜單與認證資料。",
    ])



def chapter8():
    h1("八、團隊分工")
    table(
        ["隊員", "負責內容"],
        [
            ["隊員 A（隊長）", "選題與統籌進度、需求整理、提示詞設計、後端主要開發。"],
            ["隊員 B", "餐廳資料庫建置與核對、券面辨識規則、測試記錄與回歸清單。"],
            ["隊員 C", "介面設計與前端實作、截圖與演示、方案書排版。"],
            ["指導老師", "指導選題方向、進度把關、安全與私隱檢查（不寫姓名）。"],
        ],
        widths=[4.2, 11.4],
        first_col_bold=True,
        caption="表 8-1　團隊分工",
    )
    table(
        ["時間", "完成的工作"],
        [
            ["10 月下旬", "選題、資料來源評估、建立 90 間餐廳的初版資料。"],
            ["11 月上旬", "完成最小可用版本：對話、券包、排序與回覆模板。"],
            ["11 月中旬", "接入華為雲 MaaS，修正條件抽取與金額計算的錯誤，加入輪候與導航。"],
            ["11 月下旬", "部署上線、測試與修正、拍攝截圖、完成方案書。"],
        ],
        widths=[3.4, 12.2],
        first_col_bold=True,
        caption="表 8-2　開發過程",
    )


def chapter9():
    h1("九、參考資料")
    refs = [
        "[1] 統計暨普查局.《人口統計 2025》. https://www.dsec.gov.mo/",
        "[2] 統計暨普查局.《2025 年主要指標》. https://www.dsec.gov.mo/",
        "[3] OpenStreetMap contributors. OpenStreetMap. https://www.openstreetmap.org/",
        "[4] 華為雲. ModelArts Studio（MaaS）產品文檔. https://www.huaweicloud.com/product/modelarts.html",
        "[5] FastAPI. FastAPI Documentation. https://fastapi.tiangolo.com/",
        "[6] Render. Deploy a FastAPI App. https://render.com/docs",
        "[7] Neon. Neon Documentation（Serverless PostgreSQL）. https://neon.com/docs",
    ]
    for r in refs:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        pf = p.paragraph_format
        pf.left_indent = Pt(28)
        pf.first_line_indent = Pt(-28)
        pf.line_spacing = Pt(17)
        pf.space_after = Pt(2)
        run = p.add_run(r)
        _font(run, 10.5)


# ================================================================ 主程式
def main():
    setup()
    footer_page_number()
    cover()
    chapter1()
    chapter2()
    chapter3()
    chapter4()
    chapter5()
    chapter6()
    chapter7()
    chapter8()
    chapter9()

    doc.core_properties.title = "惠食通：附近可用餐券智能選店助手"
    doc.core_properties.subject = "華為 ICT 大賽 2026-2027（澳門站）題目二 作品方案書"
    doc.core_properties.author = "隊員 A／B／C"
    doc.save(OUT)
    print("saved", OUT)


if __name__ == "__main__":
    main()
