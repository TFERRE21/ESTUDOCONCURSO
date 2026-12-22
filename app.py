import os
import hashlib
import hmac
from datetime import datetime, timezone, timedelta
from flask import Flask, request, session, redirect, url_for, render_template, abort, flash, g
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect, CSRFError
from werkzeug.middleware.proxy_fix import ProxyFix
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.engine import URL
from werkzeug.security import generate_password_hash, check_password_hash
from engine import level, advance
from storage import database_path
import learning

app=Flask(__name__)
PERSONAL_CHATGPT=learning.provider()=="chatgpt_plan"
if PERSONAL_CHATGPT and (os.getenv("ESTUDOCONCURSO_PERSONAL_LOCAL")!="1" or not os.getenv("ESTUDOCONCURSO_OWNER_EMAIL")):
    raise RuntimeError("Modo ChatGPT pessoal: execute somente pelo run_chatgpt_local.py serve.")
@app.before_request
def restrict_personal_runtime():
    if PERSONAL_CHATGPT and (request.remote_addr!="127.0.0.1" or request.host!="127.0.0.1:5000" or any(request.headers.get(h) for h in ("X-Forwarded-For","X-Forwarded-Host","X-Forwarded-Proto","Forwarded"))):abort(403)
# Deployment behind the VPS reverse proxy (one trusted hop).
app.wsgi_app=ProxyFix(app.wsgi_app,x_proto=1)
def configured_database():
    from sqlalchemy.engine import make_url
    value=os.getenv("DATABASE_URL","").strip()
    source=os.getenv("DB_CONNECTION_SOURCE","auto").strip().lower()
    if source not in ("auto","fields"):
        raise RuntimeError("DB_CONNECTION_SOURCE deve ser auto ou fields.")
    if source=="fields":
        # Explicit override only: never silently switch to another database.
        fields={k:os.getenv(k) for k in ("DB_HOST","DB_USER","DB_PASSWORD","DB_NAME")}
        missing=[k for k,v in fields.items() if not v]
        if missing:
            raise RuntimeError("Conexão por campos incompleta: "+", ".join(missing)+". Nenhum banco alternativo será utilizado.")
        return URL.create("postgresql+psycopg",username=fields["DB_USER"],password=fields["DB_PASSWORD"],host=fields["DB_HOST"],port=int(os.getenv("DB_PORT") or "5432"),database=fields["DB_NAME"])
    if value:
        if any(os.getenv(k) for k in ("DB_HOST","DB_USER","DB_NAME","PGHOST","PGUSER","PGDATABASE","POSTGRES_HOST","POSTGRES_USER","POSTGRES_DB")):
            app.logger.warning("DATABASE_URL tem prioridade sobre os campos separados. Para escolher campos explicitamente, configure DB_CONNECTION_SOURCE=fields.")
        url=make_url(value)
        if url.drivername in ("postgres","postgresql","postgresql+psycopg2"):
            url=url.set(drivername="postgresql+psycopg")
        return url
    host=os.getenv("DB_HOST") or os.getenv("PGHOST") or os.getenv("POSTGRES_HOST")
    if host:
        port=int(os.getenv("DB_PORT") or os.getenv("PGPORT") or os.getenv("POSTGRES_PORT") or "5432")
        return URL.create("postgresql+psycopg",username=os.getenv("DB_USER") or os.getenv("PGUSER") or os.getenv("POSTGRES_USER") or "estudo",password=os.getenv("DB_PASSWORD") or os.getenv("PGPASSWORD") or os.getenv("POSTGRES_PASSWORD"),host=host,port=port,database=os.getenv("DB_NAME") or os.getenv("PGDATABASE") or os.getenv("POSTGRES_DB") or "estudo")
    return URL.create("sqlite",database=str(database_path(app.instance_path)))

app.config.update(SECRET_KEY=os.environ["SECRET_KEY"],SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE="Lax",SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE")=="1",MAX_CONTENT_LENGTH=10*1024*1024,SQLALCHEMY_DATABASE_URI=configured_database(),SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping":True})
app.config.update(PERMANENT_SESSION_LIFETIME=timedelta(days=30),SESSION_REFRESH_EACH_REQUEST=True,SESSION_COOKIE_PATH="/")
if app.config["SQLALCHEMY_DATABASE_URI"].get_backend_name()=="sqlite":
    app.logger.warning("SQLite padrão: confirme volume persistente em %s antes do redeploy",app.instance_path)
db=SQLAlchemy(app)
CSRFProtect(app)
@app.errorhandler(CSRFError)
def csrf_failure(error):
    if request.path=="/auth":
        return render_template("page.html",page="auth",error="Sessão expirada ou cookies indisponíveis. Atualize a página e tente novamente."),400
    return "Sessão expirada. Atualize a página e tente novamente.",400

def now(): return datetime.now(timezone.utc).replace(tzinfo=None)
class User(db.Model):
    id=db.Column(db.Integer,primary_key=True)
    email=db.Column(db.String(254),unique=True,nullable=False)
    password=db.Column(db.String(255),nullable=False)
    exam=db.Column(db.String(150),default="SEEDF — preparação pré-edital")
class Topic(db.Model):
    id=db.Column(db.Integer,primary_key=True)
    subject=db.Column(db.String(100),nullable=False)
    name=db.Column(db.String(150),nullable=False)
    theory=db.Column(db.Text,nullable=False)
class Question(db.Model):
    id=db.Column(db.Integer,primary_key=True)
    topic_id=db.Column(db.Integer,db.ForeignKey("topic.id"),nullable=False)
    statement=db.Column(db.Text,nullable=False)
    answer=db.Column(db.String(1),nullable=False)
    explanation=db.Column(db.Text,nullable=False)
    difficulty=db.Column(db.Integer,default=1)
    source=db.Column(db.String(200),default="Questão autoral — não oficial")
class Progress(db.Model):
    user_id=db.Column(db.Integer,db.ForeignKey("user.id"),primary_key=True)
    topic_id=db.Column(db.Integer,db.ForeignKey("topic.id"),primary_key=True)
    studied=db.Column(db.Boolean,default=False)
    streak=db.Column(db.Integer,default=0)
    stage=db.Column(db.Integer,default=1)
    review=db.Column(db.DateTime)
class Attempt(db.Model):
    id=db.Column(db.Integer,primary_key=True)
    user_id=db.Column(db.Integer,db.ForeignKey("user.id"),nullable=False)
    question_id=db.Column(db.Integer,db.ForeignKey("question.id"),nullable=False)
    chosen=db.Column(db.String(1),nullable=False)
    correct=db.Column(db.Boolean,nullable=False)
    reasoning=db.Column(db.Text)
    created=db.Column(db.DateTime,default=now)
    token=db.Column(db.String(64),unique=True,nullable=False)

def account_stamp(u):
    # A signed session must refer to the same account, not just a reused
    # integer ID after a database replacement or a password change.
    key=app.config["SECRET_KEY"]
    if isinstance(key,str):key=key.encode("utf-8")
    identity=(str(u.id)+"\n"+u.email+"\n"+u.password).encode("utf-8")
    return hmac.new(key,identity,hashlib.sha256).hexdigest()

def user():
    uid=session.get("uid")
    if not uid:return None
    u=db.session.get(User,uid)
    stamp=session.get("account_stamp")
    if u is None or not isinstance(stamp,str) or not hmac.compare_digest(stamp,account_stamp(u)):
        session.clear()
        flash("Sua sessão anterior não é mais válida. Entre com a conta original. Se ela não existir, confira o banco de dados antes de criar outra.")
        return None
    if PERSONAL_CHATGPT and u.email.casefold()!=os.environ["ESTUDOCONCURSO_OWNER_EMAIL"].casefold():
        session.clear()
        return None
    return u
@app.errorhandler(401)
def login_required(error):
    if request.method=="GET" and request.path.startswith("/") and not request.path.startswith("//"):
        session["return_to"]=request.full_path.rstrip("?")
    return redirect(url_for("auth"))
def signed_in(u):
    target=session.get("return_to","/")
    if not isinstance(target,str) or not target.startswith("/") or target.startswith("//") or "\\" in target:target="/"
    session.clear()
    session["uid"]=u.id
    session["account_stamp"]=account_stamp(u)
    session.permanent=request.form.get("remember")=="1"
    return redirect(target)
def require():
    u=user()
    if not u: abort(401)
    if PERSONAL_CHATGPT:g.siwc_owner=True
    return u
def progress(u,t):
    p=db.session.get(Progress,(u.id,t.id))
    if not p:
        p=Progress(user_id=u.id,topic_id=t.id,streak=0,stage=1,studied=False)
        db.session.add(p)
    return p
def stats(u,t):
    rows=Attempt.query.join(Question).filter(Attempt.user_id==u.id,Question.topic_id==t.id).all()
    unique=len({a.question_id for a in rows})
    c=sum(a.correct for a in rows)
    return dict(total=len(rows),correct=c,percent=round(100*c/len(rows)) if rows else 0,level=level(len(rows),c,unique))
@app.get("/health")
def health():
    db.session.execute(db.text("SELECT 1"))
    mode="postgresql" if db.engine.dialect.name=="postgresql" else "sqlite_external_url" if os.getenv("DATABASE_URL") else "sqlite_release_directory"
    # Public deployment health: aggregate catalogue readiness only; no user data.
    import seedf_integrated
    t=db.metadata.tables
    exam,role,step=t["national_exam"],t["national_role"],t["national_step"]
    integrated_count=db.session.execute(db.select(db.func.count(step.c.id)).select_from(step.join(role,step.c.role_id==role.c.id).join(exam,role.c.exam_id==exam.c.id)).where(exam.c.key==seedf_integrated.KEY)).scalar_one()
    material,edition=t["national_material"],t["national_curated_edition"]
    df_ready,df_pages,df_questions=db.session.execute(db.select(db.func.count(step.c.id),
        db.func.coalesce(db.func.sum(material.c.pages),0),db.func.coalesce(db.func.sum(edition.c.questions),0))
        .select_from(step.join(role,step.c.role_id==role.c.id).join(exam,role.c.exam_id==exam.c.id)
        .join(material,step.c.material_id==material.c.id).join(edition,edition.c.material_id==material.c.id))
        .where(exam.c.key==seedf_integrated.KEY,role.c.name==seedf_integrated.ROLE,
            step.c.ordinal.between(36,45),material.c.state=="pronto",material.c.data.isnot(None))).one()
    return {"ok":True,"storage_configured":mode=="postgresql" or bool(os.getenv("DATABASE_URL")),"storage_mode":mode,"storage_warning":mode=="sqlite_release_directory","session_days":30,"ai_configured":learning.enabled(),"ai_provider":learning.provider(),"seedf_edital_50_integrado":{"etapas":integrated_count,"pronto":integrated_count==len(seedf_integrated.ROWS),"df_apostilas_prontas":df_ready,"df_paginas":df_pages,"df_questoes":df_questions}}
@app.errorhandler(404)
def not_found(error):
    return render_template("page.html",page="missing",u=user()),404
@app.route("/auth",methods=["GET","POST"])
def auth():
    error=None
    if request.method=="GET" and user():return redirect("/")
    if request.method=="POST":
        email=request.form.get("email","").strip().lower()
        if PERSONAL_CHATGPT and email!=os.environ["ESTUDOCONCURSO_OWNER_EMAIL"].casefold():abort(403)
        pw=request.form.get("password","")
        u=User.query.filter_by(email=email).first()
        if request.form.get("mode")=="register":
            if "@" not in email or len(email)>254: error="Informe um e-mail válido."
            elif len(pw)<10 or len(pw)>128: error="Escolha uma senha de 10 a 128 caracteres."
            elif u: error="Este e-mail já está cadastrado. Utilize Entrar."
            else:
                u=User(email=email,password=generate_password_hash(pw))
                db.session.add(u)
                try:
                    db.session.commit()
                except IntegrityError:
                    db.session.rollback()
                    return render_template("page.html",page="auth",error="Este e-mail já está cadastrado. Utilize Entrar."),409
                except SQLAlchemyError:
                    db.session.rollback()
                    app.logger.exception("Falha ao gravar cadastro")
                    return render_template("page.html",page="auth",error="Não foi possível salvar o cadastro. Verifique a conexão com o banco de dados."),503
                return signed_in(u)
        elif u and check_password_hash(u.password,pw):
            return signed_in(u)
        else: error="E-mail ou senha inválidos. Use a conta original. Se o problema começou após um redeploy, verifique se o banco persistente anterior está conectado."
    return render_template("page.html",page="auth",error=error)
@app.post("/logout")
def logout():
    session.clear()
    return redirect("/auth")
@app.get("/legacy")
def home():
    u=user()
    if not u:return redirect("/auth")
    topics=Topic.query.filter(~Topic.id.in_(db.select(db.metadata.tables["syllabus"].c.topic_id))).order_by(Topic.subject,Topic.id).all()
    rows=[(t,stats(u,t),db.session.get(Progress,(u.id,t.id))) for t in topics]
    return render_template("page.html",page="home",u=u,rows=rows,total=sum(s["total"] for t,s,p in rows),correct=sum(s["correct"] for t,s,p in rows),today=now())
@app.post("/exam")
def exam():
    u=require()
    name=request.form.get("name","").strip()
    if not name or len(name)>150:abort(400)
    u.exam=name
    db.session.commit()
    return redirect("/")
@app.post("/studied/<int:tid>")
def studied(tid):
    u=require(); allowed_topic(tid); t=db.get_or_404(Topic,tid)
    p=progress(u,t);p.studied=True;p.review=now()+timedelta(days=1)
    db.session.commit()
    return redirect(request.referrer if request.referrer and request.referrer.startswith(request.host_url) else "/legacy")
@app.route("/train/<int:tid>",methods=["GET","POST"])
def train(tid):
    import secrets
    u=require();allowed_topic(tid);t=db.get_or_404(Topic,tid);p=progress(u,t)
    syllabus=db.metadata.tables["syllabus"]
    item_id=db.session.execute(db.select(syllabus.c.id).where(syllabus.c.topic_id==tid)).scalar()
    default_level=min(max(p.stage,1),3)
    difficulty=request.args.get("level",default_level,type=int)
    if difficulty not in (1,2,3):abort(400)
    pending=session.get("pending",{})
    if request.method=="POST":
        token=request.form.get("token")
        if pending.get("token")!=token or pending.get("topic")!=tid or not token:abort(400)
        q=db.get_or_404(Question,pending["question"])
        if q.topic_id!=tid:abort(400)
        choice=request.form.get("answer")
        choices="ABCDE" if "[A-E]" in q.source else "CE"
        if not choice or len(choice)!=1 or choice not in choices:abort(400)
        if Attempt.query.filter_by(token=token).first():abort(409)
        correct=choice==q.answer
        recent=Attempt.query.join(Question).filter(Attempt.user_id==u.id,Question.topic_id==tid,Question.difficulty==q.difficulty).order_by(Attempt.id.desc()).limit(max(0,p.streak)).all()
        advances=q.difficulty==p.stage and p.stage<=3
        db.session.add(Attempt(user_id=u.id,question_id=q.id,chosen=choice,correct=correct,reasoning=request.form.get("reasoning","")[:4000],token=token))
        if advances:
            if not correct or q.id not in {a.question_id for a in recent}:p.streak,p.stage=advance(p.streak,p.stage,correct)
        p.review=now()+timedelta(days=min(60,3**min(p.stage-1,4)) if correct else 1)
        db.session.commit()
        session.pop("pending",None)
        return render_template("page.html",page="feedback",u=u,t=t,q=q,p=p,correct=correct,item_id=item_id,difficulty=q.difficulty,advances=advances)
    q=None;token=None
    if pending.get("topic")==tid and pending.get("difficulty")==difficulty and pending.get("token"):
        candidate=db.session.get(Question,pending.get("question"))
        if candidate and candidate.topic_id==tid and not Attempt.query.filter_by(token=pending["token"]).first():q=candidate;token=pending["token"]
    if not q:
        answered=db.session.query(Attempt.question_id).filter_by(user_id=u.id)
        bank=Question.query.filter_by(topic_id=tid,difficulty=difficulty)
        q=bank.filter(~Question.id.in_(answered)).order_by(Question.id).first()
        if not q:
            recent=Attempt.query.join(Question).filter(Attempt.user_id==u.id,Question.topic_id==tid,Question.difficulty==difficulty).order_by(Attempt.id.desc()).limit(5).all()
            q=bank.filter(~Question.id.in_([a.question_id for a in recent])).order_by(db.func.random()).first()
        if q:
            token=secrets.token_hex(24)
            session["pending"]=dict(token=token,topic=tid,question=q.id,difficulty=difficulty)
    db.session.commit()
    return render_template("page.html",page="train",u=u,t=t,q=q,p=p,token=token,item_id=item_id,difficulty=difficulty,advances=difficulty==p.stage and p.stage<=3)
@app.get("/errors")
def errors():
    return redirect("/recovery")

@app.get("/errors/history")
def errors_history():
    u=require()
    rows=db.session.query(Attempt,Question).join(Question).filter(Attempt.user_id==u.id,Attempt.correct==False).order_by(Attempt.id.desc()).all()
    syllabus=db.metadata.tables["syllabus"]
    error_items={}
    if rows:
        topic_ids={q.topic_id for attempt,q in rows}
        statement=db.select(syllabus.c.topic_id,syllabus.c.id)
        statement=statement.where(syllabus.c.topic_id.in_(topic_ids))
        matches=db.session.execute(statement).all()
        error_items={topic_id:item_id for topic_id,item_id in matches}
    return render_template("page.html",page="errors",u=u,errors=rows,error_items=error_items)
@app.get("/reviews")
def reviews():
    u=require()
    rows=db.session.query(Progress,Topic).join(Topic).filter(Progress.user_id==u.id,Progress.review<=now()).all()
    return render_template("page.html",page="reviews",u=u,reviews=rows)
def seed():
    if Topic.query.first():return
    t=Topic(subject="Língua Portuguesa",name="Sujeito e concordância verbal",theory="Localize o verbo e pergunte quem ou o que pratica a ação ou apresenta o estado. O verbo concorda com o núcleo do sujeito, mesmo quando o sujeito vem depois do verbo.")
    db.session.add(t);db.session.flush()
    for statement,answer,explanation in [
        ("Em 'Chegaram os materiais', o sujeito é 'os materiais'.","C","O sujeito está depois do verbo."),
        ("Em 'A organização dos arquivos facilitou o trabalho', o núcleo do sujeito é 'arquivos'.","E","O núcleo é organização; dos arquivos complementa o nome."),
        ("Em 'Revisar os documentos é necessário', o sujeito é oracional.","C","A oração infinitiva exerce função de sujeito."),
        ("Em 'Durante o expediente, chegaram os fiscais', 'durante o expediente' é sujeito.","E","É adjunto adverbial de tempo."),
        ("Em 'As servidoras entregaram os relatórios', o verbo está no plural.","C","Concorda com servidoras."),
        ("Em 'A falta de recursos prejudicou o setor', o núcleo do sujeito é falta.","C","O núcleo é o substantivo falta."),
        ("Em 'Surgiram novas dúvidas', o sujeito é inexistente.","E","Novas dúvidas é sujeito posposto."),
        ("Em 'Os resultados da avaliação foram divulgados', o núcleo é resultados.","C","Da avaliação modifica resultados."),
        ("Em 'É importante estudar', estudar funciona como sujeito oracional.","C","O infinitivo exerce função de sujeito."),
        ("Em 'O diretor e a gerente chegaram', o sujeito é simples.","E","Há dois núcleos: diretor e gerente.")]:
        db.session.add(Question(topic_id=t.id,statement=statement,answer=answer,explanation=explanation))
    db.session.commit()
from catalog import install
allowed_topic=install(app,db,User,Topic,Question,Progress,require,user,stats,progress,now)
from recovery import install as install_recovery
install_recovery(app,db,require,Topic,Question,Attempt,Progress,allowed_topic,now)
from pdf_workspace import install as install_pdf_workspace
install_pdf_workspace(app,db,require,now)
with app.app_context():
    target=db.engine.url
    if target.get_backend_name()=="postgresql":
        app.logger.warning("PostgreSQL de destino: host=%r porta=%r usuario=%r banco=%r (senha omitida)",target.host,target.port or 5432,target.username,target.database)
    try:
        db.create_all()
        seed()
        app.extensions["national_motor"]["seed_bb"]()
        app.extensions["national_motor"]["seed_federal"]()
        app.extensions["national_motor"]["seed_seedf_integrated"]()
        app.extensions["national_motor"]["seed_seedf_df_materials"]()
        app.extensions["national_motor"]["start"]()
    except SQLAlchemyError as exc:
        original=getattr(exc,"orig",None)
        state=getattr(original,"sqlstate",None)
        if target.get_backend_name()=="postgresql" and state in ("28P01","28000"):
            app.logger.error("PostgreSQL recusou a autenticação. Revise a senha e o usuário da conexão efetiva acima. Nenhum banco alternativo será usado.")
            raise SystemExit(1) from None
        raise

if __name__ == "__main__":
    if PERSONAL_CHATGPT:raise SystemExit("Use run_chatgpt_local.py serve para garantir o cofre e a execução pessoal.")
    app.run(host="0.0.0.0", port=5000)
