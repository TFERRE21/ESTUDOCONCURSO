import json
import bb_catalog
import federal_catalog
import seedf_integrated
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
    class StudyStageEntry(db.Model):
        user_id=db.Column(db.Integer,db.ForeignKey("user.id"),primary_key=True)
        stage=db.Column(db.Integer,primary_key=True)
        status=db.Column(db.String(30),nullable=False,default="Pendente")
        studied_on=db.Column(db.Date)
        questions=db.Column(db.Integer)
        correct=db.Column(db.Integer)
        scored=db.Column(db.Integer,nullable=False,default=0)
        minutes=db.Column(db.Integer)
        notes=db.Column(db.Text)
        review_on=db.Column(db.Date)
        updated=db.Column(db.DateTime,nullable=False,default=now)
    class Ses2026Entry(db.Model):
        reviewed=db.Column(db.Boolean,default=False)
        cargo=db.Column(db.Integer,primary_key=True)
        user_id=db.Column(db.Integer,db.ForeignKey("user.id"),primary_key=True)
        stage=db.Column(db.Integer,primary_key=True)
        status=db.Column(db.String(30),nullable=False,default="Pendente")
        studied_on=db.Column(db.Date)
        questions=db.Column(db.Integer)
        correct=db.Column(db.Integer)
        scored=db.Column(db.Integer,nullable=False,default=0)
        minutes=db.Column(db.Integer)
        notes=db.Column(db.Text)
        review_on=db.Column(db.Date)
        updated=db.Column(db.DateTime,nullable=False,default=now)
    class NationalSheetEntry(db.Model):
        # Step IDs are immutable and belong to a single identified role/version.
        # Never reuse the SEEDF or SES stage keys for newly discovered exams.
        user_id=db.Column(db.Integer,db.ForeignKey("user.id"),primary_key=True)
        step_id=db.Column(db.Integer,db.ForeignKey("national_step.id"),primary_key=True)
        reviewed=db.Column(db.Boolean,default=False)
        status=db.Column(db.String(30),nullable=False,default="Pendente")
        studied_on=db.Column(db.Date)
        questions=db.Column(db.Integer)
        correct=db.Column(db.Integer)
        scored=db.Column(db.Integer,nullable=False,default=0)
        minutes=db.Column(db.Integer)
        notes=db.Column(db.Text)
        review_on=db.Column(db.Date)
        updated=db.Column(db.DateTime,nullable=False,default=now)
    from stage_summary import summarize_stages,stage_metrics
    def stage_data(uid):
        entries={e.activity_id:e for e in SheetEntry.query.filter_by(user_id=uid).all()}
        overrides={e.stage:e for e in StudyStageEntry.query.filter_by(user_id=uid).all()}
        reviewed={(r.activity_id,r.due_on) for r in ReviewCompletion.query.filter_by(user_id=uid).all()}
        return summarize_stages(stage_members,entries,overrides,reviewed),entries
    def effective_entries(uid):
        summaries,_=stage_data(uid)
        return list(summaries.values())
    from notice_transition import install as install_notice
    ActiveNotice,NoticeTopic=install_notice(bp,db,require,SheetEntry,plan,now,stage_data=stage_data,sequence=sequence)
    from dashboard import install as install_dashboard
    ReviewCompletion=install_dashboard(bp,db,require,SheetEntry,plan,study_today,next_review,effective_entries=effective_entries,stage_names=stage_names,stage_members=stage_members)
    ses=json.loads((Path(__file__).parent/"data"/"ses_df_2026.json").read_text(encoding="utf-8"))
    cargos={int(k):v[0] for k,v in ses.items() if k!="0"}

    lessons=json.loads((Path(__file__).parent/"data"/"ses_lessons.json").read_text(encoding="utf-8"))

    class SesLessonAnswer(db.Model):
        user_id=db.Column(db.Integer,db.ForeignKey("user.id"),primary_key=True)
        cargo=db.Column(db.Integer,primary_key=True)
        stage=db.Column(db.Integer,primary_key=True)
        item=db.Column(db.Integer,primary_key=True)
        answer=db.Column(db.Text,nullable=False)
        updated=db.Column(db.DateTime,nullable=False,default=now)

    @bp.route("/study-sheet/ses/<int:cargo>/lesson/<int:n>",methods=["GET","POST"])
    def ses_lesson(cargo,n):
        u=require()
        if cargo not in cargos or (cargo!=2 and n>25) or str(n) not in lessons:
            abort(404)
        card=lessons[str(n)]
        answers=SesLessonAnswer.query.filter_by(user_id=u.id,cargo=cargo,stage=n)
        if request.method=="POST":
            data=request.get_json(silent=True)
            if not isinstance(data,dict):abort(400)
            i=data.get("item")
            value=data.get("answer")
            if type(i) is not int or i not in (0,1) or not isinstance(value,str):abort(400)
            if n==15:
                if len(value)>10000 or chr(0) in value or len(value.splitlines())>30:
                    return jsonify(error="Use até 30 linhas e 10 mil caracteres."),400
            elif value not in ("C","E","B"):abort(400)
            db.session.execute(db.select(db.metadata.tables["user"].c.id).where(db.metadata.tables["user"].c.id==u.id).with_for_update()).first()
            entry=answers.filter_by(item=i).first()
            if not entry:
                entry=SesLessonAnswer(user_id=u.id,cargo=cargo,stage=n,item=i)
                db.session.add(entry)
            entry.answer=value
            entry.updated=now()
            db.session.commit()
        return jsonify(card=card,answers={a.item:a.answer for a in answers})

    def ses_plan(cargo):
        if cargo not in cargos:abort(404)
        rows={}
        spans={}
        for key,section in (("0","Gerais · 17.2.2"),(str(cargo),"Específicos · 17.2.3")):
            for subject,items in ses[key][1]:
                start=len(rows)+1
                for title in items:
                    n=len(rows)+1
                    rows[n]=dict(id=n,title=title,subject=subject,section=section)
                spans[subject]=(start,len(rows))
        members={n:[n] for n in rows}
        def read(uid):
            overrides={e.stage:e for e in Ses2026Entry.query.filter_by(user_id=uid,cargo=cargo)}
            reviewed={(e.stage,e.review_on) for e in overrides.values() if e.reviewed}
            return summarize_stages(members,{},overrides,reviewed),{}
        return rows,{n:n for n in rows},{n:a["title"] for n,a in rows.items()},members,spans,list(spans),read

    def selector_catalog():
        choices=[
            {"id":"seedf","label":"SEEDF — Secretaria de Educação","roles":[{"id":"monitor","label":"Monitor em Gestão Educacional — preparação pré-edital","path":url_for("catalog.study_sheet")}]},
            {"id":"ses","label":"SES-DF — Secretaria de Saúde","roles":[{"id":str(code),"label":f"Cargo {code:02d} — {name}","path":url_for("catalog.ses_sheet",cargo=code)} for code,name in sorted(cargos.items())]}
        ]
        exams=db.metadata.tables.get("national_exam")
        roles=db.metadata.tables.get("national_role")
        if exams is not None and roles is not None:
            # The already-versioned SES plan keeps its original routes/progress.
            # Only independent motor notices appear as additional competitions.
            records=db.session.execute(db.select(exams.c.id,exams.c.lead_id,exams.c.key,exams.c.title,exams.c.board,exams.c.state,roles.c.id.label("rid"),roles.c.name)
                .select_from(exams.outerjoin(roles,db.and_(roles.c.exam_id==exams.c.id,roles.c.ses_code.is_(None))))
                .where(db.or_(exams.c.lead_id.isnot(None),exams.c.key==bb_catalog.KEY,exams.c.key.in_(federal_catalog.BY_KEY),exams.c.key==seedf_integrated.KEY)).order_by(exams.c.title,exams.c.id,roles.c.name,roles.c.id)).mappings().all()
            grouped={}
            for row in records:
                if row["key"]==seedf_integrated.KEY:
                    if row["rid"] is not None:
                        choices[0]["roles"].insert(0,{"id":str(row["rid"]),"label":row["name"],"path":url_for("catalog.national_sheet",rid=row["rid"])})
                    continue
                archived=row["state"] in ("encerrado","substituído")
                bb=row["key"]==bb_catalog.KEY
                fed=federal_catalog.BY_KEY.get(row["key"])
                grouping=("federal",fed["group"]) if fed else ("bb",row["id"]) if bb else ("archive",row["id"]) if archived else ("lead",row["lead_id"])
                if grouping not in grouped:
                    label=federal_catalog.GROUPS[fed["group"]] if fed else "Banco do Brasil — preparação pré-edital" if bb else row["title"]+" · "+row["board"]+(" · "+row["state"] if archived else "")
                    grouped[grouping]={"id":f"national:{row['id']}","label":label,"roles":[]}
                if row["rid"] is not None:
                    grouped[grouping]["roles"].append({"id":str(row["rid"]),"label":row["name"],"path":url_for("catalog.national_sheet",rid=row["rid"])})
            choices.extend(grouped.values())
        return choices

    @bp.get("/study-sheet/select")
    def select_study_sheet():
        require()
        contest_id=request.args.get("contest","")
        role_id=request.args.get("role","")
        for contest in selector_catalog():
            if contest["id"]==contest_id:
                for candidate in contest["roles"]:
                    if candidate["id"]==role_id:return redirect(candidate["path"])
                break
        abort(400)

    def national_plan(rid):
        roles=db.metadata.tables["national_role"];exams=db.metadata.tables["national_exam"]
        steps=db.metadata.tables["national_step"];materials=db.metadata.tables["national_material"]
        info=db.session.execute(db.select(roles.c.id.label("rid"),roles.c.name,roles.c.ses_code,exams.c.id.label("exam_id"),
            exams.c.title.label("exam_title"),exams.c.key.label("exam_key"),exams.c.board,exams.c.state,exams.c.url,exams.c.official_pdf)
            .select_from(roles.join(exams,roles.c.exam_id==exams.c.id)).where(roles.c.id==rid)).mappings().first()
        if not info:abort(404)
        dbrows=db.session.execute(db.select(steps.c.id.label("step_id"),steps.c.ordinal,steps.c.section,materials.c.subject,materials.c.scope,materials.c.state)
            .select_from(steps.join(materials,steps.c.material_id==materials.c.id)).where(steps.c.role_id==rid).order_by(steps.c.ordinal)).mappings().all()
        rows={r["ordinal"]:dict(id=r["ordinal"],title=r["scope"],subject=r["subject"],section=r["section"],material_state=r["state"],step_id=r["step_id"]) for r in dbrows}
        integrated=info["exam_key"]==seedf_integrated.KEY
        if integrated:
            for n,r in rows.items():
                source=seedf_integrated.ROWS[n-1]
                r["ref"]=source["ref"]
                r["legacy_links"]=[dict(stage=i,title=stage_names[i],activity=stage_members[i][0]) for i in source["legacy"] if i in stage_members]
        members={n:[n] for n in rows}
        spans={}
        for n,r in rows.items():
            first=spans.get(r["subject"],(n,n))[0]
            spans[r["subject"]]=(first,n)
        by_step={r["step_id"]:n for n,r in rows.items()}
        def read(uid):
            user_entries=NationalSheetEntry.query.filter(NationalSheetEntry.user_id==uid,NationalSheetEntry.step_id.in_(list(by_step))).all() if by_step else []
            overrides={by_step[e.step_id]:e for e in user_entries}
            reviewed={(n,e.review_on) for n,e in overrides.items() if e.reviewed}
            result=summarize_stages(members,{},overrides,reviewed)
            if integrated:
                old,_=stage_data(uid)
                for n in result:
                    result[n]=seedf_integrated.inherit(result[n],seedf_integrated.ROWS[n-1],old)
            return result,{}
        info=dict(info)
        info["integrated"]=seedf_integrated.metadata() if integrated else None
        if info["exam_key"]==bb_catalog.KEY and info["name"] in bb_catalog.ROLES:
            info["bb"]=bb_catalog.metadata(info["name"])
        info["federal"]=federal_catalog.metadata(info["exam_key"],info["name"])
        return info,rows,{n:n for n in rows},{n:r["title"] for n,r in rows.items()},members,spans,list(spans),read

    @bp.get("/study-sheet/national/<int:rid>")
    def national_sheet(rid):
        u=require()
        info,*plan=national_plan(rid)
        if info["ses_code"]:return redirect(url_for("catalog.ses_sheet",cargo=info["ses_code"]))
        return render_sheet(u,0,*plan,national=info)

    @bp.get("/study-sheet/ses/<int:cargo>")
    def ses_sheet(cargo):
        return render_sheet(require(),cargo,*ses_plan(cargo))

    @bp.get("/study-sheet")
    def study_sheet_home():
        u=require()
        # Historical links to an exact SEEDF filter keep working. The menu
        # itself opens the chooser without loading any user's study results.
        legacy={k:request.args[k] for k in ("subject","stage","stage_end","status","q","activity","official","next","page") if k in request.args}
        if legacy:return redirect(url_for("catalog.study_sheet",**legacy))
        return render_template("study_sheet.html",u=u,selection_only=True,cargo=0,national=None,selector_catalog=selector_catalog(),selected_contest="",selected_role="")

    @bp.get("/study-sheet/seedf")
    def study_sheet():
        return render_sheet(require(),0,by_id,sequence,stage_names,stage_members,ranges,subjects,stage_data)

    def render_sheet(u,cargo,by_id,sequence,stage_names,stage_members,ranges,subjects,stage_data,national=None):
        stage_count=len(stage_names)
        summaries,legacy=stage_data(u.id)
        today=study_today()
        metrics=stage_metrics(summaries,today)
        first=metrics["first"]
        subject=request.args.get("subject","")
        status=request.args.get("status","")
        term=request.args.get("q","").strip().casefold()
        activity=request.args.get("activity",type=int)
        stage=request.args.get("stage",type=int)
        stage_end=request.args.get("stage_end",type=int)
        if stage is not None:stage=max(1,min(stage_count,stage)) if stage_count else None
        if stage_end is not None:stage_end=max(stage or 1,min(stage_count,stage_end)) if stage_count else None
        active=None if cargo or national else db.session.get(ActiveNotice,u.id)
        linked=set()
        if active:
            for topic in NoticeTopic.query.filter_by(version_id=active.version_id).all():linked.update(json.loads(topic.confirmed_ids))
        official=not cargo and not national and request.args.get("official")=="1"
        def matches(n,ids):
            s=summaries[n];a=by_id[ids[0]]
            if stage is not None and stage_end is None and n!=stage:return False
            if stage is not None and n<stage or stage_end is not None and n>stage_end:return False
            if activity is not None and activity not in ids:return False
            if subject and subject!=a["subject"]:return False
            if official and not any(i in linked for i in ids):return False
            if term:
                if term.startswith("id:") or term.isdigit():
                    if not any(term in (str(i),"id:"+str(i)) for i in ids):return False
                elif not any(term in (by_id[i]["title"]+" "+a["subject"]+" "+by_id[i]["section"]+" "+stage_names[n]).casefold() for i in ids):return False
            if status=="Revisões pendentes":return bool(s.review_on and s.review_on<=today and not s.review_done)
            return not status or status==s.status
        rows=[dict(by_id[ids[0]],title=stage_names[n],minutes=sum(by_id[i].get("minutes") or 0 for i in ids)) for n,ids in stage_members.items() if matches(n,ids)]
        entries={s.activity_id:s for s in summaries.values()}
        scroll_target=first if request.args.get("next")=="1" else (stage_members[sequence[activity]][0] if activity in sequence else None)
        if not scroll_target and request.args.get("page",1,type=int)>1 and rows:
            scroll_target=rows[min((request.args.get("page",1,type=int)-1)*50,len(rows)-1)]["id"]
        sy=Syllabus.__table__;ro=db.metadata.tables["role"];co=db.metadata.tables["contest"]
        owned=[] if cargo or national else db.session.execute(db.select(sy.c.id,sy.c.original).select_from(sy.join(ro,sy.c.role_id==ro.c.id).join(co,ro.c.contest_id==co.c.id)).where(co.c.owner_id==u.id,co.c.organ=="SEDF — preparação pré-edital")).all()
        links={}
        for iid,original in owned:
            prefix=original.split(" | ")[0]
            if prefix.startswith("Etapa ") and prefix[6:].isdigit():links[int(prefix[6:])]=iid
        history={n:[dict(activity=by_id[i],entry=legacy[i]) for i in ids if i in legacy] for n,ids in stage_members.items()}
        choices=selector_catalog()
        selected_contest=next((c["id"] for c in choices if c["id"].startswith("national:") and any(r["id"]==str(national["rid"]) for r in c["roles"])),f"national:{national['exam_id']}") if national else ("ses" if cargo else "seedf")
        if national and national.get("integrated"):selected_contest="seedf"
        selected_role=str(national["rid"]) if national else (str(cargo) if cargo else "monitor")
        stage_choices=[dict(number=n,subject=by_id[ids[0]]["subject"],title=stage_names[n]) for n,ids in stage_members.items()]
        return render_template("study_sheet.html",cargo=cargo,cargos=cargos,national=national,selector_catalog=choices,selected_contest=selected_contest,selected_role=selected_role,stage_choices=stage_choices,sheet_path=request.path,u=u,sequence=sequence,stage_names=stage_names,stage_count=stage_count,stage_completed=metrics["completed"],ranges=ranges,activity=activity,stage=stage,stage_end=stage_end,filtered_count=len(rows),rows=rows,scroll_target=scroll_target,entries=entries,subjects=subjects,statuses=statuses,subject=subject,status=status,term=term,first=first,total=metrics["total"],correct=metrics["correct"],scored=metrics["scored"],completed=metrics["completed"],due=metrics["due"],count=stage_count,today=today,links=links,active=active,official=official,linked=linked,history=history,stage_members=stage_members)
    @bp.post("/study-sheet/<int:aid>")
    def save_sheet(aid):
        require()
        return jsonify(error="A planilha foi consolidada por etapa. Recarregue a página para salvar sem alterar o histórico.",conflict=True),409

    @bp.post("/study-sheet/stage/<int:n>")
    @bp.post("/study-sheet/seedf/stage/<int:n>")
    @bp.post("/study-sheet/ses/<int:cargo>/stage/<int:n>")
    @bp.post("/study-sheet/national/<int:rid>/stage/<int:n>")
    def save_stage(n,cargo=0,rid=None):
        u=require()
        if request.view_args.get("cargo")==0:abort(404)
        members,read=stage_members,stage_data
        step_id=None
        if cargo:
            _,_,_,members,_,_,read=ses_plan(cargo)
        elif rid is not None:
            info,rows,_,_,members,_,_,read=national_plan(rid)
            if info["ses_code"]:abort(404)
            if n in rows:step_id=rows[n]["step_id"]
        if n not in members:abort(404)
        data=request.get_json(silent=True)
        if not isinstance(data,dict):return jsonify(error="Dados inválidos"),400
        def number(key):
            v=data.get(key)
            if v in ("",None):return None
            if isinstance(v,bool) or not str(v).isdigit() or not 0<=int(v)<=100000000:raise ValueError("Número inválido.")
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
            if not isinstance(notes,str) or len(notes)>2000000 or chr(0) in notes:raise ValueError("Anotação inválida.")
            if status=="Concluído" and not studied:studied=study_today()
            review=next_review(studied) if studied else None
        except (ValueError,TypeError) as exc:return jsonify(error=str(exc)),400
        # Serialize edits per user; original rows remain untouched.
        user_table=db.metadata.tables["user"]
        db.session.execute(db.select(user_table.c.id).where(user_table.c.id==u.id).with_for_update()).first()
        summaries,_=read(u.id)
        prior=summaries[n]
        if data.get("version")!=prior.version:
            db.session.rollback()
            return jsonify(error="Esta etapa foi alterada em outra aba. Copie seu texto e recarregue.",conflict=True),409
        model=NationalSheetEntry if rid is not None else (Ses2026Entry if cargo else StudyStageEntry)
        key=dict(user_id=u.id,step_id=step_id) if rid is not None else dict(user_id=u.id,stage=n)
        if cargo:key["cargo"]=cargo
        e=db.session.get(model,key,with_for_update=True)
        if not e:e=model(**key);db.session.add(e)
        scored=prior.scored if questions==prior.questions and correct==prior.correct else (questions or 0 if correct is not None else 0)
        if cargo or rid is not None:
            e.reviewed=bool(review and data.get("reviewed") is True)
        e.status=status;e.questions=questions;e.correct=correct;e.scored=scored;e.minutes=minutes;e.studied_on=studied;e.review_on=review;e.notes=notes;e.updated=now()
        try:db.session.commit()
        except IntegrityError:
            db.session.rollback();return jsonify(error="Conflito ao salvar. Tente novamente."),409
        except Exception:
            db.session.rollback();return jsonify(error="Não foi possível salvar no banco. Tente novamente."),503
        summaries,_=read(u.id)
        metrics=stage_metrics(summaries,study_today())
        return jsonify(ok=True,version=summaries[n].version,studied_on=studied.isoformat() if studied else "",review_on=review.isoformat() if review else "",percent=round(100*correct/scored,1) if scored and correct is not None else None,metrics=metrics)
