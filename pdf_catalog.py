"""Stable contest/cargo/step keys and clean source copies for the PDF library."""
import json
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader, PdfWriter

DATA = Path(__file__).resolve().parent / "data"

@lru_cache(maxsize=1)
def ses_plan():
    return json.loads((DATA / "ses_df_2026.json").read_text(encoding="utf-8"))

def ses_roles():
    plan=ses_plan()
    return [{"id":int(code),"name":role[0],"steps":len(ses_stages(int(code)))}
            for code,role in plan.items() if code!="0"]

@lru_cache(maxsize=30)
def ses_stages(cargo):
    if type(cargo) is not int or cargo <= 0 or str(cargo) not in ses_plan():
        raise KeyError(cargo)
    rows={}
    for code,section in (("0","Conhecimentos gerais"),(str(cargo),"Conhecimentos específicos")):
        for subject,titles in ses_plan()[code][1]:
            for title in titles:
                n=len(rows)+1
                rows[n]={"stage":n,"subject":subject,"title":title,"section":section}
    return rows

def validate_pdf(raw):
    if len(raw)>9*1024*1024 or not raw.startswith(b"%PDF"):
        raise ValueError("PDF inválido ou maior que 9 MB.")
    reader=PdfReader(BytesIO(raw))
    if reader.is_encrypted or not 1<=len(reader.pages)<=250:
        raise ValueError("PDF protegido ou com número de páginas inválido.")
    return reader

def clean_pdf(raw):
    """Copy page contents, never the user's app markup, annotation objects, or document metadata.

    Existing ink baked into the actual page content cannot be distinguished from artwork.
    Only publish a reviewed original for which distribution is authorized.
    """
    reader=validate_pdf(raw)
    writer=PdfWriter()
    for page in reader.pages:
        writer.add_page(page,excluded_keys=("/Annots","/AA","/B","/Metadata","/PieceInfo"))
    writer.add_metadata({"/Title":"Apostila de estudo","/Producer":"EstudoConcurso"})
    result=BytesIO()
    writer.write(result)
    clean=result.getvalue()
    validate_pdf(clean)
    return clean,len(reader.pages)

def shared_copy_location(contest,cargo,stage,subject):
    """Explicit disjoint key space; validates shape before storing a published copy."""
    if contest=="seedf" and cargo==0 and type(stage) is int and stage>0 and subject:
        return {"contest":contest,"cargo":0,"stage":stage,"subject":subject}
    if contest=="ses":
        row=ses_stages(cargo).get(stage)
        if row and row["subject"]==subject:
            return {"contest":contest,"cargo":cargo,"stage":stage,"subject":subject}
    raise ValueError("Vínculo de apostila inválido.")
