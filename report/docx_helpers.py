"""docx_helpers.py — python-docx ile rapor biçimlendirme yardımcıları (başlıklar, tablolar, şekiller, kod)."""
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

BODY_FONT = "Times New Roman"
CODE_FONT = "Courier New"
HEAD_COLOR = RGBColor(0x1F, 0x3A, 0x5F)


def tr(x, nd=2):
    """Ondalık virgüllü Türkçe sayı."""
    s = f"{x:,.{nd}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def tri(n):
    """Binlik ayırıcılı tamsayı (10.000)."""
    return f"{int(round(n)):,}".replace(",", ".")


def _set_font(style_or_run, name, size=None, bold=None, italic=None, color=None):
    f = style_or_run.font
    f.name = name
    rpr = style_or_run.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(a), name)
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rfonts.get(qn(a)) is not None:
            del rfonts.attrib[qn(a)]
    if size is not None:
        f.size = Pt(size)
    if bold is not None:
        f.bold = bold
    if italic is not None:
        f.italic = italic
    if color is not None:
        f.color.rgb = color


class Report:
    def __init__(self, header_text):
        self.doc = Document()
        self.fig_no = 0
        self.tab_no = 0
        self.headings = []  # (seviye, metin) — içindekiler için
        self._setup(header_text)

    # ------------------------------------------------------------------ kurulum
    def _setup(self, header_text):
        d = self.doc
        sec = d.sections[0]
        sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
        sec.left_margin = sec.right_margin = Cm(2.5)
        sec.top_margin, sec.bottom_margin = Cm(2.5), Cm(2.2)
        sec.header_distance = sec.footer_distance = Cm(1.1)
        sec.different_first_page_header_footer = True

        st = d.styles
        normal = st["Normal"]
        _set_font(normal, BODY_FONT, 11)
        pf = normal.paragraph_format
        pf.space_after = Pt(6)
        pf.line_spacing = 1.15
        for lvl, size, before, after in [(1, 15, 0, 10), (2, 12.5, 12, 6), (3, 11, 10, 4)]:
            h = st[f"Heading {lvl}"]
            _set_font(h, BODY_FONT, size, bold=True, italic=False, color=HEAD_COLOR)
            h.paragraph_format.space_before = Pt(before)
            h.paragraph_format.space_after = Pt(after)
            h.paragraph_format.keep_with_next = True
            h.paragraph_format.line_spacing = 1.0
        cap = st.add_style("Altyazi", WD_STYLE_TYPE.PARAGRAPH)
        cap.base_style = normal
        _set_font(cap, BODY_FONT, 9.5, italic=False)
        cap.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap.paragraph_format.space_before = Pt(2)
        cap.paragraph_format.space_after = Pt(10)
        code = st.add_style("Kod", WD_STYLE_TYPE.PARAGRAPH)
        code.base_style = normal
        _set_font(code, CODE_FONT, 7.5)
        code.paragraph_format.space_after = Pt(0)
        code.paragraph_format.space_before = Pt(0)
        code.paragraph_format.line_spacing = 1.0
        for i, ind in [(1, 0), (2, 0.6)]:
            t = st.add_style(f"Icindekiler {i}", WD_STYLE_TYPE.PARAGRAPH)
            t.base_style = normal
            _set_font(t, BODY_FONT, 11 if i == 1 else 10.5, bold=(i == 1))
            t.paragraph_format.left_indent = Cm(ind)
            t.paragraph_format.space_after = Pt(2 if i == 2 else 3)
            t.paragraph_format.space_before = Pt(4 if i == 1 else 0)
            t.paragraph_format.tab_stops.add_tab_stop(Cm(16.0), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
        cell = st.add_style("Hucre", WD_STYLE_TYPE.PARAGRAPH)
        cell.base_style = normal
        _set_font(cell, BODY_FONT, 9)
        cell.paragraph_format.space_after = Pt(0)
        cell.paragraph_format.line_spacing = 1.0

        # Üst bilgi ve sayfa numarası (kapak hariç)
        hp = sec.header.paragraphs[0]
        hp.text = header_text
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for r in hp.runs:
            _set_font(r, BODY_FONT, 8.5, italic=True, color=RGBColor(0x66, 0x66, 0x66))
        fp = sec.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        self._field(fp, "PAGE", "1", size=9.5)

    def _field(self, paragraph, instr, cached, size=None):
        r1 = paragraph.add_run()
        f1 = OxmlElement("w:fldChar")
        f1.set(qn("w:fldCharType"), "begin")
        r1._r.append(f1)
        r2 = paragraph.add_run()
        it = OxmlElement("w:instrText")
        it.set(qn("xml:space"), "preserve")
        it.text = f" {instr} "
        r2._r.append(it)
        r3 = paragraph.add_run()
        f3 = OxmlElement("w:fldChar")
        f3.set(qn("w:fldCharType"), "separate")
        r3._r.append(f3)
        r4 = paragraph.add_run(cached)
        r5 = paragraph.add_run()
        f5 = OxmlElement("w:fldChar")
        f5.set(qn("w:fldCharType"), "end")
        r5._r.append(f5)
        if size:
            for r in (r1, r2, r3, r4, r5):
                _set_font(r, BODY_FONT, size)

    # ------------------------------------------------------------------ metin
    def h1(self, text, page_break=True):
        self.headings.append((1, text))
        h = self.doc.add_heading(text, level=1)
        h.paragraph_format.page_break_before = page_break
        return h

    def h2(self, text, page_break=False):
        self.headings.append((2, text))
        h = self.doc.add_heading(text, level=2)
        h.paragraph_format.page_break_before = page_break
        return h

    def h3(self, text):
        return self.doc.add_heading(text, level=3)

    def p(self, text="", align="justify", bold_prefix=None, italic=False, size=None, space_after=None):
        para = self.doc.add_paragraph()
        if bold_prefix:
            para.add_run(bold_prefix).bold = True
        self._rich(para, text, italic=italic, size=size)
        para.alignment = {"justify": WD_ALIGN_PARAGRAPH.JUSTIFY, "left": WD_ALIGN_PARAGRAPH.LEFT,
                          "center": WD_ALIGN_PARAGRAPH.CENTER, "right": WD_ALIGN_PARAGRAPH.RIGHT}[align]
        if space_after is not None:
            para.paragraph_format.space_after = Pt(space_after)
        return para

    @staticmethod
    def _rich(para, text, italic=False, size=None):
        """**kalın** ve `kod` işaretlerini destekleyen basit biçimlendirme."""
        import re

        for part in re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text):
            if not part:
                continue
            if part.startswith("**"):
                r = para.add_run(part[2:-2])
                r.bold = True
            elif part.startswith("`"):
                r = para.add_run(part[1:-1])
                _set_font(r, CODE_FONT, (size or 11) - 1.5)
            else:
                r = para.add_run(part)
            if italic:
                r.italic = True
            if size and not part.startswith("`"):
                r.font.size = Pt(size)

    def bullets(self, items, style="List Bullet"):
        for it in items:
            para = self.doc.add_paragraph(style=style)
            self._rich(para, it)
            para.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            para.paragraph_format.space_after = Pt(3)

    def numbered(self, items):
        self.bullets(items, style="List Number")

    def page_break(self):
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    # ------------------------------------------------------------------ tablo
    @staticmethod
    def _shade(cell, hex_fill):
        tcpr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), hex_fill)
        tcpr.append(shd)

    @staticmethod
    def _fix_widths(table, widths_cm):
        tblpr = table._tbl.tblPr
        tw = int(sum(widths_cm) * 567)
        tblw = tblpr.find(qn("w:tblW"))
        if tblw is None:
            tblw = OxmlElement("w:tblW")
            tblpr.append(tblw)
        tblw.set(qn("w:w"), str(tw))
        tblw.set(qn("w:type"), "dxa")
        lay = tblpr.find(qn("w:tblLayout"))
        if lay is None:
            lay = OxmlElement("w:tblLayout")
            tblpr.append(lay)
        lay.set(qn("w:type"), "fixed")
        grid = table._tbl.tblGrid
        for gc, w in zip(grid.findall(qn("w:gridCol")), widths_cm):
            gc.set(qn("w:w"), str(int(w * 567)))

    @staticmethod
    def _cell_margins(table, top=40, bottom=40, left=70, right=70):
        tblpr = table._tbl.tblPr
        mar = OxmlElement("w:tblCellMar")
        for side, v in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
            e = OxmlElement(f"w:{side}")
            e.set(qn("w:w"), str(v))
            e.set(qn("w:type"), "dxa")
            mar.append(e)
        tblpr.append(mar)

    def table(self, headers, rows, widths_cm, caption=None, align=None, font_size=9, note=None, header_fill="DCE6F2"):
        """align: her sütun için 'l' / 'c' / 'r'."""
        if caption:
            self.tab_no += 1
            cp = self.doc.add_paragraph(style="Altyazi")
            cp.add_run(f"Tablo {self.tab_no}. ").bold = True
            cp.add_run(caption)
            cp.paragraph_format.keep_with_next = True
            cp.paragraph_format.space_after = Pt(3)
        t = self.doc.add_table(rows=1 + len(rows), cols=len(headers))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        self._cell_margins(t)
        align = align or ["l"] + ["r"] * (len(headers) - 1)
        amap = {"l": WD_ALIGN_PARAGRAPH.LEFT, "c": WD_ALIGN_PARAGRAPH.CENTER, "r": WD_ALIGN_PARAGRAPH.RIGHT}
        for i, row in enumerate([headers] + rows):
            for j, val in enumerate(row):
                c = t.cell(i, j)
                c.width = Cm(widths_cm[j])
                c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                para = c.paragraphs[0]
                para.style = self.doc.styles["Hucre"]
                self._rich(para, str(val), size=font_size)
                para.alignment = amap["c" if i == 0 else align[j]]
                if i == 0:
                    for r in para.runs:
                        r.bold = True
                    self._shade(c, header_fill)
                para.paragraph_format.keep_with_next = (i < len(rows)) if len(rows) <= 15 else (i <= 1)
        self._fix_widths(t, widths_cm)
        # başlık satırı her sayfada tekrar etsin
        trpr = t.rows[0]._tr.get_or_add_trPr()
        th = OxmlElement("w:tblHeader")
        th.set(qn("w:val"), "true")
        trpr.append(th)
        after = self.doc.add_paragraph(style="Altyazi" if note else None)
        if note:
            after.alignment = WD_ALIGN_PARAGRAPH.LEFT
            self._rich(after, note, size=8.5)
        else:
            after.paragraph_format.space_after = Pt(4)
        return t

    # ------------------------------------------------------------------ şekil
    def figure(self, path, width_cm, caption):
        self.fig_no += 1
        para = self.doc.add_paragraph()
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        para.paragraph_format.keep_with_next = True
        para.paragraph_format.space_after = Pt(2)
        para.add_run().add_picture(path, width=Cm(width_cm))
        cp = self.doc.add_paragraph(style="Altyazi")
        cp.add_run(f"Şekil {self.fig_no}. ").bold = True
        self._rich(cp, caption, size=9.5)
        return self.fig_no

    # ------------------------------------------------------------------ kod
    def code_block(self, text, title=None, fill="F4F6F8", size=7.5):
        t = self.doc.add_table(rows=1, cols=1)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.style = "Table Grid"
        self._cell_margins(t, 60, 60, 100, 100)
        c = t.cell(0, 0)
        c.width = Cm(16)
        self._fix_widths(t, [16])
        self._shade(c, fill)
        first = True
        if title:
            para = c.paragraphs[0]
            para.style = self.doc.styles["Kod"]
            r = para.add_run(title)
            r.bold = True
            _set_font(r, BODY_FONT, 8.5, bold=True)
            first = False
        for line in text.rstrip("\n").split("\n"):
            para = c.paragraphs[0] if first else c.add_paragraph()
            first = False
            para.style = self.doc.styles["Kod"]
            r = para.add_run(line if line else " ")
            r.font.size = Pt(size)
        if len(text.splitlines()) < 45:  # kısa blok sayfa sonunda bölünmesin
            trpr = t.rows[0]._tr.get_or_add_trPr()
            cs = OxmlElement("w:cantSplit")
            cs.set(qn("w:val"), "true")
            trpr.append(cs)
        self.doc.add_paragraph().paragraph_format.space_after = Pt(2)

    def code_side_by_side(self, cpp, py, caption, size=6.8):
        self.tab_no += 1
        cp = self.doc.add_paragraph(style="Altyazi")
        cp.add_run(f"Tablo {self.tab_no}. ").bold = True
        cp.add_run(caption)
        cp.paragraph_format.keep_with_next = True
        cp.paragraph_format.space_after = Pt(3)
        t = self.doc.add_table(rows=2, cols=2)
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        self._cell_margins(t, 50, 50, 60, 60)
        self._fix_widths(t, [8.0, 8.0])
        for j, (head, src) in enumerate([("C++ (C++17)", cpp), ("Python (3.x)", py)]):
            hc = t.cell(0, j)
            hc.width = Cm(8.0)
            self._shade(hc, "DCE6F2")
            hp = hc.paragraphs[0]
            hp.style = self.doc.styles["Hucre"]
            hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            hp.add_run(head).bold = True
            hp.paragraph_format.keep_with_next = True
            c = t.cell(1, j)
            c.width = Cm(8.0)
            self._shade(c, "F7F8FA")
            first = True
            for line in src.rstrip("\n").split("\n"):
                para = c.paragraphs[0] if first else c.add_paragraph()
                first = False
                para.style = self.doc.styles["Kod"]
                r = para.add_run(line if line else " ")
                r.font.size = Pt(size)
        trpr = t.rows[1]._tr.get_or_add_trPr()
        cs = OxmlElement("w:cantSplit")
        cs.set(qn("w:val"), "true")
        trpr.append(cs)
        self.doc.add_paragraph().paragraph_format.space_after = Pt(2)

    # ------------------------------------------------------------------ içindekiler
    def toc(self, entries, title="İÇİNDEKİLER"):
        """entries: [(seviye, metin, sayfa)] — önbelleğe alınmış sonuçla TOC alanı (Word'de güncellenebilir)."""
        hp = self.doc.add_paragraph()
        r = hp.add_run(title)
        _set_font(r, BODY_FONT, 15, bold=True, color=HEAD_COLOR)
        hp.paragraph_format.space_after = Pt(12)
        first = self.doc.add_paragraph(style="Icindekiler 1")
        for typ, txt in (("begin", None), ("instr", 'TOC \\o "1-2" \\h \\z \\u'), ("separate", None)):
            run = first.add_run()
            if typ == "instr":
                it = OxmlElement("w:instrText")
                it.set(qn("xml:space"), "preserve")
                it.text = f" {txt} "
                run._r.append(it)
            else:
                fc = OxmlElement("w:fldChar")
                fc.set(qn("w:fldCharType"), typ)
                run._r.append(fc)
        paras = []
        for i, (lvl, text, page) in enumerate(entries):
            para = first if i == 0 else self.doc.add_paragraph(style=f"Icindekiler {lvl}")
            if i == 0:
                para.style = self.doc.styles[f"Icindekiler {lvl}"]
            para.add_run(f"{text}\t{page}")
            paras.append(para)
        end = paras[-1].add_run()
        fc = OxmlElement("w:fldChar")
        fc.set(qn("w:fldCharType"), "end")
        end._r.append(fc)

    def _normalize_xml(self):
        """OOXML şemasının istediği alt eleman sırasını uygula (Word uyumluluğu için)."""
        orders = {
            "tblPr": ["tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize", "tblStyleColBandSize",
                      "tblW", "jc", "tblCellSpacing", "tblInd", "tblBorders", "shd", "tblLayout", "tblCellMar",
                      "tblLook", "tblCaption", "tblDescription"],
            "tcPr": ["cnfStyle", "tcW", "gridSpan", "hMerge", "vMerge", "tcBorders", "shd", "noWrap", "tcMar",
                     "textDirection", "tcFitText", "vAlign", "hideMark"],
            "trPr": ["cnfStyle", "divId", "gridBefore", "gridAfter", "wBefore", "wAfter", "cantSplit", "trHeight",
                     "tblHeader", "tblCellSpacing", "jc", "hidden"],
        }
        body = self.doc.element.body
        for tag, order in orders.items():
            rank = {qn(f"w:{n}"): i for i, n in enumerate(order)}
            for el in body.iter(qn(f"w:{tag}")):
                kids = list(el)
                kids.sort(key=lambda k: rank.get(k.tag, len(order)))
                for k in kids:
                    el.remove(k)
                for k in kids:
                    el.append(k)
        zoom = self.doc.settings.element.find(qn("w:zoom"))
        if zoom is not None and zoom.get(qn("w:percent")) is None:
            zoom.set(qn("w:percent"), "100")

    def save(self, path):
        self._normalize_xml()
        self.doc.save(path)
