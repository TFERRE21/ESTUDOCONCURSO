from collections import defaultdict
from datetime import timedelta
from flask import render_template, request, redirect, url_for, abort
from urllib.parse import urlsplit

def install(bp,db,require,SheetEntry,plan,today_fn,next_review,effective_entries=None,stage_names=None,stage_members=None):
    by_id={a["id"]:a for a in plan}
    stage_by_activity={i:n for n,ids in (stage_members or {}).items() for i in ids}
    states={"AC":"Acre","AL":"Alagoas","AP":"Amapá","AM":"Amazonas","BA":"Bahia","CE":"Ceará","DF":"Distrito Federal","ES":"Espírito Santo","GO":"Goiás","MA":"Maranhão","MT":"Mato Grosso","MS":"Mato Grosso do Sul","MG":"Minas Gerais","PA":"Pará","PB":"Paraíba","PR":"Paraná","PE":"Pernambuco","PI":"Piauí","RJ":"Rio de Janeiro","RN":"Rio Grande do Norte","RS":"Rio Grande do Sul","RO":"Rondônia","RR":"Roraima","SC":"Santa Catarina","SP":"São Paulo","SE":"Sergipe","TO":"Tocantins"}
    state_options={"ENTORNO":"DF e entorno","BR":"Brasil — todos os estados",**states}
    class ContestWatchState(db.Model):
        contest_id=db.Column(db.Integer,db.ForeignKey("contest_watch.id"),primary_key=True)
        uf=db.Column(db.String(8),nullable=False,index=True)
    class ReviewCompletion(db.Model):
        user_id=db.Column(db.Integer,db.ForeignKey("user.id"),primary_key=True)
        activity_id=db.Column(db.Integer,primary_key=True)
        due_on=db.Column(db.Date,primary_key=True)
        completed_on=db.Column(db.Date,nullable=False)
    class ContestWatch(db.Model):
        id=db.Column(db.Integer,primary_key=True)
        user_id=db.Column(db.Integer,db.ForeignKey("user.id"),nullable=False,index=True)
        organ=db.Column(db.String(180),nullable=False)
        role=db.Column(db.String(180),nullable=False)
        status=db.Column(db.String(40),nullable=False)
        salary=db.Column(db.String(120))
        vacancies=db.Column(db.String(120))
        board=db.Column(db.String(120))
        deadline=db.Column(db.String(120))
        source=db.Column(db.String(1000),nullable=False)
        registration=db.Column(db.String(1000))
    class ContestFeed(db.Model):
        id=db.Column(db.Integer,primary_key=True)
        updated=db.Column(db.DateTime,nullable=False)
        content=db.Column(db.Text,nullable=False)
    @bp.get("/dashboard/contest-feed")
    def contest_feed():
        require()
        import json
        from datetime import datetime,timezone
        from concurrent.futures import ThreadPoolExecutor
        from flask import jsonify
        from learning import search_contests
        now=datetime.now(timezone.utc).replace(tzinfo=None)
        uf=request.args.get("uf","ENTORNO").upper()
        if uf not in state_options:abort(400)
        cache_id=1 if uf=="ENTORNO" else 2 if uf=="BR" else 100+sorted(states).index(uf)
        cached=db.session.get(ContestFeed,cache_id)
        if cached and now-cached.updated<timedelta(hours=6):
            return jsonify(items=json.loads(cached.content),updated=cached.updated.isoformat()+"Z",cached=True)
        queries=["Distrito Federal Brasília inscrições abertas concurso nível superior","Distrito Federal concurso banca contratada autorizada SEEDF SES","Goiás entorno DF Padre Bernardo Águas Lindas concurso edital banca"]
        if uf!="ENTORNO":
            region="Brasil concursos federais estaduais municipais" if uf=="BR" else '"'+states[uf]+'" '+uf
            queries=[region+" inscrições abertas nível superior",region+" banca contratada concurso autorizado",region+" concurso previsto edital publicado"]
        with ThreadPoolExecutor(max_workers=3) as pool:
            results=list(pool.map(search_contests,queries))
        items=[];seen=set()
        for message,links in results:
            for link in links:
                if urlsplit(link["url"]).hostname!="news.google.com" or link["title"] in seen:continue
                seen.add(link["title"]);title=link["title"];low=title.casefold()
                category="Banca / autorização" if any(x in low for x in ("banca","autorizad","contratad")) else "Inscrições / edital" if any(x in low for x in ("inscriç","edital")) else "Previstos / notícias"
                items.append(dict(title=title,url=link["url"],category=category))
        if items:
            if not cached:cached=ContestFeed(id=cache_id);db.session.add(cached)
            cached.content=json.dumps(items,ensure_ascii=False);cached.updated=now
            try:db.session.commit()
            except Exception:db.session.rollback()
            return jsonify(items=items,updated=now.isoformat()+"Z",cached=False)
        return jsonify(items=json.loads(cached.content) if cached else [],updated=cached.updated.isoformat()+"Z" if cached else None,error="Consulta indisponível ou sem notícias. Confira as fontes oficiais.")
    def valid_url(v):
        p=urlsplit(v)
        return p.scheme in ("https","http") and bool(p.hostname) and not p.username and not p.password
    def review_rows(u,today):
        done={(r.activity_id,r.due_on) for r in ReviewCompletion.query.filter_by(user_id=u.id).all()}
        rows=[]
        if effective_entries:
            for e in effective_entries(u.id):
                if e.review_on and not e.review_done:
                    rows.append((e.review_on,dict(by_id[e.activity_id],title=stage_names[e.stage])))
        else:
            for e in SheetEntry.query.filter_by(user_id=u.id).all():
                if e.studied_on and e.activity_id in by_id:
                    due=next_review(e.studied_on)
                    if (e.activity_id,due) not in done:rows.append((due,by_id[e.activity_id]))
        return sorted(rows,key=lambda r:(r[0],r[1]["id"]))
    @bp.post("/dashboard/review/<int:aid>")
    def complete_review(aid):
        u=require()
        if effective_entries:
            n=stage_by_activity.get(aid)
            e=next((s for s in effective_entries(u.id) if s.stage==n),None)
            if not e or not e.review_on:abort(404)
            aid=e.activity_id;due=e.review_on
        else:
            e=db.session.get(SheetEntry,(u.id,aid))
            if not e or not e.studied_on or aid not in by_id:abort(404)
            due=next_review(e.studied_on)
        if not db.session.get(ReviewCompletion,(u.id,aid,due)):
            db.session.add(ReviewCompletion(user_id=u.id,activity_id=aid,due_on=due,completed_on=today_fn()));db.session.commit()
        return redirect(url_for("catalog.dashboard"))
    @bp.route("/dashboard",methods=["GET","POST"])
    def dashboard():
        u=require();today=today_fn()
        if request.method=="POST":
            fields={k:request.form.get(k,"").strip()[:limit] for k,limit in dict(organ=180,role=180,status=40,salary=120,vacancies=120,board=120,deadline=120,source=1000,registration=1000).items()}
            if not fields["organ"] or not fields["role"] or fields["status"] not in ("Inscrições abertas","Previsto","Edital publicado","Encerrado") or not valid_url(fields["source"]) or (fields["registration"] and not valid_url(fields["registration"])):abort(400)
            uf=request.form.get("uf","").upper()
            if uf not in ("", "BR", *states):abort(400)
            watch=ContestWatch(user_id=u.id,**fields);db.session.add(watch);db.session.flush()
            if uf:db.session.add(ContestWatchState(contest_id=watch.id,uf=uf))
            db.session.commit()
            return redirect(url_for("catalog.dashboard"))
        entries=effective_entries(u.id) if effective_entries else SheetEntry.query.filter_by(user_id=u.id).all()
        def empty():return {"total":0,"correct":0}
        manual=defaultdict(empty);training=defaultdict(empty);daily=defaultdict(empty);topics=defaultdict(empty)
        for e in entries:
            a=by_id.get(e.activity_id)
            if a and getattr(e,"scored",e.questions) and e.correct is not None:
                m=manual[a["subject"]];m["total"]+=getattr(e,"scored",e.questions);m["correct"]+=e.correct
        at=db.metadata.tables["attempt"];q=db.metadata.tables["question"];t=db.metadata.tables["topic"]
        rows=db.session.execute(db.select(at.c.correct,at.c.created,t.c.subject,t.c.name).select_from(at.join(q,at.c.question_id==q.c.id).join(t,q.c.topic_id==t.c.id)).where(at.c.user_id==u.id)).all()
        battery=db.metadata.tables.get("question_battery")
        battery_q=db.metadata.tables.get("battery_question")
        if battery is not None and battery_q is not None:
            rows+=db.session.execute(db.select(battery_q.c.correct,battery_q.c.answered_at,battery.c.subject,battery.c.topic).select_from(battery_q.join(battery,battery_q.c.battery_id==battery.c.id)).where(battery.c.user_id==u.id,battery_q.c.chosen.is_not(None))).all()
        for correct,created,subject,name in rows:
            for m in (training[subject],topics[(subject,name)]):
                m["total"]+=1;m["correct"]+=int(correct)
            if created:
                m=daily[created.date()];m["total"]+=1;m["correct"]+=int(correct)
        def ranked(items):
            out=[]
            for name,m in items:
                pct=round(100*m["correct"]/m["total"],1)
                out.append(dict(name=name,total=m["total"],correct=m["correct"],errors=m["total"]-m["correct"],pct=pct,advice="Rever teoria e corrigir erros" if pct<80 else "Resolver questões inéditas" if pct<95 else "Manter revisões e validar domínio"))
            return sorted(out,key=lambda x:(-x["errors"],x["pct"]))
        reviews=review_rows(u,today)
        return render_template("dashboard.html",states=states,state_options=state_options,watch_states=dict(db.session.execute(db.select(ContestWatchState.contest_id,ContestWatchState.uf).join(ContestWatch,ContestWatch.id==ContestWatchState.contest_id).where(ContestWatch.user_id==u.id)).all()),today=today,due=[r for r in reviews if r[0]<=today],upcoming=[r for r in reviews if today<r[0]<=today+timedelta(days=7)],completed=sum(e.status=="Concluído" for e in entries),count=len(stage_members) if effective_entries else len(plan),manual=ranked(manual.items()),training=ranked(training.items()),topics=ranked((s+" — "+n,m) for (s,n),m in topics.items())[:10],daily=[dict(day=d.strftime("%d/%m"),pct=round(100*m["correct"]/m["total"],1),total=m["total"]) for d,m in sorted(daily.items())[-30:]],contests=ContestWatch.query.filter_by(user_id=u.id).order_by(ContestWatch.id.desc()).all())
    @bp.post("/dashboard/contest/<int:cid>/status")
    def contest_status(cid):
        u=require();c=db.get_or_404(ContestWatch,cid)
        if c.user_id!=u.id:abort(404)
        status=request.form.get("status")
        if status not in ("Inscrições abertas","Previsto","Edital publicado","Encerrado"):abort(400)
        c.status=status;db.session.commit();return redirect(url_for("catalog.dashboard"))
    return ReviewCompletion
