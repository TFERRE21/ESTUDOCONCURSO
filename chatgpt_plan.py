"""ChatGPT plan usage in a personal, loopback-only EstudoConcurso runtime.

Official OAuth dynamic registration and streaming Responses API. No API key,
browser session cookie, public proxy endpoint, or paid API fallback.
"""
import base64
import hashlib
import json
import os
import secrets
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlencode, urlsplit, parse_qs
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from contextlib import contextmanager

ISSUER="https://auth.openai.com"
RESOURCE="https://api.openai.com/v1"
SCOPE="openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
ROOT=Path.home()/".estudoconcurso-personal"
SERVICE="EstudoConcurso-personal"
VAULT=ROOT/"chatgpt-plan.enc"

def local_mode():
    return os.getenv("AI_PROVIDER")=="chatgpt_plan" and os.getenv("ESTUDOCONCURSO_PERSONAL_LOCAL")=="1"

def _guard():
    if not local_mode():raise ValueError("ChatGPT do plano está disponível apenas no modo pessoal local.")

def _key():
    import keyring
    from cryptography.fernet import Fernet
    backend=keyring.get_keyring()
    # Fail closed instead of accepting plaintext/keyrings.alt or a null backend.
    if not type(backend).__module__.startswith(("keyring.backends.Windows","keyring.backends.macOS","keyring.backends.SecretService","keyring.backends.kwallet")):
        raise ValueError("Configure um cofre de credenciais seguro do sistema operacional.")
    value=keyring.get_password(SERVICE,"vault-key")
    if not value:
        if VAULT.exists():raise ValueError("Cofre existente sem chave. Não será sobrescrito.")
        value=Fernet.generate_key().decode()
        keyring.set_password(SERVICE,"vault-key",value)
    return Fernet(value.encode())

def _load():
    if not VAULT.exists():return {"host_id":"urn:uuid:"+str(uuid.uuid4()),"active":None,"accounts":{}}
    return json.loads(_key().decrypt(VAULT.read_bytes()))

def _save(data):
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    tmp=ROOT/("vault-"+secrets.token_hex(10)+".tmp")
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(_key().encrypt(json.dumps(data).encode()))
            f.flush();os.fsync(f.fileno())
        os.replace(tmp,VAULT)
    finally:tmp.unlink(missing_ok=True)

@contextmanager
def lock():
    from filelock import FileLock
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    with FileLock(str(ROOT/"runtime.lock"),timeout=2):yield

def _json_request(url,fields=None,token=None):
    headers={"Accept":"application/json"}
    if token:headers["Authorization"]="Bearer "+token
    data=None
    if fields is not None:
        headers["Content-Type"]="application/x-www-form-urlencoded"
        data=urlencode(fields).encode()
    try:
        with urlopen(Request(url,data=data,headers=headers),timeout=25) as response:
            raw=response.read(2_000_000)
            return json.loads(raw) if raw else {}
    except HTTPError as e:
        raise ValueError("OpenAI recusou a solicitação (HTTP "+str(e.code)+"). Verifique a autorização e os limites do plano.") from None
    except (OSError,ValueError):
        raise ValueError("Não foi possível consultar o serviço oficial de autorização.") from None

def _metadata():
    data=_json_request(ISSUER+"/.well-known/openid-configuration")
    if data.get("issuer")!=ISSUER:raise ValueError("Emissor OAuth inválido.")
    return data

def _identity(token,client_id,nonce):
    import jwt
    meta=_metadata()
    jwks=meta.get("jwks_uri","")
    if urlsplit(jwks).scheme!="https" or urlsplit(jwks).hostname!="auth.openai.com":raise ValueError("JWKS inválido.")
    key=jwt.PyJWKClient(jwks,timeout=15).get_signing_key_from_jwt(token).key
    claims=jwt.decode(token,key,algorithms=["RS256","ES256"],audience=client_id,issuer=ISSUER,options={"require":["exp","sub","iss","aud","nonce"]})
    if not secrets.compare_digest(str(claims["nonce"]),nonce):raise ValueError("Nonce inválido.")
    if not isinstance(claims.get("sub"),str) or not claims["sub"]:raise ValueError("Identidade inválida.")
    return claims

def _tokens(response,prior=None):
    scopes=response.get("scope"," ".join(prior.get("scopes",[])) if prior else "").split()
    if not {"resource.invoke","chatgpt.tokens.use.direct"}.issubset(scopes):raise ValueError("A conta não concedeu permissão para usar o plano ChatGPT.")
    if str(response.get("token_type","")).lower()!="bearer":raise ValueError("Tipo de token inválido.")
    for k in ("access_token","refresh_token"):
        if not isinstance(response.get(k),str) or not response[k]:raise ValueError("Sessão OAuth incompleta.")
    seconds=response.get("expires_in")
    if not isinstance(seconds,(int,float)) or not 0<seconds<=86400:raise ValueError("Expiração inválida.")
    return dict(access_token=response["access_token"],refresh_token=response["refresh_token"],scopes=scopes,expires_at=time.time()+seconds)

def sign_in(account=None):
    _guard()
    vault=_load()
    if not VAULT.exists():_save(vault)
    previous=vault["accounts"].get(account) if account else None
    if account and not previous:raise ValueError("Conta registrada não encontrada.")
    verifier=secrets.token_urlsafe(64);state=secrets.token_urlsafe(32);nonce=secrets.token_urlsafe(32)
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    callback={}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            parsed=urlsplit(self.path)
            q=parse_qs(parsed.query)
            if parsed.path!="/auth/callback" or self.headers.get("Host")!="127.0.0.1:"+str(self.server.server_port) or not secrets.compare_digest(q.get("state",[""])[0],state):
                self.send_error(400);return
            callback.update({k:v[0] for k,v in q.items()})
            self.send_response(200);self.send_header("Content-Type","text/plain; charset=utf-8");self.send_header("Cache-Control","no-store");self.send_header("Referrer-Policy","no-referrer");self.end_headers()
            self.wfile.write("Retorne ao EstudoConcurso para concluir a conexão.".encode())
    with HTTPServer(("127.0.0.1",0),Handler) as server:
        server.timeout=1
        uri="http://127.0.0.1:"+str(server.server_port)+"/auth/callback"
        params=dict(client_id=previous["client_id"] if previous else "dynamic_agent_client",ext_agent_host_id=vault["host_id"],
            response_type="code",redirect_uri=uri,scope=SCOPE,resource=RESOURCE,state=state,nonce=nonce,code_challenge_method="S256",code_challenge=challenge)
        if previous:
            if previous.get("id_token"):params["id_token_hint"]=previous["id_token"]
        else:params["agent_name_hint"]="EstudoConcurso"
        if not webbrowser.open(ISSUER+"/api/accounts/authorize?"+urlencode(params)):raise ValueError("Não foi possível abrir o navegador local.")
        deadline=time.monotonic()+180
        while not callback and time.monotonic()<deadline:server.handle_request()
    if callback.get("error") or not callback.get("code"):raise ValueError("Autorização não concluída ou cancelada.")
    cid=callback.get("client_id",previous["client_id"] if previous else "")
    if not cid.startswith("oaiapp_") or (previous and cid!=previous["client_id"]):raise ValueError("Registro OAuth inválido.")
    response=_json_request(ISSUER+"/api/accounts/oauth/token",dict(grant_type="authorization_code",client_id=cid,code=callback["code"],code_verifier=verifier,redirect_uri=uri,resource=RESOURCE))
    claims=_identity(response.get("id_token",""),cid,nonce)
    if previous and previous["subject"]!=claims["sub"]:raise ValueError("A identidade não corresponde à conta selecionada.")
    record=dict(client_id=cid,subject=claims["sub"],email=claims.get("email",""),id_token=response["id_token"],**_tokens(response))
    vault["accounts"][cid]=record;vault["active"]=cid;_save(vault)
    return record["email"] or "Conta autorizada"

def profile():
    _guard()
    vault=_load();r=vault["accounts"].get(vault["active"])
    return {"email":r.get("email",""),"client_id":r["client_id"],"connected":bool(r.get("access_token")),"model":r.get("model")} if r else None

def _active():
    vault=_load();r=vault["accounts"].get(vault["active"])
    if not r or not r.get("access_token") or "chatgpt.tokens.use.direct" not in r.get("scopes",[]):raise ValueError("Conecte seu plano ChatGPT no modo pessoal.")
    if time.time()>r["expires_at"]-90:
        response=_json_request(ISSUER+"/api/accounts/oauth/token",dict(grant_type="refresh_token",client_id=r["client_id"],refresh_token=r["refresh_token"],resource=RESOURCE))
        r.update(_tokens(response,r));_save(vault)
    return vault,r

def models():
    _guard();_,r=_active()
    data=_json_request(RESOURCE+"/models",token=r["access_token"])
    return [(m["slug"],m.get("display_name",m["slug"])) for m in data.get("models",[]) if m.get("visibility")=="list" and isinstance(m.get("slug"),str)]

def select_model(slug):
    if slug not in {s for s,_ in models()}:raise ValueError("Modelo não disponível para esta conta.")
    vault,r=_active();r["model"]=slug;_save(vault)

def accounts():
    _guard();vault=_load()
    return [(cid,r.get("email",""),cid==vault["active"]) for cid,r in vault["accounts"].items()]

def sign_out():
    _guard();vault=_load();r=vault["accounts"].get(vault["active"])
    if not r:return True
    revoked=False
    if r.get("refresh_token"):
        try:
            endpoint=_metadata().get("revocation_endpoint","")
            if urlsplit(endpoint).scheme!="https" or urlsplit(endpoint).hostname!="auth.openai.com":raise ValueError("Endpoint inválido")
            _json_request(endpoint,dict(token=r["refresh_token"],token_type_hint="refresh_token",client_id=r["client_id"]))
            revoked=True
        except ValueError:pass
    for k in ("access_token","refresh_token","id_token","expires_at","scopes"):r.pop(k,None)
    vault["active"]=None;_save(vault)
    return revoked

def ready():
    try:
        if not local_mode():return False
        p=profile()
        return bool(p and p["connected"] and p["model"])
    except Exception:return False

def generate(instructions,context):
    _guard()
    # Every generation must originate from the authenticated local owner.
    from flask import has_request_context,g,request
    if not has_request_context() or request.method!="POST" or not getattr(g,"siwc_owner",False):
        raise ValueError("Solicitação não autorizada no modo pessoal.")
    _,r=_active()
    model=r.get("model")
    if not model:raise ValueError("Selecione um modelo autorizado.")
    payload=dict(model=model,instructions=instructions,input=[dict(role="user",content=context)],store=False,stream=True)
    req=Request(RESOURCE+"/responses",data=json.dumps(payload).encode(),headers={"Authorization":"Bearer "+r["access_token"],"Content-Type":"application/json","Accept":"text/event-stream"})
    chunks=[];size=0;complete=False
    try:
        with urlopen(req,timeout=120) as response:
            event=[]
            for line in response:
                line=line.decode("utf-8").rstrip("\r\n")
                if line.startswith("data:"):event.append(line[5:].lstrip())
                elif not line and event:
                    raw="\n".join(event);event=[]
                    if raw=="[DONE]":break
                    item=json.loads(raw);kind=item.get("type")
                    if kind=="response.output_text.delta":
                        delta=item.get("delta","");size+=len(delta)
                        if size>2_000_000:raise ValueError("Resposta excede o limite local.")
                        chunks.append(delta)
                    elif kind=="response.completed":complete=True;break
                    elif kind in ("response.failed","response.incomplete","error"):raise ValueError("Geração interrompida. Confira os limites do plano no ChatGPT.")
    except HTTPError as e:
        raise ValueError("ChatGPT recusou a geração (HTTP "+str(e.code)+"). Confira https://chatgpt.com/settings/usage. Não há fallback para API paga.") from None
    except OSError:raise ValueError("Conexão com ChatGPT indisponível.") from None
    if not complete:raise ValueError("Resposta incompleta; nada foi gerado ou salvo.")
    return "".join(chunks)
