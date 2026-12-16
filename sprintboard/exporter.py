"""把用户故事导出为课程《用户故事文档》格式的 Word 文件。

- 不提供模板时，从空白文档生成与课程模板版式一致的文档；
- 提供模板（课程下发的 .docx）时，保留模板封面与样式，删除示例故事后追加真实故事。
"""
import io
from datetime import date

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from .validators import PRIORITY_LABELS, STATUS_LABELS
from .workflow import acceptance_items


def _set_cn_font(run, name="宋体", size=None, bold=None):
    run.font.name = name
    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), name)
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold


def _para(doc, text, size=10.5, bold=False, align=None, font="宋体"):
    p = doc.add_paragraph()
    _set_cn_font(p.add_run(text), font, size, bold)
    if align is not None:
        p.alignment = align
    return p


def _replace_paragraph_text(p, old, new):
    if old in p.text and p.runs:
        text = p.text.replace(old, new)
        p.runs[0].text = text
        for r in p.runs[1:]:
            r.text = ""


def _shade(cell, color="D9E2F3"):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.makeelement(qn("w:shd"), {qn("w:val"): "clear", qn("w:color"): "auto", qn("w:fill"): color})
    tc_pr.append(shd)


def _fill_cover_from_scratch(doc, project, author):
    _para(doc, f"{project['name']}用户故事", 22, True, WD_ALIGN_PARAGRAPH.CENTER, "黑体")
    _para(doc, "User Story", 14, False, WD_ALIGN_PARAGRAPH.CENTER, "Times New Roman")
    _para(doc, f"项目名称：{project['name']}")
    _para(doc, "摘要    ：本文档由 SprintBoard 自动导出，系统阐述项目开发过程中的具体需求以及验收条件，"
               "作为项目设计、测试和验收的标准。")
    _para(doc, "版权所有：（除特别允许否则只在项目组内部使用）")
    _para(doc, "修改记录：")
    t = doc.add_table(rows=2, cols=4)
    t.style = "Table Grid"
    for i, h in enumerate(("日期", "版本", "说明", "作者")):
        t.cell(0, i).text = h
        _shade(t.cell(0, i))
    for i, val in enumerate((date.today().isoformat(), "V1.0", "由 SprintBoard 导出用户故事", author)):
        t.cell(1, i).text = val


def normalize_template(doc, project_name):
    """清理课程模板中的遗留设置：页眉页脚中的 XXX 占位符、非 1 起始的页码、正文段落上的大纲级别。"""
    import re
    for section in doc.sections:
        for part in (section.header, section.footer, section.first_page_header, section.first_page_footer):
            for t in part._element.iter(qn("w:t")):
                if t.text and re.search(r"X{3,}", t.text):
                    t.text = re.sub(r"X{3,}", project_name, t.text)
        pg = section._sectPr.find(qn("w:pgNumType"))
        if pg is not None and pg.get(qn("w:start")):
            pg.set(qn("w:start"), "1")
    # 封面等非标题段落/样式上的大纲级别会被目录误收录，予以清除
    for el in doc.element.body.iter(qn("w:outlineLvl")):
        el.getparent().remove(el)
    for style in doc.styles:
        if style.name.startswith("Heading") or style.element.pPr is None:
            continue
        for el in style.element.pPr.findall(qn("w:outlineLvl")):
            style.element.pPr.remove(el)


def _outline(paragraph, level=0):
    p_pr = paragraph._p.get_or_add_pPr()
    el = p_pr.makeelement(qn("w:outlineLvl"), {qn("w:val"): str(level)})
    p_pr.append(el)


def _fill_cover_from_template(doc, project, author):
    """模板模式：替换封面占位符，删除示例故事（从第一个“【”开头的段落起全部删除）。"""
    normalize_template(doc, project["name"])
    body = doc.element.body
    started = False
    for el in list(body.iterchildren()):
        if el.tag == qn("w:sectPr"):
            continue
        if not started and el.tag == qn("w:p"):
            text = "".join(t.text or "" for t in el.iter(qn("w:t")))
            if text.strip().startswith("【"):
                started = True
        if started:
            body.remove(el)
    for p in doc.paragraphs:
        _replace_paragraph_text(p, "项目名称：XXXX", f"项目名称：{project['name']}")
        _replace_paragraph_text(p, "本文档主要XXXXXX", f"本文档记录{project['name']}项目的全部用户故事")
        if p.text.strip() == "XXX用户故事":
            _replace_paragraph_text(p, "XXX", project["name"])
        if p.text.strip() == "XXXXXX":
            _replace_paragraph_text(p, "XXXXXX", "SprintBoard 导出")
    if doc.tables:
        rows = doc.tables[0].rows
        if len(rows) > 1:
            vals = (date.today().isoformat(), "V1.0", "由 SprintBoard 导出用户故事", author)
            for cell, val in zip(rows[1].cells, vals):
                cell.text = val


def _add_story(doc, story, sprint_names):
    title = _para(doc, f"【{story['key']}】{story['title']}", 12, True, font="黑体")
    _outline(title, 0)  # 使故事标题出现在目录和导航窗格中
    _para(doc, "基本信息", 10.5, True)
    t = doc.add_table(rows=4, cols=4)
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    assignees = ";".join(a["nickname"] for a in story["assignees"]) or "未分配"
    cells = [
        ("优先级", story["priority"], "迭代", sprint_names.get(story["sprint_id"], "产品待办列表")),
        ("状态", STATUS_LABELS[story["status"]], "处理人", assignees),
        ("预计开始", story["planned_start"] or "-", "预计结束", story["planned_end"] or "-"),
        ("需求分类", story["category"] or "-", "创建人", story["creator_name"]),
    ]
    for r, row in enumerate(cells):
        for c, val in enumerate(row):
            t.cell(r, c).text = str(val)
            if c % 2 == 0:
                _shade(t.cell(r, c))
    _para(doc, "详细信息", 10.5, True)
    _para(doc, f"作为：{story['role_as']}")
    _para(doc, f"我希望：{story['want']}")
    _para(doc, f"以便：{story['so_that']}")
    p = _para(doc, f"故事点：{story['points'] if story['points'] is not None else '未估算'}"
                   f"    优先级：{PRIORITY_LABELS[story['priority']]}")
    p.runs[0].font.color.rgb = RGBColor(0x59, 0x59, 0x59)
    _para(doc, "验收条件：")
    items = acceptance_items(story["acceptance"]) or ["（暂无）"]
    for i, item in enumerate(items, 1):
        _para(doc, f"（{i}）{item}")


def build_user_story_docx(project, stories, sprint_names, author, template_path=None):
    """生成 .docx 字节串。sprint_names: {sprint_id: 名称}。"""
    if template_path:
        doc = Document(template_path)
        _fill_cover_from_template(doc, project, author)
    else:
        doc = Document()
        _fill_cover_from_scratch(doc, project, author)
    for story in stories:
        _add_story(doc, story, sprint_names)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
