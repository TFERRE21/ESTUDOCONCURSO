"""Build original SES-DF study PDFs offline. Requires reportlab only for authoring."""
import base64
import io
import json
import pathlib
import zipfile
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, KeepTogether, HRFlowable

ROOT = pathlib.Path(__file__).resolve().parents[1]
NAVY = colors.HexColor("#163B55")
GREEN = colors.HexColor("#17654E")
GRAY = colors.HexColor("#43576A")
LIGHT = colors.HexColor("#EAF4F0")
styles = {
    "title": ParagraphStyle("T", fontName="Helvetica-Bold", fontSize=22, leading=26, textColor=NAVY, spaceAfter=12),
    "section": ParagraphStyle("H", fontName="Helvetica-Bold", fontSize=15, leading=19, textColor=GREEN, spaceAfter=10, spaceBefore=7),
    "scope": ParagraphStyle("Scope", fontSize=9.2, leading=13, textColor=GRAY, spaceAfter=12),
    "simple": ParagraphStyle("Simple", fontName="Helvetica-Bold", fontSize=11, leading=16, textColor=NAVY, backColor=LIGHT, borderPadding=10, spaceBefore=4, spaceAfter=14),
    "body": ParagraphStyle("Body", fontSize=10.8, leading=15.4, textColor=NAVY, spaceAfter=9, allowWidows=0, allowOrphans=0),
    "question": ParagraphStyle("Q", fontSize=11, leading=16, textColor=NAVY, spaceAfter=13),
    "answer": ParagraphStyle("A", fontSize=10.5, leading=15, textColor=NAVY, spaceAfter=9),
    "caption": ParagraphStyle("C", fontSize=9, leading=12.5, textColor=GRAY, spaceAfter=9),
    "reference": ParagraphStyle("R", fontSize=8.5, leading=12, textColor=GRAY, spaceAfter=6, splitLongWords=1),
}
def safe(value):
    return escape(value.replace("≥", ">=").replace("≤", "<=").replace("→", "->").replace("−", "-"))
def para(value, style="body"):
    return Paragraph(safe(value), styles[style])
def point(value):
    if ": " in value:
        head, rest = value.split(": ", 1)
        if len(head) < 85:
            return Paragraph("<b>"+safe(head)+":</b> "+safe(rest), styles["body"])
    return para(value)
def make_pdf(row):
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=43, rightMargin=43, topMargin=54, bottomMargin=48,
                            title=f"Etapa {row['stage']:02d} - {row['title']}", author="EstudoConcurso")
    story=[para(row["subject"],"caption"),para(f"Etapa {row['stage']:02d} - {row['title']}","title"),
           para("Conteúdo previsto na planilha: "+row["scope"],"scope"),
           para("Em palavras simples: "+row["summary"],"simple"),
           para("Teoria e aplicações","section")]
    story.extend(point(p) for p in row["points"])
    story.extend([PageBreak(),para("Treino autoral - estilo Cebraspe","title"),
                  para("Julgue cada item como certo (C) ou errado (E). Só consulte o gabarito após responder. Os itens são inéditos de preparação, não retirados de provas oficiais nem previsão garantida.","caption")])
    for i,item in enumerate(row["items"],1):
        story.append(para(f"{i:02d}.  [  ] C    [  ] E   |   {item['text']}","question"))
    if row["essay"]:
        story.append(para("Treino de discursiva","section"))
        for i,item in enumerate(row["essay"],1):
            story.append(para(f"Proposta {i}. {item['prompt']}","question"))
    story.append(PageBreak())
    story.append(para("Gabarito comentado","title"))
    for i,item in enumerate(row["items"],1):
        label="CERTO" if item["key"]=="C" else "ERRADO"
        story.append(Paragraph(f"<b>{i:02d}. {label}</b> — "+safe(item["explanation"]),styles["answer"]))
    if row["essay"]:
        story.append(para("Roteiros de correção da discursiva","section"))
        for i,item in enumerate(row["essay"],1):
            story.append(para(f"Proposta {i}. {item['answer']}"))
    story.extend([Spacer(1,8), HRFlowable(width="100%",color=colors.HexColor("#D3E0E4")),para("Referências para revisão e aprofundamento","section"),
                  para("Edital SES-DF nº 1, de 15/12/2026, conhecimentos gerais e específicos, Cargo 20. Material de estudo sintetizado em 17/12/2026. Consulte as versões vigentes, anexos, prazos e protocolos indicados no edital; não é prescrição clínica nem substitui a leitura da norma integral.","caption")])
    for ref in row["refs"]:
        story.append(para(ref,"reference"))
    def page(c, d):
        w,h=A4
        c.setFillColor(NAVY); c.rect(0,h-34,w,34,stroke=0,fill=1)
        c.setFont("Helvetica-Bold",10);c.setFillColor(colors.white)
        c.drawString(43,h-21,"ESTUDOCONCURSO  |  SES-DF - NUTRICIONISTA")
        c.setFont("Helvetica",9);c.drawRightString(w-43,h-21,f"Etapa {row['stage']:02d}/48")
        c.setStrokeColor(colors.HexColor("#D3E0E4"));c.line(43,34,w-43,34)
        c.setFont("Helvetica",8.5);c.setFillColor(GRAY)
        c.drawString(43,22,"Edital 15/12/2026  •  CEBRASPE  •  Material autoral")
        c.drawRightString(w-43,22,f"Página {d.page}")
    doc.build(story,onFirstPage=page,onLaterPages=page)
    return out.getvalue()

def main():
    rows=json.loads((ROOT/"data/nutricionista_2026.json").read_text(encoding="utf-8"))
    plan=json.loads((ROOT/"data/ses_df_2026.json").read_text(encoding="utf-8"))
    expected=[(d,t) for key in ("0","20") for d,ts in plan[key][1] for t in ts]
    assert len(rows)==len(expected)==48
    output=ROOT/"output/pdf";output.mkdir(parents=True,exist_ok=True)
    packed=io.BytesIO()
    with zipfile.ZipFile(packed,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for i,(row,scope) in enumerate(zip(rows,expected),1):
            assert row["stage"]==i and (row["subject"],row["scope"])==scope
            pdf=make_pdf(row)
            filename=f"etapa-{i:02d}.pdf"
            (output/filename).write_bytes(pdf)
            z.writestr(filename,pdf)
    # Text transport avoids a binary dependency in the Git publishing connector.
    encoded=base64.b64encode(packed.getvalue()).decode("ascii")
    chunk=((len(encoded)+15)//16)*4
    for n in range(4):
        (ROOT/f"data/nutricionista_pdfs_{n+1}.b64").write_text(encoded[n*chunk:(n+1)*chunk]+"\n",encoding="ascii")
    print(len(rows),"PDFs,",sum(len(r["items"]) for r in rows),"itens,",len(packed.getvalue()),"bytes compactados")
if __name__=="__main__":
    main()
