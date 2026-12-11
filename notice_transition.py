import json
import re
import unicodedata
import hashlib
from io import BytesIO
from flask import request, render_template, redirect, url_for, abort, flash
from pypdf import PdfReader

def normalize(value):
    return " ".join(re.findall(r"[a-z0-9]+",unicodedata.normalize("NFKD",value.casefold()).encode("ascii","ignore").decode()))

def install(bp,db,require,SheetEntry,plan,now,stage_data=None,sequence=None):
    class NoticeVersion(db.Model):
        id=db.Column(db.Integer,primary_key=True)
        user_id=db.Column(db.Integer,db.ForeignKey("user.id"),nullable=False,index=True)
        title=db.Column(db.String(200),nullable=False)
        cargo=db.Column(db.String(200),nullable=False)
        source_text=db.Column(db.Text,nullable=False)
        fingerprint=db.Column(db.String(64),nullable=False)
        created=db.Column(db.DateTime,default=now)
    class NoticeTopic(db.Model):
        id=db.Column(db.Integer,primary_key=True)
        version_id=db.Column(db.Integer,db.ForeignKey("notice_version.id"),nullable=False)
        subject=db.Column(db.String(150),nullable=False)
        topic=db.Column(db.Text,nullable=False)
        confirmed_ids=db.Column(db.Text,default="[]",nullable=False)
    class ActiveNotice(db.Model):
        user_id=db.Column(db.Integer,db.ForeignKey("user.id"),primary_key=True)
        version_id=db.Column(db.Integer,db.ForeignKey("notice_version.id"),nullable=False)
    by_id={a["id"]:a for a in plan}
    def owned(vid):
        v=db.get_or_404(NoticeVersion,vid)
        if v.user_id!=require().id:abort(404)
        return v
    @bp.route("/notice-map",methods=["GET","POST"])
    def notice_map():
        u=require()
        if request.method=="POST":
            title=request.form.get("title","").strip()
            cargo=request.form.get("cargo","").strip()
            f=request.files.get("pdf")
            if not title or not cargo or len(title)>200 or len(cargo)>200 or not f:abort(400)
            try:
                raw=f.read(10*1024*1024+1)
                if len(raw)>10*1024*1024:raise ValueError()
                reader=PdfReader(BytesIO(raw))
                if len(reader.pages)>250:raise ValueError()
                source="\n\n".join("[Página %d]\n%s"%(i+1,p.extract_text() or "") for i,p in enumerate(reader.pages))
                if len(normalize(source))<100:raise ValueError()
            except Exception:
                flash("PDF sem texto extraível ou inválido. Utilize um PDF textual de até 250 páginas.");return redirect(url_for("catalog.notice_map"))
            fingerprint=hashlib.sha256(raw).hexdigest()
            v=NoticeVersion.query.filter_by(user_id=u.id,fingerprint=fingerprint,cargo=cargo).first()
            if not v:
                v=NoticeVersion(user_id=u.id,title=title,cargo=cargo,source_text=source,fingerprint=fingerprint)
                db.session.add(v);db.session.commit()
            return redirect(url_for("catalog.notice_version",vid=v.id))
        active=db.session.get(ActiveNotice,u.id)
        return render_template("notice_map.html",versions=NoticeVersion.query.filter_by(user_id=u.id).order_by(NoticeVersion.id.desc()).all(),active=active,v=None)
    @bp.route("/notice-map/<int:vid>",methods=["GET","POST"])
    def notice_version(vid):
        v=owned(vid);u=require()
        if request.method=="POST":
            subject=request.form.get("subject","").strip();topic=request.form.get("topic","").strip()
            if not subject or len(subject)>150 or not topic or len(topic)>4000 or not normalize(topic) or normalize(topic) not in normalize(v.source_text):
                flash("Cole um trecho literal do conteúdo programático extraído.");return redirect(url_for("catalog.notice_version",vid=vid))
            if not NoticeTopic.query.filter_by(version_id=vid,subject=subject,topic=topic).first():
                db.session.add(NoticeTopic(version_id=vid,subject=subject,topic=topic));db.session.commit()
            return redirect(url_for("catalog.notice_version",vid=vid))
        if stage_data:
            summaries,_=stage_data(u.id)
            entries={aid:summaries[n] for aid,n in sequence.items()}
        else:entries={e.activity_id:e for e in SheetEntry.query.filter_by(user_id=u.id).all()}
        rows=[]
        for t in NoticeTopic.query.filter_by(version_id=vid).order_by(NoticeTopic.id).all():
            words=set(normalize(t.topic).split())-{"de","da","do","das","dos","e","a","o","em","no","na"}
            candidates=[]
            for a in plan:
                if a["type"] not in ("Aula","Exercícios Gran"):continue
                if normalize(a["subject"])!=normalize(t.subject):continue
                overlap=words & set(normalize(a["title"]).split())
                if overlap:candidates.append((len(overlap),a))
            candidates.sort(key=lambda x:(-x[0],x[1]["id"]))
            confirmed=json.loads(t.confirmed_ids)
            linked=[(by_id[i],entries.get(i)) for i in confirmed if i in by_id]
            if not linked:status="Sem vínculo confirmado"
            elif any(not e or e.status!="Concluído" for a,e in linked):status="Estudo pendente ou parcial"
            elif any(getattr(e,"scored",e.questions) and e.correct is not None and e.correct/getattr(e,"scored",e.questions)<.95 for a,e in linked):status="Reforçar"
            else:status="Estudado — validar com questões"
            rows.append(dict(t=t,candidates=[a for score,a in candidates[:20]],linked=linked,status=status,confirmed=confirmed))
        active=db.session.get(ActiveNotice,u.id)
        return render_template("notice_map.html",v=v,rows=rows,active=active,plan=plan,subjects=list(dict.fromkeys(a["subject"] for a in plan)),versions=[])
    @bp.post("/notice-map/<int:vid>/link/<int:tid>")
    def notice_link(vid,tid):
        owned(vid)
        t=db.get_or_404(NoticeTopic,tid)
        if t.version_id!=vid:abort(404)
        try:ids=list(dict.fromkeys(int(i) for i in request.form.getlist("activity")))
        except ValueError:abort(400)
        if any(i not in by_id or by_id[i]["type"] not in ("Aula","Exercícios Gran") for i in ids):abort(400)
        t.confirmed_ids=json.dumps(ids);db.session.commit()
        return redirect(url_for("catalog.notice_version",vid=vid))
    @bp.post("/notice-map/<int:vid>/activate")
    def notice_activate(vid):
        owned(vid);u=require()
        if request.form.get("confirm")!="1" or not NoticeTopic.query.filter_by(version_id=vid).first():abort(400)
        a=db.session.get(ActiveNotice,u.id)
        if not a:a=ActiveNotice(user_id=u.id,version_id=vid);db.session.add(a)
        else:a.version_id=vid
        db.session.commit();return redirect(url_for("catalog.notice_version",vid=vid))
    return ActiveNotice,NoticeTopic
