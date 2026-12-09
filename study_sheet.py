import json
from calendar import monthrange
from zoneinfo import ZoneInfo

def study_today():
    return datetime.now(ZoneInfo('America/Sao_Paulo')).date()

def next_review(day):
    year=day.year+(day.month==12)
    month=day.month%12+1
    return day.replace(year=year,month=month,day=min(day.day,monthrange(year,month)[1]))
from pathlib import Path
from datetime import date, datetime, timedelta
from flask import request, render_template, jsonify, redirect, abort, url_for
from sqlalchemy.exc import IntegrityError

def build_study_sequence(plan):
    subjects=list(dict.fromkeys(a["subject"] for a in plan))
    # Presentation order only. Original IDs remain the keys of all persisted data.
    if "Revisão e questões" in subjects:
        subjects.remove("Revisão e questões");subjects.append("Revisão e questões")
    import re
    import unicodedata
    def subject_key(a):
        title=re.sub(r"^\s*\d+\s*[-–—.]\s*","",a["title"]).strip()
        # Strip only lesson-part and exercise suffixes, not law numbers.
        previous=None
        while previous!=title:
            previous=title
            title=re.sub(r"\s*(?:[-–—]\s*)?\b(?:parte\s+)?(?:[IVXLCDM]{1,8}|exercícios?|questões|final)\s*$","",title,flags=re.I).strip(" -–—")
        key=" ".join(unicodedata.normalize("NFKD",title.casefold()).encode("ascii","ignore").decode().split())
        if a["subject"]=="Lei Complementar nº 840/2011":return "lc 840/2011","Lei Complementar nº 840/2011"
        if a["subject"]=="Conhecimentos Acerca do Distrito Federal" and key in ("geografia","geografia do df"):return "geografia do df","Geografia do DF"
        if a["subject"]=="Inteligência Emocional" and key in ("os 50 fundamentos emocionais","os 50 fundamentos emocionais do concurseiro"):return "fundamentos emocionais","Os 50 fundamentos emocionais"
        return key or a["title"].casefold(),title or a["title"]
    ordered=[];sequence={};stage_names={};stage_members={}
    for subject_name in subjects:
        group=[a for a in plan if a["subject"]==subject_name]
        for section in dict.fromkeys(a["section"] for a in group):
            part=[a for a in group if a["section"]==section]
            groups={};labels={};review=[]
            for a in part:
                if a["type"] in ("Aula","Exercícios Gran"):
                    key,label=subject_key(a)
                    groups.setdefault(key,[]).append(a);labels.setdefault(key,label)
                else:review.append(a)
            if review:
                if len(groups)==1:groups[next(iter(groups))].extend(review)
                else:
                    key="__review__"
                    groups[key]=review
                    labels[key]="Prática diária" if subject_name=="Revisão e questões" else "Questões e revisões gerais — "+section
            for key,items in groups.items():
                n=len(stage_names)+1
                stage_names[n]=labels[key]
                stage_members[n]=[a["id"] for a in items]
                for a in items:
                    sequence[a["id"]]=n;ordered.append(a)
    stage_count=len(stage_names)
    assert len(sequence)==len(plan)==len(ordered)
    ranges={s:(min(sequence[a["id"]] for a in ordered if a["subject"]==s),max(sequence[a["id"]] for a in ordered if a["subject"]==s)) for s in subjects}
    return subjects,ordered,sequence,stage_names,stage_members,ranges

def install(bp,db,require,role,Syllabus,Topic,Progress,now):
    plan=json.loads((Path(__file__).parent/"data"/"sedf_plan.json").read_text(encoding="utf-8"))
    by_id={a["id"]:a for a in plan}
    subjects,ordered,sequence,stage_names,stage_members,ranges=build_study_sequence(plan)
    stage_count=len(stage_names)
    statuses=("Pendente","Em andamento","Concluído")
    class SheetEntry(db.Model):
        user_id=db.Column(db.Integer,db.ForeignKey("user.id"),primary_key=True)
        activity_id=db.Column(db.Integer,primary_key=True)
        status=db.Column(db.String(30),nullable=False,default="Pendente")
        studied_on=db.Column(db.Date)
        questions=db.Column(db.Integer)
        correct=db.Column(db.Integer)
        minutes=db.Column(db.Integer)
        notes=db.Column(db.Text)
        review_on=db.Column(db.Date)
        updated=db.Column(db.DateTime,default=now)
    from notice_transition import install as install_notice
    ActiveNotice,NoticeTopic=install_notice(bp,db,require,SheetEntry,plan,now)
    from dashboard import install as install_dashboard
    ReviewCompletion=install_dashboard(bp,db,require,SheetEntry,plan,study_today,next_review)
    @bp.get("/study-sheet")
    def study_sheet():
        u=require()
        entries={e.activity_id:e for e in SheetEntry.query.filter_by(user_id=u.id).all()}
        for e in entries.values():
            if e.studied_on:e.review_on=next_review(e.studied_on)
        db.session.commit()
        reviewed={(r.activity_id,r.due_on) for r in ReviewCompletion.query.filter_by(user_id=u.id).all()}
        first=next((a["id"] for a in ordered if not entries.get(a["id"]) or entries[a["id"]].status!="Concluído"),None)
        subject=request.args.get("subject","")
        status=request.args.get("status","")
        term=request.args.get("q","").strip().casefold()
        today=study_today()
        activity=request.args.get("activity",type=int)
        stage=request.args.get("stage",type=int)
        stage_end=request.args.get("stage_end",type=int)
        if stage is not None:stage=max(1,min(stage_count,stage))
        if stage_end is not None:stage_end=max(stage or 1,min(stage_count,stage_end))
        def stage_matches(a):
            n=sequence[a["id"]]
            if stage is not None and stage_end is None:return n==stage
            return (stage is None or n>=stage) and (stage_end is None or n<=stage_end)
        def matches(a):
            e=entries.get(a["id"])
            s=e.status if e else "Pendente"
            return stage_matches(a) and (activity is None or activity==a["id"]) and (not subject or subject==a["subject"]) and (not term or (term==str(a["id"]) if term.isdigit() else term==("id:"+str(a["id"])) if term.startswith("id:") else term in (a["title"]+" "+a["subject"]+" "+a["section"]).casefold())) and (not status or (status=="Revisões pendentes" and e and e.review_on and e.review_on<=today and (e.activity_id,e.review_on) not in reviewed) or status==s)
        active=db.session.get(ActiveNotice,u.id)
        linked=set()
        if active:
            for topic in NoticeTopic.query.filter_by(version_id=active.version_id).all():linked.update(json.loads(topic.confirmed_ids))
        official=request.args.get("official")=="1"
        rows=[a for a in ordered if matches(a) and (not official or a["id"] in linked)]
        # Keep all matching activities in the same continuous table.
        # Old page links remain valid; they no longer truncate the results.
        scroll_target=None
        if request.args.get("next")=="1" and first and any(a["id"]==first for a in rows):
            scroll_target=first
        elif request.args.get("page",1,type=int)>1 and rows:
            position=min((request.args.get("page",1,type=int)-1)*50,len(rows)-1)
            scroll_target=rows[position]["id"]
        sy=Syllabus.__table__;ro=db.metadata.tables["role"];co=db.metadata.tables["contest"]
        owned=db.session.execute(db.select(sy.c.id,sy.c.original).select_from(sy.join(ro,sy.c.role_id==ro.c.id).join(co,ro.c.contest_id==co.c.id)).where(co.c.owner_id==u.id,co.c.organ=="SEDF — preparação pré-edital")).all()
        links={}
        for iid,original in owned:
            prefix=original.split(" | ")[0]
            if prefix.startswith("Etapa ") and prefix[6:].isdigit():links[int(prefix[6:])]=iid
        total=sum(e.questions or 0 for e in entries.values())
        correct=sum(e.correct or 0 for e in entries.values() if e.questions is not None)
        scored=sum(e.questions or 0 for e in entries.values() if e.correct is not None)
        completed=sum(e.status=="Concluído" for e in entries.values())
        due=sum(bool(e.review_on and e.review_on<=today and (e.activity_id,e.review_on) not in reviewed) for e in entries.values())
        return render_template("study_sheet.html",u=u,sequence=sequence,stage_names=stage_names,stage_count=stage_count,stage_completed=sum(all(aid in entries and entries[aid].status=="Concluído" for aid in ids) for ids in stage_members.values()),ranges=ranges,activity=activity,stage=stage,stage_end=stage_end,filtered_count=len(rows),rows=rows,scroll_target=scroll_target,entries=entries,subjects=subjects,statuses=statuses,subject=subject,status=status,term=term,first=first,total=total,correct=correct,scored=scored,completed=completed,due=due,count=len(plan),today=today,links=links,active=active,official=official,linked=linked)
    @bp.post("/study-sheet/<int:aid>")
    def save_sheet(aid):
        u=require()
        if aid not in by_id:abort(404)
        data=request.get_json(silent=True)
        if not isinstance(data,dict):return jsonify(error="Dados inválidos"),400
        def number(key):
            v=data.get(key)
            if v in ("",None):return None
            if isinstance(v,bool) or not str(v).isdigit() or not 0<=int(v)<=100000:raise ValueError("Número inválido.")
            return int(v)
        def day(key):
            v=data.get(key)
            return date.fromisoformat(v) if v else None
        try:
            status=data.get("status")
            if status not in statuses:raise ValueError("Status inválido.")
            questions=number("questions");correct=number("correct");minutes=number("minutes")
            if correct is not None and (questions is None or correct>questions):raise ValueError("Acertos não podem superar questões realizadas.")
            studied=day("studied_on")
            notes=data.get("notes","")
            if not isinstance(notes,str) or len(notes)>4000:raise ValueError("Anotação inválida.")
            if status=="Concluído" and not studied:studied=study_today()
            review=next_review(studied) if studied else None
        except (ValueError,TypeError) as exc:return jsonify(error=str(exc)),400
        e=db.session.get(SheetEntry,(u.id,aid),with_for_update=True)
        current_version=e.updated.isoformat() if e and e.updated else ""
        if "version" in data and data["version"]!=current_version:
            db.session.rollback()
            return jsonify(error="Esta etapa foi alterada em outra aba ou aparelho. Copie suas alterações pendentes e recarregue a página para evitar sobrescrever os dados.",conflict=True),409
        if not e:e=SheetEntry(user_id=u.id,activity_id=aid);db.session.add(e)
        e.status=status;e.questions=questions;e.correct=correct;e.minutes=minutes;e.studied_on=studied;e.review_on=review;e.notes=notes;e.updated=now()
        try:db.session.commit()
        except IntegrityError:
            db.session.rollback();return jsonify(error="Conflito ao salvar. Tente novamente."),409
        except Exception:
            db.session.rollback();return jsonify(error="Não foi possível salvar no banco. Tente novamente."),503
        entries=SheetEntry.query.filter_by(user_id=u.id).all()
        completed=sum(x.status=="Concluído" for x in entries)
        total=sum(x.questions or 0 for x in entries)
        hits=sum(x.correct or 0 for x in entries if x.questions is not None)
        scored=sum(x.questions or 0 for x in entries if x.correct is not None)
        done={(r.activity_id,r.due_on) for r in ReviewCompletion.query.filter_by(user_id=u.id).all()}
        due=sum(bool(x.studied_on and next_review(x.studied_on)<=study_today() and (x.activity_id,next_review(x.studied_on)) not in done) for x in entries)
        finished={x.activity_id for x in entries if x.status=="Concluído"}
        first=next((a["id"] for a in ordered if a["id"] not in finished),None)
        return jsonify(ok=True,version=e.updated.isoformat(),studied_on=studied.isoformat() if studied else "",review_on=review.isoformat() if review else "",percent=round(100*correct/questions,1) if questions and correct is not None else None,metrics=dict(completed=completed,total=total,correct=hits,percent=round(100*hits/scored,1) if scored else None,due=due,first=first,first_sequence=sequence.get(first),stage_completed=sum(all(aid in finished for aid in ids) for ids in stage_members.values())))
