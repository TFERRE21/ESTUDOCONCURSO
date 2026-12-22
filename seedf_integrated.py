"""Edition 50/2026: integrated study plan for roles 73 and 74.
The numbered references are the submitted official syllabus; one immutable
sequence, shared fundamentals, separate specific scopes. Legacy matches are
one-to-one by stage number in the existing SEEDF sequence and read-only.
"""
import hashlib
import json
from pathlib import Path
from copy import copy
from stage_summary import monthly_review

KEY=hashlib.sha256(b"seedf-edital-50-2026-integrado-73-74-v1").hexdigest()
TITLE="SEEDF — Edital 50/2026 (21/12/2026)"
ROLE="Plano integrado oficial — Monitor (74) + Apoio Administrativo (73)"
URL="https://quadrix.org.br/informacoes/3081/"
SOURCE="Edital nº 50, de 21/12/2026 (publicação 22/12/2026), itens 11, 13 e 22: "+URL
DETAIL=("Provas em 06/06/2027: Monitor de manhã e Apoio Administrativo à tarde. "
        "Cada objetiva: 30 itens básicos, 40 complementares, 50 específicos (C/E: +1/-1/0). "
        "Redação: 20–30 linhas, 40 pontos. Inscrições: 26/01 a 08/03/2027. "
        "Plano conjunto de estudo, não um terceiro cargo do concurso.")
ROWS=json.loads((Path(__file__).parent/"data/seedf_integrated_50.json").read_text(encoding="utf-8"))
def stages():
    return ROWS
def metadata():
    return dict(title=TITLE,role=ROLE,notice=SOURCE,detail=DETAIL,total=len(ROWS),
                common=sum(r["section"].startswith("Comuns") for r in ROWS),
                monitor=sum(r["section"].startswith("Exclusivos · Monitor") for r in ROWS),
                apoio=sum(r["section"].startswith("Exclusivos · Apoio") for r in ROWS))

def inherit(summary, row, previous):
    """Preserve actual numeric results and notes without guessing completion.
    Prior stages that only partially cover the current scope are in progress.
    Once a new stage is edited its own override takes precedence.
    This never writes or mutates the pre-edital history.
    """
    if summary.has_override:return summary
    old=[previous[i] for i in row["legacy"] if i in previous]
    touched=[e for e in old if e.status!="Pendente" or e.studied_on or e.questions is not None or e.minutes is not None or e.notes]
    if not touched:return summary
    x=copy(summary)
    def sum_field(field):
        vals=[getattr(e,field) for e in touched if getattr(e,field) is not None]
        return sum(vals) if vals else None
    x.status="Concluído" if row["exact"] and len(old)==len(row["legacy"]) and all(e.status=="Concluído" for e in old) else "Em andamento"
    x.studied_on=max((e.studied_on for e in touched if e.studied_on),default=None)
    for field in ("questions","correct","minutes"):setattr(x,field,sum_field(field))
    x.scored=sum(e.scored or 0 for e in touched)
    x.notes="\n\n".join(dict.fromkeys(e.notes for e in touched if e.notes))
    x.review_on=monthly_review(x.studied_on)
    x.review_done=bool(x.review_on and any(e.review_on==x.review_on for e in touched) and all(e.review_done for e in touched if e.review_on==x.review_on))
    x.updated=max((e.updated for e in touched if e.updated),default=None)
    x.version="seedf50:"+hashlib.sha256(json.dumps([(e.stage,e.version) for e in old],ensure_ascii=False).encode()).hexdigest()
    return x

def vertical_pdf():
    from io import BytesIO
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph
    b=BytesIO()
    h=ParagraphStyle("H",fontName="Helvetica-Bold",fontSize=13,leading=17,textColor=colors.HexColor("#17654e"),spaceBefore=10,spaceAfter=4,keepWithNext=True)
    p=ParagraphStyle("B",fontName="Helvetica",fontSize=10,leading=14,spaceAfter=5,textColor=colors.HexColor("#183049"))
    story=[]
    def add(s,style=p):story.append(Paragraph(escape(s),style))
    add("ESTUDOCONCURSO | Edital verticalizado integrado",h)
    add(TITLE,h);add(ROLE,h);add(DETAIL);add(SOURCE)
    add("Estude os conhecimentos comuns uma vez. Os números de etapas são uma organização pedagógica. O original não contém marcações de nenhum usuário.")
    last=None
    for i,r in enumerate(ROWS,1):
        group=(r["section"],r["subject"])
        if group!=last:add(" | ".join(group),h);last=group
        add(f"{i:03d}. [  ] {r['scope']} ({r['ref']})")
    def footer(c,d):
        c.setFont("Helvetica",8);c.drawString(40,24,"SEEDF — edital 50/2026 | Plano de estudos integrado");c.drawRightString(A4[0]-40,24,str(d.page))
    SimpleDocTemplate(b,pagesize=A4,rightMargin=40,leftMargin=40,topMargin=40,bottomMargin=42,title=ROLE,author="EstudoConcurso").build(story,onFirstPage=footer,onLaterPages=footer)
    return b.getvalue()
