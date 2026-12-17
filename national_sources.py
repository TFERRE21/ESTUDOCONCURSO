"""Bounded public notice discovery. Official sites only for syllabus evidence."""
import hashlib
import ipaddress
import re
import socket
import time
import urllib.request
import urllib.error
import urllib.robotparser
from urllib.parse import urljoin, urlsplit, urlunsplit
from html.parser import HTMLParser
from io import BytesIO
from datetime import date, datetime
from pypdf import PdfReader

UA="EstudoConcurso/1.0 (public edital index)"
SOURCES=(
    ("Quadrix","https://quadrix.org.br/?situacao=abertas",r"/concurso/\d+"),
    ("Cebraspe","https://www.cebraspe.org.br/concursos/inscricoes-abertas/",r"/concursos/[\w-]+/?$"),
    ("FGV","https://conhecimento.fgv.br/concursos",r"/concursos/[\w-]+/?$"),
    ("Instituto AOCP","https://www.institutoaocp.org.br/concursos/status/inscricoes-abertas",r"/concursos/\d+/?$"),
    ("IBFC","https://concursos.ibfc.org.br/index/abertos/",r"/informacoes/|/concurso/|/concurso\b"),
    ("Vunesp","https://www.vunesp.com.br/?b=CONCURSOS+ABERTOS",r"/[A-Z]{2,8}\d{4,8}/?$"),
    ("Instituto ACCESS","https://access.selecao.net.br/index/abertos/",r"/informacoes/\d+/?$"),
    ("FAPETEC","https://fapetec.selecao.net.br/",r"/informacoes/\d+/?$"),
    ("Selecon","https://concursos.selecon.org.br/",r"/informacoes/\d+/?$"),
    ("FCC","https://www.concursosfcc.com.br/concursoInscricaoAberta.html",r"/concursos/[\w-]+/(?:index\.html)?$"),
    ("IDECAN","https://portal.concursos.idecan.org.br/edital",r"/edital/ver/\d+/?$"),
    ("PCI (pistas)","https://www.pciconcursos.com.br/concursos/",r"/noticias/[^/]+"),
)
BOARD_HOSTS=("access.selecao.net.br","fapetec.selecao.net.br","fapetec.org","access.org.br","avalia.org.br","concursosfcc.com.br","idecan.org.br","quadrix.org.br","cebraspe.org.br","fgv.br","institutoaocp.org.br","ibfc.org.br","vunesp.com.br","institutoavalia.org.br","institutoconsulplan.org.br","consulplan.net","cesgranrio.org.br","selecon.org.br","objetivas.com.br","fundatec.org.br","institutoaccess.org.br","idib.org.br","igeduc.org.br","ibgpconcursos.com.br","anexos-r2.selecao.net.br")
PUBLIC_SUFFIX=("gov.br","leg.br","jus.br","mp.br","edu.br")
# Official direct links located during rollout on 17/12/2026, not permanent
# assertions of opening status. The worker rechecks every source before import.
INITIAL_LEADS=(
    ("https://access.selecao.net.br/informacoes/172/","Defensoria Pública do Distrito Federal — Edital 1/2026","Instituto ACCESS"),
    ("https://access.selecao.net.br/informacoes/194/","Prefeitura de Santa Teresa (ES) — Edital 1/2026","Instituto ACCESS"),
    ("https://access.selecao.net.br/informacoes/191/","Prefeitura de Birigui (SP) — Edital 220/2026","Instituto ACCESS"),
    ("https://concursos.selecon.org.br/informacoes/109/","Prefeitura de Lucas do Rio Verde (MT) — Edital 001/2026","Selecon"),
    ("https://concursos.selecon.org.br/informacoes/107/","Prefeitura de Guiratinga (MT) — Educação — Edital 001/2026","Selecon"),
    ("https://concursos.selecon.org.br/informacoes/108/","Prefeitura de Guiratinga (MT) — Demais secretarias — Edital 002/2026","Selecon"),
    ("https://www.concursosfcc.com.br/concursos/cetes126/index.html","CETESB — São Paulo","FCC"),
    ("https://www.concursosfcc.com.br/concursos/dpepb126/index.html","Defensoria Pública da Paraíba","FCC"),
    ("https://www.concursosfcc.com.br/concursos/dpesp126/index.html","Defensoria Pública de São Paulo","FCC"),
    ("https://www.concursosfcc.com.br/concursos/dpeam124/index.html","Defensoria Pública do Amazonas","FCC"),
)
def norm(s):
    import unicodedata
    return " ".join(unicodedata.normalize("NFKC",s).split()).casefold()
def ascii_norm(s):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD",norm(s)) if not unicodedata.combining(c))
def host_match(h,roots):
    return any(h==x or h.endswith("."+x) for x in roots)
def official(url):
    try:
        u=urlsplit(url);h=(u.hostname or "").lower()
        return bool(u.scheme=="https" and not u.username and not u.password and u.port in (None,443) and (host_match(h,BOARD_HOSTS) or host_match(h,PUBLIC_SUFFIX)))
    except ValueError:return False
def safe_url(url):
    try:
        u=urlsplit(url);h=(u.hostname or "").lower()
        if not (official(url) or (u.scheme=="https" and not u.username and not u.password and u.port in (None,443) and host_match(h,("pciconcursos.com.br",)))):raise ValueError()
        ips=socket.getaddrinfo(h,443,type=socket.SOCK_STREAM)
        if not ips or any(not ipaddress.ip_address(x[4][0]).is_global for x in ips):raise ValueError()
        return urlunsplit(("https",u.netloc,u.path or "/",u.query,""))
    except (ValueError,OSError) as exc:raise ValueError("Origem HTTPS não autorizada ou indisponível.") from exc
class RedirectGuard(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        target=safe_url(urljoin(req.full_url,newurl))
        if official(req.full_url) and not official(target):raise ValueError("Redirecionamento fora da fonte oficial.")
        # Check every new target's robots rules, also for redirects to document hosts.
        if not urlsplit(req.full_url).path.endswith("/robots.txt"):
            check_robots(target)
        return super().redirect_request(req,fp,code,msg,headers,target)
OPENER=urllib.request.build_opener(RedirectGuard())
ROBOTS={}
def _fetch(url,limit):
    url=safe_url(url)
    req=urllib.request.Request(url,headers={"User-Agent":UA,"Accept":"text/html,application/pdf,text/plain;q=0.8,*/*;q=0.1"})
    with OPENER.open(req,timeout=18) as res:
        final=safe_url(res.geturl());raw=res.read(limit+1)
        if len(raw)>limit:raise ValueError("Documento acima do limite de leitura.")
        return raw,final,res.headers.get("Content-Type","")
def check_robots(url):
    u=urlsplit(url);base="https://"+u.netloc
    entry=ROBOTS.get(base)
    if not entry or time.monotonic()-entry[0]>3600:
        rp=urllib.robotparser.RobotFileParser()
        try:
            raw,_,_=_fetch(base+"/robots.txt",300_000);rp.parse(raw.decode("utf-8",errors="replace").splitlines())
        except urllib.error.HTTPError as e:
            if e.code in (404,410):rp.parse([])
            else:raise ValueError("Acesso à fonte não autorizado ou temporariamente indisponível.") from e
        ROBOTS[base]=(time.monotonic(),rp);entry=ROBOTS[base]
    if not entry[1].can_fetch(UA,url):raise ValueError("Fonte não permite coleta automatizada neste caminho.")
def fetch(url,limit=2_000_000):
    check_robots(safe_url(url));return _fetch(url,limit)
class Page(HTMLParser):
    def __init__(self,raw,base):
        super().__init__(convert_charrefs=True);self.base=base;self.links=[];self.text=[];self.headings=[];self._heading=None;self._anchor=None;self._skip=0
        self.feed(raw.decode("utf-8",errors="replace"))
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ("script","style","noscript"):self._skip+=1
        if self._skip:return
        if tag in ("h1","h2","h3"):self._heading=[tag,[]]
        if tag=="a" and a.get("href"):self._anchor=[urljoin(self.base,a["href"]),[]]
    def handle_endtag(self,tag):
        if tag in ("script","style","noscript") and self._skip:self._skip-=1;return
        if self._skip:return
        if self._heading and tag==self._heading[0]:
            self.headings.append((tag," ".join(self._heading[1])));self._heading=None
        if tag=="a" and self._anchor:
            href,parts=self._anchor;self.links.append((href," ".join(" ".join(parts).split())));self._anchor=None
    def handle_data(self,data):
        if self._skip:return
        if data.strip():
            self.text.append(data.strip())
            if self._heading:self._heading[1].append(data.strip())
            if self._anchor:self._anchor[1].append(data)
    @property
    def body(self):return " ".join(self.text)
    @property
    def title(self):
        # Prefer named notices, not generic headings like "Concurso Público".
        for _,label in self.headings:
            if re.search(r"concurso|edital|processo seletivo",label,re.I) and len(label)>35:return label[:260]
        return next((label[:260] for tag,label in self.headings if tag=="h1" and len(label)>35),"")
def page(url):
    raw,final,_=fetch(url)
    if raw.startswith(b"%PDF"):raise ValueError("Esperava uma página de índice.")
    return Page(raw,final)
def listing_links(raw,base,pattern,board):
    p=Page(raw,base);out={};h=urlsplit(base).hostname
    for link,label in p.links:
        u=urlsplit(link);path=u.path
        if not label or len(link)>900 or u.scheme!="https" or u.username or u.password or not re.search(pattern,path,re.I):continue
        if u.hostname!=h and not (official(link) and board!="PCI (pistas)"):continue
        if ascii_norm(label) in ("inscricoes abertas","inscricoes abertas!","em andamento","encerrados","novos","todos","voltar","iniciar inscricao"):continue
        if re.search(r"^\d[\d.,]*\s+quantidade de vagas",ascii_norm(label)):continue
        if re.search(r"/(?:novos|inscricoes-abertas|em-andamento|encerrados|status|finalizados)/?$",path,re.I):continue
        k=urlunsplit((u.scheme,u.netloc,u.path,u.query,""))
        if k!=base and (k not in out or len(label)>len(out[k])):out[k]=label[:260]
    return sorted(out.items(),key=lambda item:not bool(open_evidence(item[1])))
def discover(source):
    board,url,pattern=source
    raw,base,_=fetch(url,4_000_000)
    return listing_links(raw,base,pattern,board)
def official_links(p):
    # PCI is only a lead; never extract curriculum or buy/download commercial apostilas.
    out={}
    for link,label in p.links:
        if not official(link) or len(link)>900:continue
        h=ascii_norm(label);path=ascii_norm(urlsplit(link).path)
        if ("edital" in h or "inscri" in h or "concurso" in h or "site oficial" in h or re.search(r"/concurs",path)) and not any(x in h for x in ("apostila","gabarito","resultado","recurso","prova anterior")):
            out[link]=label[:260]
    return list(out.items())[:5]
def closed_evidence(text):
    s=ascii_norm(text)
    return bool(re.search(r"situacao\s*[:–-]?\s*(?:suspens[oa]|cancelad[oa]|encerrad[oa]|homologad[oa]|finalizad[oa])|concurso (?:suspenso|cancelado)|inscricoes (?:encerradas|suspensas|canceladas)",s))

def open_evidence(text,today=None):
    """Explicit registration-specific dates, including an announced extension.
    Never infer openings from a news headline, exemption or payment window."""
    today=today or date.today()
    s=ascii_norm(text)
    if closed_evidence(s):return None
    d=r"(\d{1,2}/\d{1,2}/\d{4})"
    sep=r"\s*(?:\d{1,2}:\d{2}\s*)?(?:a|ate|as|[-–])\s*(?:(?:as\s+)?\d{1,2}(?:h\d{0,2}(?:min)?|:\d{2})\s*(?:do dia\s+)?)?"
    pattern=r"inscri(?:cao|coes)\b[^.;]{0,130}?"+d+sep+d
    windows=[]
    for match in re.finditer(pattern,s):
        if re.search(r"isencao|pagamento|recurso",match.group(0)):continue
        before=s[max(0,match.start()-55):match.start()]
        if re.search(r"(?:isencao|pagamento|recurso)[^.;:]{0,40}(?:taxa|valor)\s+(?:de|da)\s*$",before):continue
        a,b=match.groups()
        try:
            start=datetime.strptime(a,"%d/%m/%Y").date();end=datetime.strptime(b,"%d/%m/%Y").date()
        except ValueError:continue
        if start<=end:windows.append((start,end,a,b))
    # Permit an explicit extension only with an original registration interval
    # and an unambiguous current status on the official page.
    if "inscricoes abertas" in s and windows:
        ext=re.search(r"inscricoes\s+prorrogadas\s+(?:ate|para)\b[^.;]{0,90}?"+d,s)
        if ext:
            try:
                end=datetime.strptime(ext.group(1),"%d/%m/%Y").date()
                prior=max(windows,key=lambda row:row[1])
                if prior[0]<=today<=end and end>=prior[1]:return prior[2],ext.group(1)
            except ValueError:pass
    for start,end,a,b in windows:
        if start<=today<=end:return a,b
    return None

def notice_number(label):
    m=re.search(r"edital\s*(?:n[ºªo°.]?\s*)?(\d+)(?:\s*/\s*\d{4})?",ascii_norm(label))
    return str(int(m.group(1))) if m else None

def pdf_links(p):
    found=[]
    for href,label in p.links:
        if not official(href) or len(href)>900:continue
        s=ascii_norm(label);path=ascii_norm(urlsplit(href).path)
        if "edital" not in s and "edital" not in path:continue
        if not (path.endswith(".pdf") or "anexos-r2.selecao.net.br" in href or "download" in path):continue
        if re.search(r"resultado|gabarito|convocacao|homologacao|isen[cç]|deferimento|recurso|locais de prova|cronograma|resposta|classificac",s):continue
        if "retifica" in s and "edital" not in s:continue
        score=3 if "abertura" in s or "edital de concurso" in s else 2 if re.search(r"edital\s*(?:n[ºo°.]|\()",s) else 1
        consolidated="retificado" in s or "consolidado" in s
        if consolidated:score+=5
        if "retificacao" in s and not consolidated:continue
        if re.search(r"publicado (?:em d\.o\.|no amm|no diario oficial)|\b(?:d odf|dodf|diario oficial)\b",s):score-=1
        found.append((href,label,score))
    # Avoid generating a second collection from the pre-retification version
    # if the same numbered notice has an explicitly consolidated document.
    ranked=sorted(found,key=lambda x:-x[2])
    consolidated={notice_number(label) for _,label,score in ranked if score>=6 and notice_number(label)}
    ordinary={notice_number(label) for _,label,score in ranked if score>=2 and not re.search(r"publicado (?:em d\.o\.|no amm|no diario oficial)|\bdodf\b",ascii_norm(label)) and notice_number(label)}
    seen=set();out=[]
    for href,label,score in ranked:
        number=notice_number(label)
        if number in consolidated and score<6:continue
        if number in ordinary and re.search(r"publicado (?:em d\.o\.|no amm|no diario oficial)|\bdodf\b",ascii_norm(label)) and score<6:continue
        if href in seen:continue
        seen.add(href);out.append((href,label,score))
    return out[:6]
def read_notice(url):
    raw,final,_=fetch(url,18_000_000)
    if not official(final) or not raw.startswith(b"%PDF"):raise ValueError("Edital PDF oficial indisponível.")
    reader=PdfReader(BytesIO(raw))
    if reader.is_encrypted or not 1<=len(reader.pages)<=260:raise ValueError("PDF protegido ou extenso demais; requer importação revisada.")
    pages=[];size=0
    for i,p in enumerate(reader.pages,1):
        t=p.extract_text() or "";size+=len(t)
        if size>900_000:raise ValueError("Edital muito extenso; requer importação revisada.")
        pages.append((i,t))
    if len("".join(t for _,t in pages).strip())<700:raise ValueError("Edital digitalizado sem texto suficiente; requer OCR/revisão.")
    return final,hashlib.sha256(raw).hexdigest(),pages
def chunks(pages,max_chars=9000):
    """Do not truncate pages; split long pages, keep page locators and overlap."""
    out=[];cur=""
    for n,t in pages:
        if not t.strip():continue
        parts=[t[i:i+max_chars-80] for i in range(0,len(t),max_chars-80)]
        for part in parts:
            block=f"\n[PÁGINA {n}]\n"+part
            if cur and len(cur)+len(block)>max_chars:
                out.append(cur);cur=cur[-350:]+"\n[continuação]" if len(cur[-350:])+len(block)+16<=max_chars else ""
            cur+=block
    if cur.strip():out.append(cur)
    return out
