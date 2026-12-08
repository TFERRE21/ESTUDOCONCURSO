"""Catalog and syllabus: additive schema, no destructive migrations."""
from flask import Blueprint, request, render_template, redirect, url_for, abort, flash
from sqlalchemy import UniqueConstraint
from datetime import timedelta
from io import BytesIO
from pypdf import PdfReader
import json
from pathlib import Path
from urllib.parse import urlencode
from math import isfinite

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
    class StudyWeight(db.Model):
        role_id=db.Column(db.Integer,db.ForeignKey("role.id"),primary_key=True)
        subject=db.Column(db.String(100),primary_key=True)
        points=db.Column(db.Float,nullable=False)
        source=db.Column(db.String(500),nullable=False)
    class StudyResource(db.Model):
        id=db.Column(db.Integer,primary_key=True)
        item_id=db.Column(db.Integer,db.ForeignKey("syllabus.id"),nullable=False)
        title=db.Column(db.String(180),nullable=False)
        url=db.Column(db.String(500),nullable=False)
        __table_args__=(UniqueConstraint("item_id","url"),)
    def plan_for(c):
        if c.organ!="SEDF — preparação pré-edital":return {}
        return {str(a["id"]):a for a in json.loads((Path(__file__).parent/"data"/"sedf_plan.json").read_text(encoding="utf-8"))}
    def material_meta(i,t,plan):
        key=i.original.split(" | ",1)[0].removeprefix("Etapa ") if i.original.startswith("Etapa ") else ""
        a=plan.get(key,{})
        query=" ".join((i.subject,t.name,a.get("teacher","")))
        from unicodedata import normalize
        import re
        term=normalize("NFKD",i.subject+" "+t.name).encode("ascii","ignore").decode().lower()
        official=[]
        for pattern,title,url in [
            (r"\b840\b","LC 840/2011 — SINJ-DF","https://www.sinj.df.gov.br/sinj/Norma/70196/LC_840.html"),
            (r"maria da penha|11[. ]?340","Lei Maria da Penha — Planalto","https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2006/lei/l11340.htm"),
            (r"\bldb\b|9[. ]?394|diretrizes e bases","LDB — Planalto","https://www.planalto.gov.br/ccivil_03/leis/l9394compilado.htm"),
            (r"constituicao federal|educacao na constituicao|\bcf[ /-]?88\b","Constituição Federal — Planalto","https://planalto.gov.br/ccivil_03/constituicao/constituicaocompilado.htm"),
            (r"lei organica|\blodf\b","Lei Orgânica do DF — SINJ-DF","https://www.sinj.df.gov.br/sinj/Norma/66634/LODF.html")
        ]:
            if re.search(pattern,term):official.append(dict(title=title,url=url))
        return dict(activity=a,official=official,search="https://www.google.com/search?"+urlencode({"q":query+" concurso material aula"}),videos="https://www.youtube.com/results?"+urlencode({"search_query":query}),questions="https://www.google.com/search?"+urlencode({"q":i.subject+" "+t.name+" questões concurso"}))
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
        studied=sum(bool(p and p.studied) for i,t,s,p,m in rows)
        mastered=sum(s["level"]=="Domínio comprovado" for i,t,s,p,m in rows)
        c=contest(r.contest_id);plan=plan_for(c)
        weights={w.subject:w for w in StudyWeight.query.filter_by(role_id=rid).all()}
        resources={}
        for resource in StudyResource.query.join(Syllabus,StudyResource.item_id==Syllabus.id).filter(Syllabus.role_id==rid).all():
            resources.setdefault(resource.item_id,[]).append(resource)
        groups={};meta={}
        for row in rows:
            i,t,s,p,m=row
            meta[i.id]=material_meta(i,t,plan)
            g=groups.setdefault(i.subject,dict(name=i.subject,rows=[],minutes=0,studied=0,total=0,correct=0,links=0,weight=weights.get(i.subject)))
            g["rows"].append(row);g["minutes"]+=meta[i.id]["activity"].get("minutes",0)
            g["studied"]+=bool(p and p.studied);g["total"]+=s["total"];g["correct"]+=s["correct"];g["links"]+=len(resources.get(i.id,[]))
        total_minutes=sum(g["minutes"] for g in groups.values())
        all_weights=bool(groups) and all(g["weight"] is not None for g in groups.values())
        total_points=sum(g["weight"].points for g in groups.values() if g["weight"] is not None)
        for g in groups.values():
            g["share"]=round(100*g["minutes"]/total_minutes,1) if total_minutes else None
            g["official_share"]=round(100*g["weight"].points/total_points,1) if all_weights and total_points else None
            g["coverage"]=round(100*g["studied"]/len(g["rows"]))
        order=request.args.get("sort","weight")
        if order=="pending": key=lambda g:(-len(g["rows"])+g["studied"],g["name"])
        elif order=="subject":key=lambda g:(g["name"].casefold(),)
        elif order=="hours":key=lambda g:(-g["minutes"],g["name"])
        else:key=lambda g:(g["weight"] is None,-g["weight"].points if g["weight"] is not None else 0,-g["minutes"],g["name"])
        subject_groups=sorted(groups.values(),key=key)
        return render_template("catalog.html",u=u,page="prep",r=r,c=c,rows=rows,studied=studied,mastered=mastered,enrolled=db.session.get(Enrollment,(u.id,r.id)),subject_groups=subject_groups,meta=meta,resources=resources,total_minutes=total_minutes,all_weights=all_weights,order=order)
    @bp.post("/preparation/<int:rid>/weight")
    def set_weight(rid):
        role(rid)
        subject=request.form.get("subject","")
        if not Syllabus.query.filter_by(role_id=rid,subject=subject).first():abort(404)
        w=db.session.get(StudyWeight,(rid,subject))
        if request.form.get("remove")=="1":
            if w:db.session.delete(w)
        else:
            try: points=float(request.form.get("points","").replace(",","."))
            except ValueError:abort(400)
            source=link(request.form.get("source",""))
            if not isfinite(points) or not 0<=points<=100000 or not source:abort(400)
            if not w:w=StudyWeight(role_id=rid,subject=subject);db.session.add(w)
            w.points=points;w.source=source
        db.session.commit()
        flash("Peso atualizado. Confira os pontos na fonte informada.")
        return redirect(url_for("catalog.preparation",rid=rid))
    @bp.post("/learn/<int:iid>/resource")
    def add_resource(iid):
        item(iid)
        title=request.form.get("title","").strip()
        address=link(request.form.get("url",""))
        if not title or len(title)>180 or not address:abort(400)
        if not StudyResource.query.filter_by(item_id=iid,url=address).first():
            db.session.add(StudyResource(item_id=iid,title=title,url=address))
            db.session.commit()
        return redirect(url_for("catalog.learn",iid=iid))
    @bp.post("/learn/<int:iid>/resource/<int:resource_id>/delete")
    def delete_resource(iid,resource_id):
        item(iid);resource=db.get_or_404(StudyResource,resource_id)
        if resource.item_id!=iid:abort(404)
        db.session.delete(resource);db.session.commit()
        return redirect(url_for("catalog.learn",iid=iid))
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
        db.session.commit()
        r=role(i.role_id);c=contest(r.contest_id)
        meta=material_meta(i,t,plan_for(c))
        resources=StudyResource.query.filter_by(item_id=iid).order_by(StudyResource.id).all()
        return render_template("catalog.html",u=u,page="learn",i=i,t=t,p=p,m=m,s=stats(u,t),question_count=Question.query.filter_by(topic_id=t.id).count(),meta=meta,resources=resources,r=r,c=c)
    def allowed_topic(tid):
        i=Syllabus.query.filter_by(topic_id=tid).first()
        if i:role(i.role_id)
    app.register_blueprint(bp)
    return allowed_topic
