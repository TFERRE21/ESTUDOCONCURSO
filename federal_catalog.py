"""Verified published programmes, not predictions of unopened notices.
RFB: DOU 18 Dec 2026, annex I, pp. 148–152.
BCB: historical 2024 (Analista, ret. 4) and 2013 (Técnico/Procurador).
The numeric items in the JSON are the public edital's syllabus; grouping is pedagogical.
"""
import hashlib
import json
from pathlib import Path
from collections import OrderedDict

PROGRAM = {rid:json.loads((Path(__file__).parent / ("data/federal_"+rid+".json")).read_text(encoding="utf-8"))
           for rid in ("rfb-a","rfb-t","bcb-ae","bcb-at","bcb-ta","bcb-ts","bcb-p")}
RFB_PDF = "https://www.gov.br/receitafederal/pt-br/assuntos/noticias/2026/dezembro/comunicado-receita-federal-publica-edital-de-concurso-para-a-carreira-tributaria-e-aduaneira/edital.pdf"
RFB_URL = "https://conhecimento.fgv.br/concursos/rfb26"
BCB_URL = "https://www.bcb.gov.br/acessoinformacao/concursospublicos"
BCB_A = "https://cdn.cebraspe.org.br/concursos/BCB_24/arquivos/ED_1_BCB_23_ABERTURA_ATUALIZADO_RET_4.PDF"
BCB_T = "https://www.bcb.gov.br/htms/concursos/analista2013/Ed_1_2013_BACEN_ABT_AT.pdf"
BCB_P = "https://www.bcb.gov.br/content/acessoinformacao/procuradores2013/CONPROCURADOR20130806112351-ED_1_2013_BACEN_PGBC_13_ABT.PDF"
GROUPS = {"rfb":"Receita Federal do Brasil — RFB","bcb":"Banco Central do Brasil — preparação pré-edital"}
HIST = ("Preparação para o concurso autorizado de 170 vagas (100 Auditor, 50 Técnico, 20 Procurador). "
        "Novo edital não confirmado em 21/12/2026. Programa e áreas históricos; futuras regras e distribuição de vagas por área podem mudar. "
        "Estude legislação vigente e confira retificações; normas revogadas da seleção anterior não constituem regra atual.")
def key(slug):return hashlib.sha256(("estudoconcurso-federal-"+slug).encode()).hexdigest()
EXAMS = {
 "rfb":dict(group="rfb",title=GROUPS["rfb"],board="FGV",url=RFB_URL,pdf=RFB_PDF,
      state="programa cadastrado",started="21/12/2026",deadline="04/02/2027",
      notice="Edital de abertura publicado em 18/12/2026",
      detail="146 vagas imediatas. Inscrições de 21/12/2026 a 04/02/2027 (16h, horário de Brasília). Consulte eventuais retificações na FGV.",
      roles={"rfb-a":"Auditor-Fiscal da Receita Federal","rfb-t":"Analista-Tributário da Receita Federal"}),
 "bcb-a":dict(group="bcb",title="Banco Central — Auditor (base Analista 2024)",board="FGV",url=BCB_URL,pdf=BCB_A,
      state="preparação pré-edital",notice="Edital BCB 2024 — Analista, atualizado até retificação 4 (banca Cebraspe)",detail=HIST,
      roles={"bcb-ae":"Auditor — Economia e Finanças (área histórica)","bcb-at":"Auditor — Tecnologia da Informação (área histórica)"}),
 "bcb-t":dict(group="bcb",title="Banco Central — Técnico (base 2013)",board="FGV",url=BCB_URL,pdf=BCB_T,
      state="preparação pré-edital",notice="Edital BACEN 2013 — Técnico (banca Cespe/UnB)",detail=HIST,
      roles={"bcb-ta":"Técnico — Suporte Técnico-Administrativo (área histórica)","bcb-ts":"Técnico — Segurança Institucional (área histórica)"}),
 "bcb-p":dict(group="bcb",title="Banco Central — Procurador (base 2013)",board="Cebraspe",url=BCB_URL,pdf=BCB_P,
      state="preparação pré-edital",notice="Edital BACEN 2013 — Procurador (banca Cespe/UnB)",detail=HIST,
      roles={"bcb-p":"Procurador do Banco Central (programa histórico)"}),
}
BY_KEY={key(k):v for k,v in EXAMS.items()}
def role_id(exam_key,name):
    e=BY_KEY.get(exam_key)
    return next((rid for rid,n in e["roles"].items() if n==name),None) if e else None
def stages(rid):
    rows=[]
    for d in PROGRAM[rid]:
        for t in d["topics"]:rows.append(dict(subject=d["subject"],scope=t,section=d["section"]))
    if rid.startswith("rfb"):
        rows.append(dict(subject="Prova discursiva",scope="Estudo de caso: planejamento, fundamentação, resposta técnica e revisão de texto de 20 a 30 linhas",section="Preparação complementar — discursiva"))
    return rows
def metadata(exam_key,name):
    rid=role_id(exam_key,name)
    if not rid:return None
    e=BY_KEY[exam_key]
    matrix=[dict(subject=d["subject"],section=d["section"],questions=d["questions"],
                 points=d["questions"]*(2 if rid.startswith("rfb") and d["section"]=="Conhecimentos específicos" else 1)
                 if d["questions"] is not None else None) for d in PROGRAM[rid]]
    if rid=="rfb-a":
        facts="30 vagas imediatas | remuneração inicial R$ 22.921,71 | graduação reconhecida pelo MEC | taxa R$ 230,00."
        rules="Objetiva: 140 questões, 220 pontos; 60 básicas (1 ponto) e 80 específicas (2 pontos). Mínimo de 50% em cada módulo e vedado zerar disciplina. Discursiva: duas questões (30 pontos cada), de Direito Tributário e Legislação Aduaneira, 20 a 30 linhas por resposta."
    elif rid=="rfb-t":
        facts="116 vagas imediatas | remuneração inicial R$ 12.735,99 | graduação reconhecida pelo MEC | taxa R$ 130,00."
        rules="Objetiva: 140 questões, 220 pontos; 60 básicas (1 ponto) e 80 específicas (2 pontos). Mínimo de 50% em cada módulo e vedado zerar disciplina. Discursiva: uma questão (30 pontos), de Direito Tributário e Previdenciário, 20 a 30 linhas."
    elif rid.startswith("bcb-a"):
        facts="100 vagas de Auditor autorizadas para a nova seleção; divisão entre áreas não confirmada."
        rules="Matriz da prova histórica de 2024: 50 itens básicos e 70 específicos; atualidades na discursiva. Banca anterior Cebraspe. A matriz serve apenas de referência, não é uma previsão da prova FGV."
    elif rid.startswith("bcb-t"):
        facts="50 vagas de Técnico autorizadas; áreas, requisitos e nova matriz dependem do edital."
        rules="Programa histórico de 2013. Pesos e formato da futura prova não estão confirmados."
    else:
        facts="20 vagas de Procurador autorizadas; requisitos e matriz dependem do novo edital."
        rules="Programa histórico de 2013 (grupos I, II e III); consultar edital e retificações anteriores e legislação em vigor, sobretudo CPC, licitações, trabalhista e previdenciário."
    return dict(group=e["group"],title=GROUPS[e["group"]],notice=e["notice"],detail=e["detail"],official_pdf=e["pdf"],official_page=e["url"],
                role=name,board=e["board"],facts=facts,rules=rules,matrix=matrix,total=len(stages(rid)),historical=e["group"]=="bcb",rid=rid)
def vertical_pdf(exam_key,name):
    meta=metadata(exam_key,name)
    if not meta:raise ValueError("Cargo não localizado")
    from io import BytesIO
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle
    b=BytesIO(); ink=colors.HexColor("#183049"); green=colors.HexColor("#17654e")
    doc=SimpleDocTemplate(b,pagesize=A4,rightMargin=40,leftMargin=40,topMargin=43,bottomMargin=43,title=meta["title"]+" — "+name,author="EstudoConcurso")
    h=ParagraphStyle("H",fontName="Helvetica-Bold",fontSize=13,leading=17,textColor=green,spaceBefore=12,spaceAfter=6,keepWithNext=True)
    body=ParagraphStyle("B",fontName="Helvetica",fontSize=10,leading=14,textColor=ink,spaceAfter=5)
    title=ParagraphStyle("Title",parent=h,fontSize=20,leading=24)
    story=[]
    def p(t,style=body):story.append(Paragraph(escape(str(t)),style))
    p("ESTUDOCONCURSO | Edital verticalizado",title);p(meta["title"],h);p(name,h);p(meta["notice"]);p(meta["detail"]);p(meta["facts"]);p(meta["rules"]);p("Fonte do programa: "+meta["official_pdf"]);p("Página oficial: "+meta["official_page"])
    p("Matriz de disciplinas "+("(histórica)" if meta["historical"] else "e pesos"),h)
    table=[["Disciplina","Questões/itens","Pontos*"]]
    for r in meta["matrix"]:
        table.append([Paragraph(escape(r["subject"]),body),str(r["questions"]) if r["questions"] is not None else "—",str(r["points"]) if r["points"] is not None and not meta["historical"] else "—"])
    t=Table(table,colWidths=[325,90,70],repeatRows=1,hAlign="LEFT");t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),green),("TEXTCOLOR",(0,0),(-1,0),colors.white),("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"),("VALIGN",(0,0),(-1,-1),"TOP"),("ALIGN",(1,0),(-1,-1),"CENTER"),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#eef3f5")])]))
    story.append(t);p("* Pontos da objetiva conforme edital RFB. No BCB, não há pesos confirmados para a nova seleção.")
    p(f"Sequência de {meta['total']} etapas (agrupamento pedagógico, não pesos por assunto)",h)
    last=None
    for i,r in enumerate(stages(meta["rid"]),1):
        group=(r["section"],r["subject"])
        if last!=group:p(" | ".join(group),h);last=group
        p(f"{i:03d}. [  ] {r['scope']}")
    def footer(c,d):
        c.setFont("Helvetica",8);c.setFillColor(ink);c.drawString(40,22,"EstudoConcurso • Consulte o edital oficial e as retificações");c.drawRightString(A4[0]-40,22,str(d.page))
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return b.getvalue()
