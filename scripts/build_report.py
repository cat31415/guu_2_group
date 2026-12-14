"""Build the report from the retained university template and docs/report.md.
Run with the bundled document Python runtime. Sources are never overwritten.
"""
import copy
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZipFile
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ROW_HEIGHT_RULE, WD_CELL_VERTICAL_ALIGNMENT
from docx.shared import Mm, Pt
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from PIL import Image

ROOT=Path(__file__).resolve().parent.parent
SOURCE=ROOT/'ПО_отчет_примерная_структура_23_12_2024 (1).docx'
OUT=ROOT/'output/documents/Отчёт_CRM_Квартал.docx'
TEXT=ROOT/'docs/report.md'
TMP=ROOT/'tmp'
TMP.mkdir(exist_ok=True)
text=TEXT.read_text()
source_sha=hashlib.sha256(SOURCE.read_bytes()).hexdigest()
with ZipFile(SOURCE) as z:
    inventory={n:{'bytes':len(z.read(n)),'sha256':hashlib.sha256(z.read(n)).hexdigest()} for n in z.namelist()}
(TMP/'template-package.json').write_text(json.dumps({'source':str(SOURCE),'sha256':source_sha,'parts':inventory},ensure_ascii=False,indent=2))

doc=Document(SOURCE)
body=doc._element.body
# Retain the source cover, executor sheet and contents title, remove its instruction pages.
for child in list(body)[19:]:
    body.remove(child)
# The original contents paragraph ended a section before the instruction page.
for sec in body[-1].xpath('./w:pPr/w:sectPr'):
    sec.getparent().remove(sec)
sectPr=OxmlElement('w:sectPr')
body.append(sectPr)

# Plain text replacements keep the original w:rPr, cell geometry and logo relations.
def replace_plain(element,old,new):
    nodes=element.xpath('.//w:t')
    for n in nodes:
        if old in (n.text or ''):
            n.text=n.text.replace(old,new)
            return
    # Some template text is split over equally formatted runs.
    joined=''.join(n.text or '' for n in nodes)
    if old in joined:
        joined=joined.replace(old,new)
        if nodes:
            nodes[0].text=joined
            for n in nodes[1:]:n.text=''

def set_cell_text(cell,value):
    p=cell.paragraphs[0]
    if p.runs:
        p.runs[0].text=value
        for run in p.runs[1:]:run.text=''
    else:p.add_run(value)
    for p2 in cell.paragraphs[1:]:
        p2._element.getparent().remove(p2._element)

replace_plain(body[6],'Институт информационных систем','[указать институт]')
replace_plain(body[6],'Кафедра информационных систем','[указать кафедру]')
replace_plain(body[9],'указываете свою тему','Разработка CRM-системы для автоматизации работы агентства недвижимости')
meta=doc.tables[2]
set_cell_text(meta.cell(0,3),'[указать код и направление]')
set_cell_text(meta.cell(1,3),'[указать программу]')
set_cell_text(meta.cell(2,1),'[курс]')
set_cell_text(meta.cell(2,3),'[группа]')
set_cell_text(meta.cell(2,6),'[форма]')
for i,row_index in enumerate([4,6,8,10],1):
    set_cell_text(meta.cell(row_index,5),f'[ФИО участника {i}]')
    meta.rows[row_index].height=Mm(15.3)
    meta.rows[row_index].height_rule=WD_ROW_HEIGHT_RULE.AT_LEAST
    for c in meta.rows[row_index].cells:
        c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.BOTTOM
# Remove the fifth participant's name and signature pattern.
for index in [13,12]:meta._tbl.remove(meta.rows[index]._tr)
replace_plain(meta._tbl,'Касаткина А.А.','[ФИО куратора]')
replace_plain(meta._tbl,'23 июня 2023 г.','[дата сдачи]')
# Reserve clear space for the curator's signature as well.
meta.rows[12].height=Mm(15.3);meta.rows[12].height_rule=WD_ROW_HEIGHT_RULE.AT_LEAST
replace_plain(body[13],'2024','2026')
# Preserve source furniture while shortening blank spacers for four signature areas.
for child in list(body)[:14]:
    if child.tag == qn('w:p') and not ''.join(child.xpath('.//w:t/text()')).strip() and not child.xpath('.//w:drawing'):
        body.remove(child)
executors=doc.tables[3]
for row in list(executors.rows)[5:]:executors._tbl.remove(row._tr)
for i,row in enumerate(executors.rows[1:],1):
    set_cell_text(row.cells[0],str(i));set_cell_text(row.cells[1],f'[ФИО участника {i}]')
    row.height=Mm(21);row.height_rule=WD_ROW_HEIGHT_RULE.AT_LEAST
    for para in row.cells[0].paragraphs:
        for num in para._p.xpath('./w:pPr/w:numPr'):num.getparent().remove(num)

# Template instruction pages explicitly prescribe these roles and dimensions.
for sec in doc.sections:
    sec.page_width=Mm(210);sec.page_height=Mm(297)
    sec.left_margin=Mm(20);sec.right_margin=Mm(10)
    sec.top_margin=Mm(20);sec.bottom_margin=Mm(20)
    sec.header_distance=Mm(10);sec.footer_distance=Mm(10)
    sec.different_first_page_header_footer=False
for name in ['Normal','Heading 1','Heading 2','Caption','TOC 1','TOC 2']:
    try:style=doc.styles[name]
    except KeyError:
        from docx.enum.style import WD_STYLE_TYPE
        style=doc.styles.add_style(name,WD_STYLE_TYPE.PARAGRAPH)
    style.font.name='Times New Roman';style.font.size=Pt(14);style.font.color.rgb=None
    rf=style.element.get_or_add_rPr().get_or_add_rFonts()
    for attr in ['ascii','hAnsi','eastAsia','cs']:rf.set(qn('w:'+attr),'Times New Roman')
    for attr in ['asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme']:rf.attrib.pop(qn('w:'+attr),None)
    pf=style.paragraph_format
    pf.space_after=Pt(0);pf.space_before=Pt(0);pf.line_spacing=1.5
    pf.first_line_indent=Mm(12.7);pf.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
    pf.widow_control=True
    if name.startswith('Heading'):
        style.font.bold=True;pf.first_line_indent=Mm(0);pf.alignment=WD_ALIGN_PARAGRAPH.CENTER
        pf.keep_with_next=True;pf.space_after=Pt(12);pf.space_before=Pt(12)
        pf.page_break_before=name=='Heading 1'
    if name=='Caption':
        style.font.size=Pt(12);pf.line_spacing=1;pf.first_line_indent=Mm(0);pf.alignment=WD_ALIGN_PARAGRAPH.CENTER;pf.space_after=Pt(10)
    if name.startswith('TOC'):
        style.font.size=Pt(12);pf.first_line_indent=Mm(0);pf.line_spacing=1.15;pf.space_after=Pt(3)
        if name=='TOC 2':pf.left_indent=Mm(5)
# The centered footer links through all retained sections.
footer=doc.sections[0].footer
p=footer.paragraphs[0]
p.clear();p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.first_line_indent=Mm(0)
fld=OxmlElement('w:fldSimple');fld.set(qn('w:instr'),'PAGE')
r=OxmlElement('w:r');rpr=OxmlElement('w:rPr');sz=OxmlElement('w:sz');sz.set(qn('w:val'),'24');rpr.append(sz);r.append(rpr);t=OxmlElement('w:t');t.text='1';r.append(t);fld.append(r);p._p.append(fld)

# Native TOC field, with a readable cache. On Word open it can update automatically.
headings=[(1 if line.startswith('# ') else 2,line.lstrip('#').strip()) for line in text.splitlines() if line.startswith(('# ','## '))]
page_cache=json.loads((TMP/'report-pages.json').read_text()) if (TMP/'report-pages.json').exists() else {}
contents_title=doc.paragraphs[-1]
contents_title.text='СОДЕРЖАНИЕ';contents_title.alignment=WD_ALIGN_PARAGRAPH.CENTER
contents_title.paragraph_format.first_line_indent=Mm(0)
for run in contents_title.runs:run.font.name='Times New Roman';run.font.size=Pt(14);run.bold=True
for i,(level,title) in enumerate(headings):
    p=doc.add_paragraph(style=f'TOC {level}')
    if i==0:
        run=p.add_run();begin=OxmlElement('w:fldChar');begin.set(qn('w:fldCharType'),'begin');run._r.append(begin)
        run=p.add_run();instr=OxmlElement('w:instrText');instr.set(qn('xml:space'),'preserve');instr.text=' TOC \\o "1-2" \\h \\z \\u ';run._r.append(instr)
        run=p.add_run();sep=OxmlElement('w:fldChar');sep.set(qn('w:fldCharType'),'separate');run._r.append(sep)
    p.add_run(f'{title}\t{page_cache.get(title,"—")}')
    p.paragraph_format.tab_stops.add_tab_stop(Mm(174),WD_ALIGN_PARAGRAPH.RIGHT)
    if i==len(headings)-1:
        run=p.add_run();end=OxmlElement('w:fldChar');end.set(qn('w:fldCharType'),'end');run._r.append(end)

# New body content follows the documented hierarchy, never the example's subject.
lines=text.splitlines();i=0;in_appendix=False;appendix_image_count=0
while i<len(lines):
    line=lines[i].strip()
    if not line:i+=1;continue
    if line.startswith('# '):
        title=line[2:];in_appendix=title.startswith('ПРИЛОЖЕНИЕ');appendix_image_count=0
        doc.add_heading(title,1);i+=1;continue
    if line.startswith('## '):doc.add_heading(line[3:],2);i+=1;continue
    if line.startswith('!['):
        match=re.fullmatch(r'!\[(.*?)\]\((.*?)\)',line)
        caption,path=match.groups();path=(TEXT.parent/path).resolve()
        if not path.exists():raise FileNotFoundError(path)
        with Image.open(path) as im:w,h=im.size
        width=min(180,140*w/h) if in_appendix else min(180,116*w/h)
        p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.first_line_indent=Mm(0);p.paragraph_format.keep_with_next=True
        if in_appendix:
            p.paragraph_format.page_break_before=appendix_image_count>0
            appendix_image_count+=1
        p.add_run().add_picture(str(path),width=Mm(width))
        doc.add_paragraph(caption,'Caption');i+=1;continue
    if line.startswith('|'):
        rows=[]
        while i<len(lines) and lines[i].strip().startswith('|'):
            parts=[c.strip() for c in lines[i].strip().strip('|').split('|')]
            if not all(re.fullmatch(r':?-+:?',c) for c in parts):rows.append(parts)
            i+=1
        table=doc.add_table(rows=0,cols=len(rows[0]));table.alignment=WD_TABLE_ALIGNMENT.CENTER
        table.autofit=False
        # Balanced widths give descriptive text more room.
        weights=[1]*len(rows[0])
        if len(weights)==3:weights=[.8,1.4,1.1]
        if len(weights)==4:weights=[1.2,1.15,1.2,1]
        for col,weight in zip(table.columns,weights):col.width=Mm(180*weight/sum(weights))
        for rid,values in enumerate(rows):
            cells=table.add_row().cells
            for c,value,weight in zip(cells,values,weights):
                c.width=Mm(180*weight/sum(weights));c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
                p=c.paragraphs[0];p.text=value
                p.paragraph_format.first_line_indent=Mm(0);p.paragraph_format.line_spacing=1;p.paragraph_format.space_before=Pt(3);p.paragraph_format.space_after=Pt(3)
                p.alignment=WD_ALIGN_PARAGRAPH.CENTER if rid==0 else WD_ALIGN_PARAGRAPH.LEFT
                p.paragraph_format.keep_with_next=rid<len(rows)-1
                for run in p.runs:run.font.name='Times New Roman';run.font.size=Pt(12);run.bold=rid==0
                tcPr=c._tc.get_or_add_tcPr();borders=OxmlElement('w:tcBorders')
                for side in ['top','left','bottom','right']:
                    node=OxmlElement('w:'+side);node.set(qn('w:val'),'single');node.set(qn('w:sz'),'4');node.set(qn('w:color'),'777777');borders.append(node)
                tcPr.append(borders)
            trPr=table.rows[-1]._tr.get_or_add_trPr();cant=OxmlElement('w:cantSplit');trPr.append(cant)
            if rid==0:
                header=OxmlElement('w:tblHeader');trPr.append(header)
        doc.add_paragraph();continue
    p=doc.add_paragraph(line)
    if line.startswith('Таблица '):
        p.paragraph_format.first_line_indent=Mm(0);p.paragraph_format.keep_with_next=True
        for r in p.runs:r.font.size=Pt(12)
    if line.startswith('Подпись куратора:'):
        p.paragraph_format.space_before=Pt(44)
        p.paragraph_format.keep_with_next=True
    if line.startswith('C ='):
        p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.first_line_indent=Mm(0)
    i+=1
settings=doc.settings.element
for e in settings.xpath('./w:updateFields'):settings.remove(e)
update=OxmlElement('w:updateFields');update.set(qn('w:val'),'true');settings.append(update)
doc.core_properties.title='Разработка CRM-системы для автоматизации работы агентства недвижимости'
doc.core_properties.author='[ФИО участников — заполнить]'
doc.core_properties.subject='Учебный проект Квартал CRM'
doc.core_properties.comments='ФИО и административные сведения заполняются по факту.'
OUT.parent.mkdir(parents=True,exist_ok=True);doc.save(OUT)
assert hashlib.sha256(SOURCE.read_bytes()).hexdigest()==source_sha
print(OUT)
