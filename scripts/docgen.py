"""基于课程模板生成文档的通用工具：保留模板封面/样式，清空示例正文后追加内容。"""
import copy
import re

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


def set_cn_font(run, name="宋体", size=None, bold=None, color=None):
    run.font.name = name
    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), name)
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def replace_text(p, new):
    """保留第一个 run 的格式，替换整段文字。"""
    if p.runs:
        p.runs[0].text = new
        for r in p.runs[1:]:
            r.text = ""
    else:
        p.add_run(new)


def shade(cell, color="D9E2F3"):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    tc_pr.append(shd)


def set_borders(table):
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "808080")
        borders.append(el)
    tbl_pr.append(borders)


class TemplateDoc:
    """封装模板文档。cover_map：{封面段落原文: 新文字}。"""

    def __init__(self, template_path, cover_map=None, revisions=None, keep_after_first_table=False,
                 project="SprintBoard", max_revision_rows=6, header_map=None):
        from sprintboard.exporter import normalize_template
        self.doc = Document(template_path)
        normalize_template(self.doc, project)
        # 页眉文字常被拆成多个 run，按段落整体匹配后写回第一个文本节点
        for section in self.doc.sections:
            for p in section.header._element.iter(qn("w:p")):
                ts = list(p.iter(qn("w:t")))
                joined = "".join(t.text or "" for t in ts)
                new_text = joined
                for old, new in (header_map or {}).items():
                    new_text = new_text.replace(old, new)
                if ts and new_text != joined:
                    ts[0].text = new_text.strip()
                    ts[0].set(qn("xml:space"), "preserve")
                    for t in ts[1:]:
                        t.text = ""
        self.styles = {s.name for s in self.doc.styles}
        self.fig_no = 0
        self.tab_no = 0
        self.counters = [0, 0, 0]
        body = self.doc.element.body
        # 删除第一个表格（修改记录）之后的全部示例内容
        seen_table = False
        for el in list(body.iterchildren()):
            if el.tag == qn("w:sectPr"):
                continue
            if seen_table and not keep_after_first_table:
                body.remove(el)
            if el.tag == qn("w:tbl"):
                seen_table = True
        for p in self.doc.paragraphs:
            t = p.text.strip()
            for old, new in (cover_map or {}).items():
                if t == old or (old.endswith("*") and t.startswith(old[:-1])):
                    replace_text(p, new)
                    if p.style.name.startswith("封面标题") and len(new) > 14 and p.runs:
                        p.runs[0].font.size = Pt(24)   # 长标题缩小字号，避免封面折行
        if self.doc.tables:
            tbl = self.doc.tables[0]._tbl
            for tr in tbl.findall(qn("w:tr"))[max_revision_rows:]:
                tbl.remove(tr)
        if revisions and self.doc.tables:
            rows = self.doc.tables[0].rows
            for i, row in enumerate(rows[1:]):
                vals = revisions[i] if i < len(revisions) else ("", "", "", "")
                for cell, val in zip(row.cells, vals):
                    for extra in cell.paragraphs[1:]:
                        extra._element.getparent().remove(extra._element)
                    replace_text(cell.paragraphs[0], val)

    # ---------- 基本元素 ----------
    def style(self, *names):
        for n in names:
            if n in self.styles:
                return n
        return "Normal"

    def page_break(self):
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def toc(self, levels="1-3"):
        self.page_break()
        p = self.doc.add_paragraph(style=self.style("目录", "Normal"))
        p.add_run("目   录")
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p = self.doc.add_paragraph()
        r = p.add_run()
        for tag, text in (("begin", None), (None, f'TOC \\o "{levels}" \\h \\z'), ("separate", None),
                          (None, "（目录将在 Word 中右键“更新域”后生成）"), ("end", None)):
            if tag:
                fc = OxmlElement("w:fldChar")
                fc.set(qn("w:fldCharType"), tag)
                r._r.append(fc)
            elif "TOC" in text:
                it = OxmlElement("w:instrText")
                it.set(qn("xml:space"), "preserve")
                it.text = text
                r._r.append(it)
            else:
                t = OxmlElement("w:t")
                t.text = text
                r._r.append(t)
        self.page_break()

    def h(self, level, text):
        """标题：关闭模板的自动编号（部分模板的多级列表定义有误），改为手工编号。"""
        self.counters[level - 1] += 1
        for k in range(level, 3):
            self.counters[k] = 0
        number = ".".join(str(n) for n in self.counters[:level])
        para = self.doc.add_paragraph(f"{number}  {text}", style=f"Heading {level}")
        p_pr = para._p.get_or_add_pPr()
        num_pr = OxmlElement("w:numPr")
        for tag, val in (("w:ilvl", "0"), ("w:numId", "0")):
            el = OxmlElement(tag)
            el.set(qn("w:val"), val)
            num_pr.append(el)
        p_pr.insert(0, num_pr)
        return para

    def p(self, text, indent=True, bold_prefix=None):
        para = self.doc.add_paragraph(style=self.style("Normal Indent") if indent else "Normal")
        if bold_prefix:
            para.add_run(bold_prefix).bold = True
        para.add_run(text)
        return para

    def bullets(self, items, numbered=False):
        for i, it in enumerate(items, 1):
            prefix = f"（{i}）" if numbered else "• "
            self.p(prefix + it)

    def label(self, text):
        para = self.doc.add_paragraph()
        para.add_run(text).bold = True
        return para

    def code(self, text, size=8.5):
        for line in text.splitlines() or [""]:
            para = self.doc.add_paragraph(style=self.style("HTML Preformatted", "Normal"))
            para.paragraph_format.space_after = Pt(0)
            para.paragraph_format.space_before = Pt(0)
            run = para.add_run(line if line else " ")
            set_cn_font(run, "Consolas", size)
            run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "宋体")

    def figure(self, path, caption, width_cm=15.0):
        self.fig_no += 1
        para = self.doc.add_paragraph()
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        para.add_run().add_picture(str(path), width=Cm(width_cm))
        cap = self.doc.add_paragraph()
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        set_cn_font(cap.add_run(f"图{self.fig_no}  {caption}"), "宋体", 9)

    def table(self, header, rows, widths=None, caption=None, font_size=9, header_fill="D9E2F3"):
        if caption:
            self.tab_no += 1
            cap = self.doc.add_paragraph()
            cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            set_cn_font(cap.add_run(f"表{self.tab_no}  {caption}"), "宋体", 9)
        t = self.doc.add_table(rows=1 + len(rows), cols=len(header))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        if "Table Grid" in self.styles:
            t.style = "Table Grid"
        else:
            set_borders(t)
        for r, row in enumerate([header, *rows]):
            for c, val in enumerate(row):
                cell = t.cell(r, c)
                cell.text = ""
                run = cell.paragraphs[0].add_run(str(val))
                set_cn_font(run, "宋体", font_size, bold=(r == 0))
                if r == 0 and header_fill:
                    shade(cell, header_fill)
        if widths:
            for row in t.rows:
                for cell, w in zip(row.cells, widths):
                    cell.width = Cm(w)
        self.doc.add_paragraph()
        return t

    def case_table(self, title, purpose, cover_label, cover, pre, steps, expected, actual, note=""):
        """模板中的测试用例表（7 行 × 4 列，部分行合并）。"""
        t = self.doc.add_table(rows=7, cols=4)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        if "Table Grid" in self.styles:
            t.style = "Table Grid"
        else:
            set_borders(t)
        t.cell(0, 1).merge(t.cell(0, 3))
        for r in range(2, 7):
            t.cell(r, 0).merge(t.cell(r, 3))
        cells = {(0, 0): "用例名称", (0, 1): title, (1, 0): "测试目的", (1, 1): purpose, (1, 2): cover_label, (1, 3): cover,
                 (2, 0): "测试预置条件：\n" + pre, (3, 0): "测试步骤：\n" + steps, (4, 0): "期望结果：\n" + expected,
                 (5, 0): "实际结果：\n" + actual, (6, 0): "说明：\n" + (note or "无")}
        for (r, c), val in cells.items():
            cell = t.cell(r, c)
            cell.text = ""
            lines = val.split("\n")
            para = cell.paragraphs[0]
            for i, line in enumerate(lines):
                if i:
                    para = cell.add_paragraph()
                set_cn_font(para.add_run(line), "宋体", 9, bold=(i == 0 and r >= 2) or c in (0, 2) and r < 2)
        for (r, c) in ((0, 0), (1, 0), (1, 2)):
            shade(t.cell(r, c))
        self.doc.add_paragraph()

    def save(self, path):
        self.doc.save(str(path))
        print("已生成", path)


def clean_json_for_doc(text):
    return re.sub(r'"token": "[^"]+"', '"token": "Xb3k…（43 位随机串）"', text)


__all__ = ["TemplateDoc", "set_cn_font", "clean_json_for_doc", "copy"]
