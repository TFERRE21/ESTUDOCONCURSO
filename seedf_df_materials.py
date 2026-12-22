"""Curated independent SEEDF PDFs; no network or model calls at publication."""
from pathlib import Path
from hashlib import sha256
from functools import lru_cache
from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, KeepTogether, Table, TableStyle
import seedf_integrated

STAGES=tuple(range(36,46))
DATA=Path(__file__).parent/"data"/"seedf_df"
EDITION="seedf-df-2026-12-22-v1"
DATE="22/12/2026"
NAVY=colors.HexColor("#17324D")
RED=colors.HexColor("#A51D22")
TEAL=colors.HexColor("#17654E")
GRAY=colors.HexColor("#516579")

@lru_cache(maxsize=10)
def lesson(n):
    if n not in STAGES:raise ValueError(n)
    raw=(DATA/f"{n}.txt").read_bytes()
    rows={"title":None,"sections":[],"questions":[],"sources":[]}
    for i,line in enumerate(raw.decode("utf-8").splitlines(),1):
        if not line.strip():continue
        fields=line.split("|");k=fields.pop(0)
        if k=="T" and len(fields)==1 and rows["title"] is None:rows["title"]=fields[0]
        elif k=="S" and len(fields)==4:rows["sections"].append(tuple(fields))
        elif k=="Q" and len(fields)==3 and fields[0] in ("C","E"):rows["questions"].append(tuple(fields))
        elif k=="F" and len(fields)==2 and fields[1].startswith("https://"):rows["sources"].append(tuple(fields))
        else:raise ValueError(f"Registro inválido: {n}:{i}")
        if not all(x.strip() for x in fields):raise ValueError(f"Campo vazio: {n}:{i}")
    if not rows["title"] or len(rows["sections"])<6 or len(rows["questions"])<12 or not rows["sources"]:raise ValueError(n)
    rows["version"]=sha256(EDITION.encode()+b"\0"+raw).hexdigest()
    return rows

def matches(exam_key,ordinal,subject,scope):
    if exam_key!=seedf_integrated.KEY or ordinal not in STAGES:return False
    row=seedf_integrated.ROWS[ordinal-1]
    return (subject,scope)==(row["subject"],row["scope"])

def pdf_bytes(n):
    d=lesson(n);row=seedf_integrated.ROWS[n-1];b=BytesIO()
    body=ParagraphStyle("Body",fontName="Helvetica",fontSize=10.8,leading=14.4,textColor=NAVY,spaceAfter=6)
    heading=ParagraphStyle("Heading",parent=body,fontName="Helvetica-Bold",fontSize=14,leading=18,spaceBefore=9,spaceAfter=7,keepWithNext=True)
    top=ParagraphStyle("Top",parent=body,fontName="Helvetica-Bold",fontSize=26,leading=29,spaceAfter=12)
    small=ParagraphStyle("Small",parent=body,fontSize=9.1,leading=11.8,textColor=GRAY,spaceAfter=5)
    simple=ParagraphStyle("Simple",parent=body,backColor=colors.HexColor("#EDF5F2"),borderPadding=7,spaceBefore=3,spaceAfter=9)
    alert=ParagraphStyle("Alert",parent=body,textColor=RED,fontName="Helvetica-Bold",backColor=colors.HexColor("#FFF1F0"),borderPadding=7,spaceBefore=3,spaceAfter=10)
    question=ParagraphStyle("Question",parent=body,spaceBefore=3,spaceAfter=6)
    answer=ParagraphStyle("Answer",parent=body,fontSize=10.6,leading=13.5,spaceBefore=3,spaceAfter=5)
    link=ParagraphStyle("Link",parent=small,textColor=TEAL,wordWrap="CJK")
    story=[]
    def p(s,style=body):return Paragraph(escape(s),style)
    def labeled(label,s,style=body):return Paragraph("<b>"+escape(label)+"</b> "+escape(s),style)
    story.extend([p(f"SEEDF  •  EDITAL 50/2026  •  ETAPA {n}",small),p(d["title"],top),
                  p("Conhecimentos básicos comuns — Monitor (74) e Apoio Administrativo (73) | Quadrix",small),
                  labeled("Escopo:",row["scope"]),p(f"{len(d['sections'])} blocos de teoria  •  {len(d['questions'])} itens autorais C/E com gabarito comentado",heading),
                  p("Como estudar",heading),p("Leia a teoria em sequência; use os exemplos simples para fixar. Revise os quadros em vermelho, resolva os itens sem consultar as respostas e releia as explicações dos erros. A cor indica prioridade pedagógica, não previsão garantida de cobrança."),
                  p("Material de estudo autoral. Nos temas legais, a explicação segue os dispositivos do recorte do edital; não é transcrição literal integral. Consulte os textos oficiais ao final para a literalidade e eventuais alterações ou decisões posteriores.",small),
                  p("Roteiro de conteúdo",heading)])
    for i,(title,*_) in enumerate(d["sections"],1):story.append(p(f"{i:02d}  {title}",small))
    story.append(PageBreak())
    story.append(p("Teoria e aplicação",heading))
    for title,theory,easy,red in d["sections"]:
        story.append(KeepTogether([p(title,heading),p(theory),labeled("Em linguagem simples:",easy,simple),labeled("ATENÇÃO À QUADRIX:",red,alert)]))
    story.append(PageBreak())
    story.extend([p("Revisão de prova",top),p("Releia os pontos de atenção antes de partir para o simulado. Cubra as respostas e marque C, E ou deixe em branco.",body)])
    for i,(title,_,__,red) in enumerate(d["sections"],1):
        story.append(p(f"{i:02d}. {red}",alert))
    story.append(PageBreak())
    story.extend([p("Simulado autoral — certo ou errado",top),p(f"{len(d['questions'])} itens inéditos de treinamento no formato da Quadrix. Não são questões oficiais nem reprodução de prova. Julgue cada afirmação como certa ou errada.",body),
                  p("Na sua prova, confira as regras de pontuação do edital. Para este treino: +1 por acerto, −1 por erro e 0 em branco.",small)])
    for i,(_,q,__) in enumerate(d["questions"],1):
        story.append(KeepTogether([p(f"{i:02d}. {q}",question),p("(   ) Certo     (   ) Errado     (   ) Em branco",small)]))
    story.append(PageBreak())
    story.extend([p("Gabarito e comentários",top),p("Confira somente após resolver os itens. Anote o motivo do erro, não apenas a alternativa.",body)])
    for i,(g,q,comment) in enumerate(d["questions"],1):
        story.append(labeled(f"{i:02d} — {'CERTO' if g=='C' else 'ERRADO'}.",comment,answer))
    story.extend([Spacer(1,8),p("Fontes oficiais e atualização",heading),
        p(f"Consulta de referência: {DATE}. Use o edital e as normas consolidadas como referência de literalidade; a apostila é explicativa e não substitui a publicação oficial.",small)])
    for name,url in [("Edital SEEDF 50/2026 — Quadrix",seedf_integrated.URL),*d["sources"]]:
        story.append(p(name,small))
        story.append(Paragraph('<link href="'+escape(url)+'" color="#17654E">'+escape(url)+'</link>',link))
    def footer(c,doc):
        c.setFillColor(NAVY);c.rect(0,A4[1]-17,A4[0],17,fill=1,stroke=0)
        c.setFont("Helvetica-Bold",8.5);c.setFillColor(GRAY)
        c.drawString(42,A4[1]-32,f"ESTUDOCONCURSO  /  DF E LEGISLAÇÃO BÁSICA  /  ETAPA {n}")
        c.setStrokeColor(colors.HexColor("#D9E3E9"));c.line(42,39,A4[0]-42,39)
        c.setFont("Helvetica",8);c.drawString(42,25,f"SEEDF • Quadrix | Edição {DATE}")
        c.drawRightString(A4[0]-42,25,f"Página {doc.page}")
    SimpleDocTemplate(b,pagesize=A4,rightMargin=43,leftMargin=43,topMargin=48,bottomMargin=54,
        title=f"SEEDF — Etapa {n}: {d['title']}",author="EstudoConcurso",subject=f"{EDITION} {d['version']}").build(story,onFirstPage=footer,onLaterPages=footer)
    return b.getvalue()

if __name__=="__main__":
    from pdf_catalog import validate_pdf
    out=Path("output/pdf/seedf_df");out.mkdir(parents=True,exist_ok=True)
    total_pages=total_items=0
    for n in STAGES:
        data=pdf_bytes(n);reader=validate_pdf(data);pages=len(reader.pages);items=len(lesson(n)["questions"])
        (out/f"SEEDF_50_Etapa_{n}.pdf").write_bytes(data)
        print(n,pages,items)
        total_pages+=pages;total_items+=items
    print("TOTAL",total_pages,total_items)
