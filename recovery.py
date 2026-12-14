from flask import Blueprint, request, render_template, redirect, abort, flash, url_for
from urllib.parse import urlsplit
from sqlalchemy import func
from pathlib import Path
import json
from datetime import timedelta, timezone
from study_sheet import build_study_sequence
from zoneinfo import ZoneInfo

def priority(official=None,incidence=None,difficulty=None,pending=None,review=None):
    pairs=[(35,official),(25,incidence),(25,difficulty),(10,pending),(5,review)]
    valid=[(w,v) for w,v in pairs if v is not None]
    return round(sum(w*max(0,min(100,v)) for w,v in valid)/sum(w for w,v in valid)) if valid else None

def install(app,db,require,Topic,Question,Attempt,Progress,allowed_topic,now):
    bp=Blueprint("recovery",__name__)
    plan=json.loads((Path(__file__).parent/"data"/"sedf_plan.json").read_text(encoding="utf-8"))
    subjects,ordered,sequence,stage_names,stage_members,ranges=build_study_sequence(plan)
    activity_map={a["id"]:a for a in plan}
    stages=[dict(number=n,id=ids[0],subject=activity_map[ids[0]]["subject"],title=stage_names[n]) for n,ids in stage_members.items()]
    stage_by_number={s["number"]:s for s in stages}
    preferred=["Língua Portuguesa","Temas Educacionais e Pedagogicos","Legislação","Noções de Administração","Noções de Direito Administrativo","Lei Complementar nº 840/2011","Noções de Informática"]
    subjects.sort(key=lambda s:preferred.index(s) if s in preferred else len(preferred))
    class Difficulty(db.Model):
        id=db.Column(db.Integer,primary_key=True)
        user_id=db.Column(db.Integer,db.ForeignKey("user.id"),nullable=False,index=True)
        topic_id=db.Column(db.Integer,db.ForeignKey("topic.id"))
        title=db.Column(db.String(200),nullable=False)
        link=db.Column(db.String(1000))
        statement=db.Column(db.Text)
        answer=db.Column(db.Text)
        reasoning=db.Column(db.Text)
        notes=db.Column(db.Text)
        status=db.Column(db.String(40),default="Em recuperação")
        created=db.Column(db.DateTime,default=now)
    class RecoveryDetail(db.Model):
        difficulty_id=db.Column(db.Integer,db.ForeignKey("difficulty.id"),primary_key=True)
        subject=db.Column(db.String(100),nullable=False)
        activity_id=db.Column(db.Integer)
    class RecoveryEvent(db.Model):
        id=db.Column(db.Integer,primary_key=True)
        user_id=db.Column(db.Integer,db.ForeignKey("user.id"),nullable=False,index=True)
        difficulty_id=db.Column(db.Integer,db.ForeignKey("difficulty.id"),nullable=False)
        status=db.Column(db.String(40),nullable=False)
        note=db.Column(db.Text)
        created=db.Column(db.DateTime,default=now)
    statuses=("Em recuperação","Em treinamento","Aguardando revisão","Dificuldade superada")
    def owned_topics(u):
        sy=db.metadata.tables["syllabus"]; ro=db.metadata.tables["role"]; co=db.metadata.tables["contest"]
        owned=db.select(sy.c.topic_id).select_from(sy.join(ro,sy.c.role_id==ro.c.id).join(co,ro.c.contest_id==co.c.id)).where(co.c.owner_id==u.id)
        return Topic.query.filter(db.or_(Topic.id.in_(owned),~Topic.id.in_(db.select(sy.c.topic_id)))).order_by(Topic.subject,Topic.id).all()
    @bp.route("/recovery",methods=["GET","POST"])
    def index():
        u=require()
        topics=owned_topics(u)
        available_subjects=list(dict.fromkeys(subjects+[t.subject for t in topics]))
        if request.method=="POST":
            title=request.form.get("title","").strip()
            subject=request.form.get("subject","")
            if not title or len(title)>200 or subject not in available_subjects:abort(400)
            link=request.form.get("link","").strip()
            if link:
                parsed=urlsplit(link)
                if parsed.scheme not in ("http","https") or not parsed.hostname or parsed.username or parsed.password or len(link)>1000:abort(400)
            tid=request.form.get("topic_id",type=int)
            aid=request.form.get("activity_id",type=int)
            raw_stage=request.form.get("stage","").strip()
            if raw_stage:
                if not raw_stage.isdigit() or int(raw_stage) not in stage_by_number:abort(400)
                chosen_stage=stage_by_number[int(raw_stage)]
                if chosen_stage["subject"]!=subject or (aid and sequence.get(aid)!=chosen_stage["number"]):abort(400)
                aid=chosen_stage["id"]
            activity=activity_map.get(aid) if aid else None
            if activity and activity["subject"]!=subject:abort(400)
            if aid and not activity:abort(400)
            if tid:
                allowed_topic(tid);t=db.get_or_404(Topic,tid)
                if t.subject!=subject:abort(400)
            d=Difficulty(user_id=u.id,topic_id=tid,title=title,link=link,statement=request.form.get("statement","")[:20000],answer=request.form.get("answer","")[:4000],reasoning=request.form.get("reasoning","")[:10000])
            db.session.add(d);db.session.flush()
            db.session.add(RecoveryDetail(difficulty_id=d.id,subject=subject,activity_id=aid))
            db.session.add(RecoveryEvent(user_id=u.id,difficulty_id=d.id,status="Em recuperação",note="Dificuldade cadastrada"))
            db.session.commit();flash("Dificuldade salva no seu histórico.")
            return redirect(url_for("recovery.index",subject=subject))
        selected=request.args.get("subject","")
        selected_stage=request.args.get("stage",type=int)
        requested_activity=request.args.get("activity",type=int)
        if selected_stage is None and requested_activity in sequence:selected_stage=sequence[requested_activity]
        preselected=stage_by_number.get(selected_stage)
        if preselected and (not selected or selected==preselected["subject"]):selected=preselected["subject"]
        else:preselected=None
        if selected and selected not in available_subjects:abort(400)
        rows=db.session.query(Difficulty,RecoveryDetail).outerjoin(RecoveryDetail,RecoveryDetail.difficulty_id==Difficulty.id).filter(Difficulty.user_id==u.id).order_by(Difficulty.id.desc()).all()
        attempts=db.session.query(Attempt,Question,Topic).join(Question,Attempt.question_id==Question.id).join(Topic,Question.topic_id==Topic.id).filter(Attempt.user_id==u.id).order_by(Attempt.created.desc(),Attempt.id.desc()).all()
        metrics={s:dict(total=0,correct=0,errors=0,open=0) for s in available_subjects}
        for a,q,t in attempts:
            g=metrics.setdefault(t.subject,dict(total=0,correct=0,errors=0,open=0));g["total"]+=1;g["correct"]+=int(a.correct);g["errors"]+=int(not a.correct)
        topicmap={t.id:t for t in topics}
        def subject_of(d,detail):
            return detail.subject if detail else topicmap[d.topic_id].subject if d.topic_id in topicmap else "Sem disciplina"
        for d,detail in rows:
            s=subject_of(d,detail)
            if d.status!="Dificuldade superada":metrics.setdefault(s,dict(total=0,correct=0,errors=0,open=0))["open"]+=1
        visible=[(d,detail,subject_of(d,detail)) for d,detail in rows if not selected or subject_of(d,detail)==selected]
        lookup={d.id:(d,subject_of(d,detail)) for d,detail in rows}
        timeline=[]
        for a,q,t in attempts:
            if selected and t.subject!=selected:continue
            timeline.append(dict(date=a.created,subject=t.subject,title=t.name,status="Acerto" if a.correct else "Erro",note=q.statement,reasoning=a.reasoning,answer=a.chosen,gabarito=q.answer,explanation=q.explanation,topic=t.id))
        for e in RecoveryEvent.query.filter_by(user_id=u.id).order_by(RecoveryEvent.id.desc()).all():
            if e.difficulty_id not in lookup:continue
            d,s=lookup[e.difficulty_id]
            if selected and s!=selected:continue
            timeline.append(dict(date=e.created,subject=s,title=d.title,status=e.status,note=e.note,difficulty=d.id))
        logged={e.difficulty_id for e in RecoveryEvent.query.filter_by(user_id=u.id).all()}
        for d,detail,s in visible:
            if d.id not in logged:timeline.append(dict(date=d.created,subject=s,title=d.title,status=d.status,note="Registro anterior",difficulty=d.id))
        timeline.sort(key=lambda x:x["date"],reverse=True)
        for e in timeline:e["date_label"]=e["date"].replace(tzinfo=timezone.utc).astimezone(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m/%Y %H:%M")
        recent=attempts[0][2] if attempts else None
        totals=dict(total=sum(g["total"] for g in metrics.values()),correct=sum(g["correct"] for g in metrics.values()),open=sum(g["open"] for g in metrics.values()))
        progress_rows={p.topic_id:p for p in Progress.query.filter_by(user_id=u.id).all()}
        page=max(1,request.args.get("page",1,type=int))
        return render_template("recovery.html",u=u,rows=visible,subjects=available_subjects,selected=selected,metrics=metrics,topics=topics,stages=stages,preselected=preselected,sequence=sequence,stage_names=stage_names,activity_map=activity_map,timeline=timeline[(page-1)*40:page*40],page=page,has_next=len(timeline)>page*40,totals=totals,recent=recent,progress_rows=progress_rows,statuses=statuses)
    @bp.post("/recovery/<int:did>")
    def update(did):
        u=require();d=db.get_or_404(Difficulty,did)
        if d.user_id!=u.id:abort(404)
        status=request.form.get("status")
        if status not in statuses:abort(400)
        note=request.form.get("notes","")[:20000]
        d.status=status;d.notes=note
        db.session.add(RecoveryEvent(user_id=u.id,difficulty_id=d.id,status=status,note=note))
        db.session.commit();flash("Evolução registrada.")
        return redirect(url_for("recovery.index"))
    app.register_blueprint(bp)
