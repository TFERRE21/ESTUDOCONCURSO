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
    ("PCI (pistas)","https://www.pciconcursos.com.br/concursos/",r"/noticias/[^/]+"),
)
BOARD_HOSTS=("quadrix.org.br","cebraspe.org.br","fgv.br","institutoaocp.org.br","ibfc.org.br","vunesp.com.br","institutoavalia.org.br","institutoconsulplan.org.br","consulplan.net","cesgranrio.org.br","selecon.org.br","objetivas.com.br","fundatec.org.br","institutoaccess.org.br","idib.org.br","igeduc.org.br","ibgpconcursos.com.br","anexos-r2.selecao.net.br")
PUBLIC_SUFFIX=("gov.br","leg.br","jus.br","mp.br","edu.br")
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
        super().__init__(convert_charrefs=True);self.base=base;self.links=[];self.text=[];self.h1=[];self._anchor=None;self._h1=False;self._skip=0
        self.feed(raw.decode("utf-8",errors="replace"))
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ("script","style","noscript"):self._skip+=1
        if self._skip:return
        if tag=="h1":self._h1=True
        if tag=="a" and a.get("href"):self._anchor=[urljoin(self.base,a["href"]),[]]
    def handle_endtag(self,tag):
        if tag in ("script","style","noscript") and self._skip:self._skip-=1;return
        if self._skip:return
        if tag=="h1":self._h1=False
        if tag=="a" and self._anchor:
            href,parts=self._anchor;self.links.append((href," ".join(" ".join(parts).split())));self._anchor=None
    def handle_data(self,data):
        if self._skip:return
        if data.strip():
            self.text.append(data.strip())
            if self._h1:self.h1.append(data.strip())
            if self._anchor:self._anchor[1].append(data)
    @property
    def body(self):return " ".join(self.text)
    @property
    def title(self):return " ".join(self.h1)[:260]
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
        if ascii_norm(label) in ("inscricoes abertas","em andamento","encerrados","novos","todos","voltar","iniciar inscricao"):continue
        if re.search(r"/(?:novos|inscricoes-abertas|em-andamento|encerrados|status|finalizados)/?$",path,re.I):continue
        k=urlunsplit((u.scheme,u.netloc,u.path,u.query,""))
        if k!=base and (k not in out or len(label)>len(out[k])):out[k]=label[:260]
    return list(out.items())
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
def open_evidence(text,today=None):
    """Explicit status plus an observed date interval. Never trust a news headline."""
    today=today or date.today()
    s=ascii_norm(text)
    # Use registration-specific windows, not exemption or payment dates.
    pattern=r"inscri(?:cao|coes)(?:\s+abertas)?[^.;]{0,90}?(\d{1,2}/\d{1,2}/\d{4})\s*(?:a|ate|[-–]|as\s+\d{1,2}h\d{0,2}\s+(?:do dia\s+)?(?:a|ate))\s*(?:as\s+\d{1,2}h\d{0,2}\s+(?:do dia\s+)?)?(\d{1,2}/\d{1,2}/\d{4})"
    if not re.search(r"inscricoes abertas|inscricoes (?:vao |estao )?de|periodo de inscricoes",s):return None
    if re.search(r"situacao\s*[:–-]?\s*(?:suspenso|cancelado|encerrado)|concurso (?:suspenso|cancelado)",s):return None
    for match in re.finditer(pattern,s):
        if re.search(r"isencao|pagamento|recurso",match.group(0)):continue
        a,b=match.groups()
        try:
            start=datetime.strptime(a,"%d/%m/%Y").date();end=datetime.strptime(b,"%d/%m/%Y").date()
        except ValueError:continue
        if start<=today<=end:return a,b
    return None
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
        if "retificado" in s or "consolidado" in s:score+=4
        if "retificacao" in s and "retificado" not in s:continue
        found.append((href,label,score))
    return sorted(found,key=lambda x:-x[2])[:6]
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
