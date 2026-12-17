"""Catalog and syllabus: additive schema, no destructive migrations."""
from flask import Blueprint, request, render_template, redirect, url_for, abort, flash
from sqlalchemy import UniqueConstraint
from datetime import timedelta
from io import BytesIO
from pypdf import PdfReader
import json
import os
from urllib.parse import urlencode
import learning

def install(app,db,User,Topic,Question,Progress,require,user,stats,progress,now):
    bp=Blueprint("catalog",__name__)
    class Contest(db.Model):
        id=db.Column(db.Integer,primary_key=True)
        owner_id=db.Column(db.Integer,db.ForeignKey("user.id"),nullable=False)
        organ=db.Column(db.String(180),nullable=False)
        state=db.Column(db.String(2))
        city=db.Column(db.String(120))
        status=db.Column(db.String(60),nullable=False)
        board=db.Column(db.String(120))
        source=db.Column(db.String(500))
        updated=db.Column(db.DateTime,default=now)
    class Role(db.Model):
        id=db.Column(db.Integer,primary_key=True)
        contest_id=db.Column(db.Integer,db.ForeignKey("contest.id"),nullable=False)
        name=db.Column(db.String(180),nullable=False)
        education=db.Column(db.String(120))
        notice=db.Column(db.Text)
        original=db.Column(db.Text)
        source=db.Column(db.String(500))
    class Enrollment(db.Model):
        user_id=db.Column(db.Integer,db.ForeignKey("user.id"),primary_key=True)
        role_id=db.Column(db.Integer,db.ForeignKey("role.id"),primary_key=True)
        favorite=db.Column(db.Boolean,default=False)
    class Syllabus(db.Model):
        id=db.Column(db.Integer,primary_key=True)
        role_id=db.Column(db.Integer,db.ForeignKey("role.id"),nullable=False)
        topic_id=db.Column(db.Integer,db.ForeignKey("topic.id"),nullable=False)
        block=db.Column(db.String(150),nullable=False)
        subject=db.Column(db.String(100),nullable=False)
        section=db.Column(db.String(150),nullable=False)
        original=db.Column(db.Text,nullable=False)
        origin=db.Column(db.String(40),nullable=False)
        __table_args__=(UniqueConstraint("role_id","block","subject","section","topic_id"),)
    class Marker(db.Model):
        user_id=db.Column(db.Integer,db.ForeignKey("user.id"),primary_key=True)
        item_id=db.Column(db.Integer,db.ForeignKey("syllabus.id"),primary_key=True)
        summary=db.Column(db.Boolean,default=False)
        practice=db.Column(db.Boolean,default=False)
        reviewed=db.Column(db.Boolean,default=False)
        minutes=db.Column(db.Integer,default=0)
    class Lesson(db.Model):
        topic_id=db.Column(db.Integer,db.ForeignKey("topic.id"),primary_key=True)
        content=db.Column(db.Text,nullable=False)
        source=db.Column(db.String(100),nullable=False)
    class AIUsage(db.Model):
        id=db.Column(db.Integer,primary_key=True)
        user_id=db.Column(db.Integer,db.ForeignKey("user.id"),nullable=False,index=True)
        created=db.Column(db.DateTime,default=now,index=True)
    def reserve_ai(u):
        if not learning.enabled():raise ValueError("Conecte seu ChatGPT pelo modo pessoal (run_chatgpt_local.py connect) e selecione um modelo." if learning.provider()=="chatgpt_plan" else "Configure GROQ_API_KEY (ou a chave do provedor selecionado) na VPS para ativar o professor IA.")
        since=now().replace(hour=0,minute=0,second=0,microsecond=0)
        daily=AIUsage.query.filter(AIUsage.created>=since)
        motor_calls=db.metadata.tables.get("national_call")
        background=db.session.execute(db.select(db.func.count()).select_from(motor_calls).where(motor_calls.c.created>=since)).scalar() if motor_calls is not None else 0
        if daily.filter(AIUsage.user_id==u.id).count()>=int(os.getenv("AI_DAILY_USER_LIMIT","15")) or daily.count()+background>=int(os.getenv("AI_DAILY_GLOBAL_LIMIT","50")):raise ValueError("Limite diário de solicitações de IA atingido.")
        if AIUsage.query.filter(AIUsage.user_id==u.id,AIUsage.created>=now()-timedelta(seconds=15)).first():raise ValueError("Aguarde alguns segundos antes de solicitar outra geração.")
        db.session.add(AIUsage(user_id=u.id));db.session.commit()
    def context_for(i,t):
        r=role(i.role_id);c=contest(r.contest_id)
        return dict(contest=c.organ,role=r.name,board=c.board or "Não definida",subject=i.subject,section=i.section,topic=t.name,reference=i.original[:2500])
    def seed_local(i,t,ctx):
        local=learning.local_lesson(i.subject,t.name)
        if local and learning.format_for(ctx["board"])=="CE" and not Question.query.filter_by(topic_id=t.id).first():
            for difficulty,questions in learning.HYPHEN_QUESTIONS.items():
                for statement,answer,explanation in questions:
                    db.session.add(Question(topic_id=t.id,statement=statement,answer=answer,explanation=explanation,difficulty=difficulty,source="Autoral — treino certo/errado; não é questão oficial"))
    @bp.post("/learn/<int:iid>/generate")
    def generate_learning(iid):
        i=item(iid);u=require();t=db.session.get(Topic,i.topic_id);ctx=context_for(i,t)
        action=request.form.get("action","lesson")
        try:
            if action=="lesson":
                if db.session.get(Lesson,t.id) or learning.local_lesson(i.subject,t.name):return redirect(url_for("catalog.learn",iid=iid))
                reserve_ai(u);content=learning.lesson(ctx)
                if not db.session.get(Lesson,t.id):db.session.add(Lesson(topic_id=t.id,content=json.dumps(content,ensure_ascii=False),source="Aula autoral gerada por IA — confira fontes oficiais"))
            elif action=="questions":
                difficulty=request.form.get("difficulty",type=int)
                if difficulty not in (1,2,3):abort(400)
                reserve_ai(u)
                existing=Question.query.filter_by(topic_id=t.id).all()
                fmt=learning.format_for(ctx["board"])
                new=learning.questions(ctx,difficulty,[q.statement for q in existing],fmt)
                known={q.statement.strip().casefold() for q in existing}
                for statement,answer,explanation in new:
                    if statement.strip().casefold() not in known:
                        db.session.add(Question(topic_id=t.id,statement=statement,answer=answer,explanation=explanation,difficulty=difficulty,source=("IA autoral [A-E]" if fmt=="ABCDE" else "IA autoral — certo/errado")+" — não oficial"))
            else:abort(400)
            db.session.commit();flash("Material preparado e salvo.")
        except (ValueError,TypeError,KeyError) as exc:
            db.session.rollback();flash(str(exc) if isinstance(exc,ValueError) else "A IA não retornou material válido.")
        except Exception:
            db.session.rollback();app.logger.exception("Falha ao gerar conteúdo");flash("Não foi possível salvar o material. Tente novamente.")
        return redirect(url_for("catalog.learn",iid=iid))
    @bp.post("/ai/test")
    def ai_test():
        u=require()
        try:
            reserve_ai(u)
            learning.test_connection()
            flash("Conexão com "+learning.provider().upper()+" confirmada: a API respondeu com sucesso.")
        except ValueError as exc:
            flash(str(exc))
        except Exception:
            app.logger.exception("Falha no teste da API")
            flash("Não foi possível testar a API.")
        return redirect(url_for("catalog.contest_search"))
    @bp.route("/contest-search",methods=["GET","POST"])
    def contest_search():
        u=require();result=None;sources=[];query=""
        if request.method=="POST":
            query=request.form.get("query","").strip()
            if not 3<=len(query)<=300:abort(400)
            try:
                result,sources=learning.search_contests(query)
            except (ValueError,TypeError,KeyError) as exc:
                flash(str(exc) if isinstance(exc,ValueError) else "Pesquisa indisponível.")
            except Exception:
                app.logger.exception("Falha na pesquisa de concursos");flash("Pesquisa indisponível.")
        return render_template("catalog.html",u=u,page="search",result=result,sources=sources,query=query,ai_enabled=learning.enabled(),ai_provider=learning.provider())
    statuses=["Inscrições abertas","Previsto","Autorizado","Comissão formada","Banca definida","Edital publicado","Inscrições encerradas","Em andamento","Não verificado"]
    def contest(cid):
        c=db.get_or_404(Contest,cid)
        if c.owner_id!=require().id:abort(404)
        return c
    def role(rid):
        r=db.get_or_404(Role,rid);contest(r.contest_id);return r
    def item(iid):
        i=db.get_or_404(Syllabus,iid);role(i.role_id);return i
    def link(v):
        from urllib.parse import urlparse
        v=v.strip()
        if v and (urlparse(v).scheme not in ("https","http") or not urlparse(v).hostname):abort(400)
        return v[:500]
    @bp.get("/")
    def landing():
        return redirect("/dashboard" if user() else "/auth")
    @bp.get("/contests")
    def index():
        u=user()
        if not u:return redirect("/auth")
        q=Contest.query.filter_by(owner_id=u.id)
        for field in ("state","status","board"):
            v=request.args.get(field,"").strip()
            if v:q=q.filter(getattr(Contest,field).ilike("%"+v+"%"))
        term=request.args.get("q","").strip()
        if term:q=q.filter(Contest.organ.ilike("%"+term+"%"))
        return render_template("catalog.html",u=u,page="catalog",contests=q.order_by(Contest.updated.desc()).all(),statuses=statuses)
    @bp.post("/sedf/start")
    def sedf_start():
        from pathlib import Path
        u=require()
        organ="SEDF — preparação pré-edital"
        c=Contest.query.filter_by(owner_id=u.id,organ=organ).first()
        if not c:
            c=Contest(owner_id=u.id,organ=organ,state="DF",city="Brasília",status="Não verificado",board="Quadrix (referência de estudo)")
            db.session.add(c);db.session.flush()
        name="Monitor em Gestão Educacional — trilha de referência"
        r=Role.query.filter_by(contest_id=c.id,name=name).first()
        if not r:
            r=Role(contest_id=c.id,name=name);db.session.add(r);db.session.flush()
        plan=json.loads((Path(__file__).parent/"data"/"sedf_plan.json").read_text(encoding="utf-8"))
        existing={i.original for i in Syllabus.query.filter_by(role_id=r.id).all()}
        for a in plan:
            if a["type"] not in ("Aula","Exercícios Gran"):continue
            original="Etapa %s | %s | %s | %s min"%(a["id"],a["title"],a["type"],a["minutes"])
            if original in existing:continue
            title=a["title"][:150]
            block="Preparação complementar" if a["subject"] in ("Inteligência Emocional","Redação Discursiva","Atualidades (Somente para a Prova Discursiva)") else "Preparação pré-edital"
            t=Topic(subject=a["subject"],name=title,theory="Roteiro de estudo: "+a["title"]+". Consulte a aula indicada no seu curso. Material teórico integral não fornecido no anexo.")
            db.session.add(t);db.session.flush()
            db.session.add(Syllabus(role_id=r.id,topic_id=t.id,block=block,subject=a["subject"],section=a["section"],original=original,origin="informado pelo usuário"))
        if not db.session.get(Enrollment,(u.id,r.id)):db.session.add(Enrollment(user_id=u.id,role_id=r.id))
        db.session.commit()
        return redirect(url_for("catalog.preparation",rid=r.id))
    @bp.get("/sedf/plan/<int:rid>")
    def sedf_plan(rid):
        from pathlib import Path
        r=role(rid)
        if contest(r.contest_id).organ!="SEDF — preparação pré-edital":abort(404)
        plan=json.loads((Path(__file__).parent/"data"/"sedf_plan.json").read_text(encoding="utf-8"))
        day=request.args.get("day",1,type=int)
        if not 0<=day<=275:abort(400)
        items=Syllabus.query.filter_by(role_id=rid).all()
        links={int(i.original.split(" | ")[0].split()[-1]):i.id for i in items if i.original.startswith("Etapa ") and i.original.split(" | ")[0].split()[-1].isdigit()}
        return render_template("sedf_plan.html",r=r,day=day,activities=[a for a in plan if a["day"]==day],links=links)
    @bp.post("/catalog/create")
    def create():
        u=require();organ=request.form.get("organ","").strip()
        if not organ or len(organ)>180:abort(400)
        status=request.form.get("status","Não verificado")
        if status not in statuses:abort(400)
        source=link(request.form.get("source",""))
        if not source:status="Não verificado"
        c=Contest(owner_id=u.id,organ=organ,state=request.form.get("state","")[:2].upper(),city=request.form.get("city","")[:120],status=status,board=request.form.get("board","")[:120],source=source)
        db.session.add(c);db.session.commit()
        return redirect(url_for("catalog.detail",cid=c.id))
    @bp.get("/catalog/<int:cid>")
    def detail(cid):
        c=contest(cid)
        return render_template("catalog.html",u=require(),page="detail",c=c,roles=Role.query.filter_by(contest_id=cid).all())
    @bp.post("/catalog/<int:cid>/role")
    def add_role(cid):
        c=contest(cid);name=request.form.get("name","").strip()
        if not name or len(name)>180:abort(400)
        r=Role(contest_id=c.id,name=name,education=request.form.get("education","")[:120])
        db.session.add(r);db.session.commit()
        return redirect(url_for("catalog.preparation",rid=r.id))
    @bp.get("/preparation/<int:rid>")
    def preparation(rid):
        r=role(rid);u=require()
        items=Syllabus.query.filter_by(role_id=rid).order_by(Syllabus.id).all()
        rows=[]
        for i in items:
            t=db.session.get(Topic,i.topic_id)
            rows.append((i,t,stats(u,t),db.session.get(Progress,(u.id,t.id)),db.session.get(Marker,(u.id,i.id))))
        # Provisional pedagogical sequence, not official subject weights.
        order=["Língua Portuguesa","Temas Educacionais e Pedagogicos","Legislação","Noções de Administração","Noções de Direito Administrativo","Lei Complementar nº 840/2011","Noções de Informática","Lei nº 11.340/2006 - Lei Maria da Penha","Conhecimentos Acerca do Distrito Federal","Plano Distrital de Política para Mulheres","Primeiros Socorros","Redação Discursiva","Atualidades (Somente para a Prova Discursiva)","Inteligência Emocional"]
        is_sedf="SEDF" in contest(r.contest_id).organ.upper() or "SEEDF" in contest(r.contest_id).organ.upper()
        mode=request.args.get("order","priority")
        groups={}
        for row in rows:groups.setdefault(row[0].subject,[]).append(row)
        def rank(subject):return order.index(subject) if subject in order else len(order)
        subjects=list(groups)
        if is_sedf and mode!="original":subjects.sort(key=rank)
        ordered_groups=[dict(grouper=name,list=groups[name],rank=rank(name)+1 if is_sedf and name in order else None,priority=("Máxima" if rank(name)<3 else "Alta" if rank(name)<8 else "Média" if rank(name)<11 else "Complementar") if is_sedf and name in order else "Não definida") for name in subjects]
        studied=sum(bool(p and p.studied) for i,t,s,p,m in rows)
        mastered=sum(s["level"]=="Domínio comprovado" for i,t,s,p,m in rows)
        return render_template("catalog.html",u=u,page="prep",r=r,c=contest(r.contest_id),rows=rows,ordered_groups=ordered_groups,is_sedf=is_sedf,studied=studied,mastered=mastered,enrolled=db.session.get(Enrollment,(u.id,r.id)))
    @bp.post("/preparation/<int:rid>/enroll")
    def enroll(rid):
        r=role(rid);u=require();e=db.session.get(Enrollment,(u.id,r.id))
        if not e:e=Enrollment(user_id=u.id,role_id=r.id);db.session.add(e)
        if request.form.get("favorite"):e.favorite=not e.favorite
        db.session.commit()
        return redirect(url_for("catalog.preparation",rid=rid))
    @bp.get("/my-contests")
    def mine():
        u=require()
        rows=db.session.query(Enrollment,Role,Contest).join(Role,Enrollment.role_id==Role.id).join(Contest,Role.contest_id==Contest.id).filter(Enrollment.user_id==u.id,Contest.owner_id==u.id).all()
        return render_template("catalog.html",u=u,page="mine",enrollments=rows)
    @bp.post("/preparation/<int:rid>/extract")
    def extract(rid):
        r=role(rid);f=request.files.get("pdf")
        if not f:abort(400)
        try:
            pdf=PdfReader(BytesIO(f.read()))
            if len(pdf.pages)>250:raise ValueError("PDF excede 250 páginas")
            pages=[p.extract_text() or "" for p in pdf.pages]
            text="\n\n".join("[Página %s]\n%s"%(n+1,p) for n,p in enumerate(pages))
            if len(text.strip())<30 or not any(pages):raise ValueError("PDF sem texto selecionável")
        except Exception:
            flash("Não foi possível extrair o PDF. Utilize PDF textual ou cole o conteúdo programático.");return redirect(url_for("catalog.preparation",rid=rid))
        r.original=text;r.source=link(request.form.get("source",""));db.session.commit()
        return redirect(url_for("catalog.preparation",rid=rid))
    @bp.post("/preparation/<int:rid>/syllabus")
    def syllabus(rid):
        r=role(rid);raw=request.form.get("items","")
        try:
            lines=json.loads(raw)
            if not isinstance(lines,list) or not 1<=len(lines)<=2000:raise ValueError()
            clean=[]
            for a in lines:
                row=[a[k].strip() for k in ("bloco","disciplina","assunto","subassunto","original")]
                if not all(row) or any(len(v)>lim for v,lim in zip(row,[150,100,150,150,20000])):raise ValueError()
                origin=a.get("origem","informado pelo usuário")
                if origin not in ("informado pelo usuário","edital anterior","estimado","subdivisão didática"):raise ValueError()
                clean.append((*row,origin))
        except (ValueError,TypeError,KeyError,AttributeError):
            flash("JSON inválido: confira campos e limites.");return redirect(url_for("catalog.preparation",rid=rid))
        for block,subject,section,name,original,origin in clean:
            # Reuse only the same exact item in this role, not unrelated legacy content.
            exists=Syllabus.query.join(Topic,Syllabus.topic_id==Topic.id).filter(Syllabus.role_id==rid,Syllabus.block==block,Syllabus.subject==subject,Syllabus.section==section,Topic.name==name).first()
            if exists:continue
            t=Topic(subject=subject,name=name,theory="Material didático ainda não cadastrado.")
            db.session.add(t);db.session.flush()
            db.session.add(Syllabus(role_id=rid,topic_id=t.id,block=block,subject=subject,section=section,original=original,origin=origin))
        r.notice=raw;db.session.commit()
        flash("Conteúdo importado. Confira a correspondência com o edital original.")
        return redirect(url_for("catalog.preparation",rid=rid))
    @bp.route("/learn/<int:iid>",methods=["GET","POST"])
    def learn(iid):
        i=item(iid);u=require();t=db.session.get(Topic,i.topic_id);p=progress(u,t)
        m=db.session.get(Marker,(u.id,i.id))
        if not m:m=Marker(user_id=u.id,item_id=i.id);db.session.add(m)
        if request.method=="POST":
            p.studied="studied" in request.form;m.summary="summary" in request.form;m.practice="practice" in request.form
            if "reviewed" in request.form and not m.reviewed:p.review=now()+timedelta(days=3)
            m.reviewed="reviewed" in request.form
            try: minutes=int(request.form.get("minutes","0"))
            except ValueError:abort(400)
            if not 0<=minutes<=100000:abort(400)
            m.minutes=minutes
            if p.studied and not p.review:p.review=now()+timedelta(days=1)
            db.session.commit();return redirect(url_for("catalog.learn",iid=iid))
        ctx=context_for(i,t)
        seed_local(i,t,ctx)
        db.session.commit()
        saved=db.session.get(Lesson,t.id)
        lesson=learning.local_lesson(i.subject,t.name) or (json.loads(saved.content) if saved else None)
        count={n:Question.query.filter_by(topic_id=t.id,difficulty=n).count() for n in (1,2,3)}
        search=" ".join((i.subject,t.name,ctx["board"]))
        materials=dict(web="https://www.google.com/search?"+urlencode({"q":search+" material de estudo concurso"}),video="https://www.youtube.com/results?"+urlencode({"search_query":search}),questions="https://www.google.com/search?"+urlencode({"q":search+" questões concurso"}))
        return render_template("catalog.html",u=u,page="learn",i=i,t=t,p=p,m=m,s=stats(u,t),question_count=sum(count.values()),counts=count,lesson=lesson,lesson_source=saved.source if saved else "Aula autoral preparada para a plataforma",board=ctx["board"],ai_enabled=learning.enabled(),materials=materials)
    def allowed_topic(tid):
        i=Syllabus.query.filter_by(topic_id=tid).first()
        if i:role(i.role_id)
    from study_center import install as install_study_center
    install_study_center(bp,app,db,Topic,Question,Progress,Syllabus,Role,Enrollment,require,role,item,context_for,reserve_ai,now,stats)
    from study_sheet import install as install_sheet
    install_sheet(bp,db,require,role,Syllabus,Topic,Progress,now)
    from question_center import install as install_questions
    install_questions(bp,app,db,require,reserve_ai,now)
    app.register_blueprint(bp)
    return allowed_topic
