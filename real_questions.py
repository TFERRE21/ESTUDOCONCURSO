"""Licensed QAPI retrieval. Only user-requested pages, no Groq or bulk scraping."""
import os
import json
import re
import unicodedata
from urllib.parse import urlencode,quote
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError,URLError

BASE="https://qapi.otunac.com/api"
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def configured():
    return bool(os.getenv("QAPI_KEY","").strip())

def get(path,params=None):
    key=os.getenv("QAPI_KEY","").strip()
    if not key:raise ValueError("Configure QAPI_KEY na VPS para consultar questões reais.")
    req=Request(BASE+path+("?" + urlencode(params) if params else ""),headers={"Q-Api-Key":key,"Accept":"application/json"})
    try:
        with build_opener(NoRedirect()).open(req,timeout=12) as response:
            data=json.loads(response.read(2_000_001))
    except HTTPError as e:
        raise ValueError({401:"Chave QAPI inválida (401).",402:"Saldo QAPI insuficiente (402).",403:"Chave QAPI sem permissão (403).",429:"Limite de consultas QAPI atingido (429)."}.get(e.code,"QAPI retornou HTTP "+str(e.code))) from e
    except (OSError,ValueError) as e:
        raise ValueError("Não foi possível consultar a QAPI. Tente novamente.") from e
    if not isinstance(data,dict):raise ValueError("Resposta inválida da QAPI.")
    return data

def norm(value):
    return " ".join(unicodedata.normalize("NFKD",str(value or "").casefold()).encode("ascii","ignore").decode().split())

def text(value,limit):
    if not isinstance(value,str) or not value.strip() or len(value)>limit:return None
    return value.strip()

def normalize_question(q,fmt):
    if not isinstance(q,dict):return None
    code=q.get("qCode","")
    if not isinstance(code,str) or not re.fullmatch(r"Q-[A-Z0-9]{7}",code):return None
    if q.get("anulada") or q.get("anulado"):return None
    statement=text(q.get("enunciado"),16000)
    answer=str(q.get("gabarito") or "").strip().upper()
    if not statement:return None
    opts=[text(q.get("opcao"+k),6000) for k in "ABCDE"]
    if fmt=="CE":
        # Require explicit labels so a multiple-choice answer C is never misread as Certo.
        if not opts[0] or not opts[1] or any(opts[2:]):return None
        labels=[norm(re.sub(r"[*_]", "",s)).strip(" .)") for s in opts[:2]]
        mapping={"certo":"C","errado":"E","verdadeiro":"C","falso":"E"}
        if len(set(labels))!=2 or any(x not in mapping for x in labels):return None
        if mapping[labels[0]]==mapping[labels[1]]:return None
        if answer in ("A","B"):answer=mapping[labels["AB".index(answer)]]
        elif answer in ("CERTO","ERRADO","VERDADEIRO","FALSO"):answer=mapping[norm(answer)]
        if answer not in ("C","E"):return None
        opts=[]
    else:
        if not all(opts) or len(set(map(norm,opts)))!=5 or answer not in list("ABCDE"):return None
    # The current renderer is textual; omit image-dependent questions.
    if any(re.search(r"!\[|<img\b",s,re.I) for s in [statement]+opts):return None
    source=" · ".join(str(q.get(k) or "") for k in ("banca","orgao","ano","cargo") if q.get(k))
    if not q.get("banca") or not q.get("ano"):return None
    return dict(code=code,statement=statement,options=opts,answer=answer,source=source[:800],
                explanation=text(q.get("comentario"),16000) or "O acervo não forneceu justificativa para este item. Consulte a prova e a legislação vigente.",
                support=text(q.get("texto"),100) or "")

def page(board,materia,assunto,orgao,number,fmt):
    params=dict(banca=board,materia=materia,assunto=assunto,page=number,size=10)
    if orgao:params["orgao"]=orgao
    data=get("/questoes",params)
    rows=data.get("questoes")
    if not isinstance(rows,list):raise ValueError("A QAPI não devolveu uma lista válida.")
    out=[]
    for q in rows[:10]:
        item=normalize_question(q,fmt)
        if item:out.append(item)
    try:more=number<int(data["pages"])
    except (ValueError,TypeError,KeyError):more=len(rows)==10
    return out,more,len(rows)

def support_text(code):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}",code):return None
    data=get("/textos/"+quote(code,safe=""))
    return text(data.get("texto"),40000)
