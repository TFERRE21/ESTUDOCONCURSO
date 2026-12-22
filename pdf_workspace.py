import json
from io import BytesIO
from flask import Blueprint, request, render_template, redirect, url_for, abort, send_file, jsonify, flash
from pypdf import PdfReader, PdfWriter
from pypdf.annotations import FreeText, Rectangle, Highlight
from pypdf.generic import ArrayObject, FloatObject
import math
import os
import pdf_catalog
from pathlib import Path
from study_sheet import build_study_sequence
from sqlalchemy.orm import defer
import pdf_video_search
import nutrition_library
from sqlalchemy.exc import IntegrityError

def install(app,db,require,now):
    bp=Blueprint("pdf_workspace",__name__)
    class StudyPDF(db.Model):
        id=db.Column(db.Integer,primary_key=True)
        user_id=db.Column(db.Integer,db.ForeignKey("user.id"),nullable=False,index=True)
        title=db.Column(db.String(200),nullable=False)
        data=db.Column(db.LargeBinary,nullable=False)
        pages=db.Column(db.Integer,nullable=False)
        created=db.Column(db.DateTime,default=now)
    plan=json.loads((Path(__file__).parent/"data"/"sedf_plan.json").read_text(encoding="utf-8"))
    activities={a["id"]:a for a in plan}
    subjects,ordered,sequence,stage_names,stage_members,ranges=build_study_sequence(plan)
    stage_options=[{"number":n,"label":stage_names[n],"subject":activities[ids[0]]["subject"],"anchor":ids[0]} for n,ids in stage_members.items()]
    def selected_stage(values):
        subject=values.get("subject","")
        raw=values.get("stage","")
        if subject and subject not in subjects:abort(400)
        if raw:
            n=values.get("stage",type=int)
            if n not in stage_members:abort(400)
            anchor=stage_members[n][0]
            if subject and subject!=activities[anchor]["subject"]:abort(400)
            return activities[anchor]["subject"],n,anchor
        return subject,None,None
    def link_stage(link):
        return sequence.get(link.activity_id) if link else None
    class PDFStudyLink(db.Model):
        pdf_id=db.Column(db.Integer,db.ForeignKey("study_pdf.id"),primary_key=True)
        subject=db.Column(db.String(200),nullable=False,index=True)
        activity_id=db.Column(db.Integer,index=True)
    class PDFSesLink(db.Model):
        # Separate key space: an SES cargo/stage can never collide with SEEDF activities.
        pdf_id=db.Column(db.Integer,db.ForeignKey("study_pdf.id"),primary_key=True)
        user_id=db.Column(db.Integer,db.ForeignKey("user.id"),nullable=False,index=True)
        cargo=db.Column(db.Integer,nullable=False)
        stage=db.Column(db.Integer,nullable=False)
        __table_args__=(db.UniqueConstraint("user_id","cargo","stage",name="uq_pdf_ses_user_cargo_stage"),)
    class PDFRoleLink(db.Model):
        # Personal SES uploads, separate from the bundled stage copy.
        pdf_id=db.Column(db.Integer,db.ForeignKey("study_pdf.id"),primary_key=True)
        cargo=db.Column(db.Integer,nullable=False,index=True)
        stage=db.Column(db.Integer,nullable=False,index=True)

    class PublishedStudyPDF(db.Model):
        id=db.Column(db.Integer,primary_key=True)
        publisher_id=db.Column(db.Integer,db.ForeignKey("user.id"),nullable=False,index=True)
        source_pdf_id=db.Column(db.Integer,db.ForeignKey("study_pdf.id"),nullable=False,unique=True)
        title=db.Column(db.String(200),nullable=False)
        data=db.Column(db.LargeBinary,nullable=False)
        pages=db.Column(db.Integer,nullable=False)
        contest=db.Column(db.String(20),nullable=False,index=True)
        cargo=db.Column(db.Integer,nullable=False,index=True)
        stage=db.Column(db.Integer,nullable=False,index=True)
        subject=db.Column(db.String(200),nullable=False)
        published_at=db.Column(db.DateTime,nullable=False,default=now)
        active=db.Column(db.Boolean,nullable=False,default=True)

    class PublishedStudyCopy(db.Model):
        user_id=db.Column(db.Integer,db.ForeignKey("user.id"),primary_key=True)
        material_id=db.Column(db.Integer,db.ForeignKey("published_study_pdf.id"),primary_key=True)
        pdf_id=db.Column(db.Integer,db.ForeignKey("study_pdf.id"),nullable=False,unique=True)

    class PDFMarkup(db.Model):
        pdf_id=db.Column(db.Integer,db.ForeignKey("study_pdf.id"),primary_key=True)
        page=db.Column(db.Integer,primary_key=True)
        content=db.Column(db.Text,nullable=False,default="[]")
    class PDFPageNote(db.Model):
        pdf_id=db.Column(db.Integer,db.ForeignKey("study_pdf.id"),primary_key=True)
        page=db.Column(db.Integer,primary_key=True)
        text=db.Column(db.Text,nullable=False,default="")
        version=db.Column(db.Integer,nullable=False,default=0)
        updated_at=db.Column(db.DateTime,nullable=False,default=now)
    class PDFPageNoteStyle(db.Model):
        pdf_id=db.Column(db.Integer,db.ForeignKey("study_pdf.id"),primary_key=True)
        page=db.Column(db.Integer,primary_key=True)
        content=db.Column(db.Text,nullable=False)

    class PDFTrash(db.Model):
        pdf_id=db.Column(db.Integer,db.ForeignKey("study_pdf.id"),primary_key=True)
        deleted_at=db.Column(db.DateTime,nullable=False,default=now)
    from national_motor import install as install_national_motor
    motor=install_national_motor(app,db,require,now,StudyPDF,PDFTrash)
    app.extensions["national_motor"]=motor
    def owned(pid):
        u=require();d=db.get_or_404(StudyPDF,pid)
        if d.user_id!=u.id or db.session.get(PDFTrash,pid):abort(404)
        return d
    def administrator(u):
        # Fail closed. Never grant publication rights just for being the first registered user.
        admin=(os.getenv("PDF_LIBRARY_ADMIN_EMAIL") or os.getenv("ESTUDOCONCURSO_OWNER_EMAIL") or "").strip().casefold()
        return bool(admin and u.email.casefold()==admin)
    def lock_owner(u):
        db.session.execute(db.select(db.metadata.tables["user"].c.id).where(db.metadata.tables["user"].c.id==u.id).with_for_update()).first()
    def shared_rows(u,contest,cargo,subject="",stage=None):
        query=PublishedStudyPDF.query.filter_by(active=True,contest=contest,cargo=cargo)
        if subject:query=query.filter_by(subject=subject)
        if stage is not None:query=query.filter_by(stage=stage)
        rows=query.options(defer(PublishedStudyPDF.data)).order_by(PublishedStudyPDF.stage,PublishedStudyPDF.id).all()
        copies={x.material_id:x.pdf_id for x in PublishedStudyCopy.query.filter_by(user_id=u.id).all()}
        removed={n for n, in db.session.execute(db.select(PDFTrash.pdf_id).where(PDFTrash.pdf_id.in_(list(copies.values())))).all()} if copies else set()
        return rows,copies,removed
    def active_shared_copies():
        return db.select(PublishedStudyCopy.pdf_id).join(PublishedStudyPDF,PublishedStudyPDF.id==PublishedStudyCopy.material_id).where(PublishedStudyPDF.active.is_(True))
    def material_back(pid):
        motor_back=motor["link_for_pdf"](pid)
        if motor_back:return motor_back
        ses_link=db.session.get(PDFSesLink,pid)
        role_link=db.session.get(PDFRoleLink,pid)
        if ses_link:return url_for("pdf_workspace.nutrition_collection",stage=ses_link.stage)
        if role_link:return url_for("pdf_workspace.ses_cargo",cargo=role_link.cargo,stage=role_link.stage)
        return url_for("pdf_workspace.library")
    def shared_location(d):
        role_link=db.session.get(PDFRoleLink,d.id)
        if role_link:
            row=pdf_catalog.ses_stages(role_link.cargo).get(role_link.stage)
            if row:return pdf_catalog.shared_copy_location("ses",role_link.cargo,role_link.stage,row["subject"])
        l=db.session.get(PDFStudyLink,d.id)
        if l and l.activity_id in sequence:
            n=sequence[l.activity_id]
            return pdf_catalog.shared_copy_location("seedf",0,n,activities[stage_members[n][0]]["subject"])
        raise ValueError("Vincule a apostila a uma etapa antes de publicá-la.")

    @bp.post("/pdfs/<int:pid>/publish")
    def publish_pdf(pid):
        u=require()
        if not administrator(u):abort(403)
        if request.form.get("authorized")!="1":abort(400)
        lock_owner(u)
        d=owned(pid)
        if motor["link_for_pdf"](pid) or db.session.get(PDFSesLink,pid) or PublishedStudyCopy.query.filter_by(pdf_id=pid).first():abort(400)
        if PublishedStudyPDF.query.filter_by(source_pdf_id=pid).first():abort(409)
        try:
            location=shared_location(d)
            raw,pages=pdf_catalog.clean_pdf(d.data)
        except (ValueError,KeyError) as exc:
            flash(str(exc));return redirect(material_back(pid))
        except Exception:
            app.logger.exception("Não foi possível preparar o PDF compartilhado")
            flash("Não foi possível preparar um original limpo.");return redirect(material_back(pid))
        material=PublishedStudyPDF(publisher_id=u.id,source_pdf_id=d.id,title=d.title,data=raw,pages=pages,**location)
        db.session.add(material);db.session.flush()
        # The author retains the existing personal document, including all private notes.
        db.session.add(PublishedStudyCopy(user_id=u.id,material_id=material.id,pdf_id=d.id))
        db.session.commit()
        flash("Apostila publicada para todas as contas. Suas marcações continuam privadas.")
        return redirect(material_back(pid))

    @bp.post("/pdfs/shared/<int:mid>/open")
    def open_shared(mid):
        u=require();lock_owner(u)
        material=db.session.get(PublishedStudyPDF,mid)
        if not material or not material.active:abort(404)
        copy=db.session.get(PublishedStudyCopy,(u.id,mid))
        if copy:
            if db.session.get(PDFTrash,copy.pdf_id):
                flash("Restaure sua cópia para recuperar as anotações.")
                return redirect(material_back(copy.pdf_id))
            return redirect(url_for("pdf_workspace.editor",pid=copy.pdf_id))
        d=StudyPDF(user_id=u.id,title=material.title,data=material.data,pages=material.pages)
        try:
            db.session.add(d);db.session.flush()
            if material.contest=="seedf":
                if material.stage not in stage_members:raise ValueError("Etapa não encontrada.")
                db.session.add(PDFStudyLink(pdf_id=d.id,subject=material.subject,activity_id=stage_members[material.stage][0]))
            else:
                pdf_catalog.ses_stages(material.cargo)[material.stage]
                db.session.add(PDFRoleLink(pdf_id=d.id,cargo=material.cargo,stage=material.stage))
            db.session.add(PublishedStudyCopy(user_id=u.id,material_id=mid,pdf_id=d.id))
            db.session.commit()
            pid=d.id
        except IntegrityError:
            db.session.rollback()
            copy=db.session.get(PublishedStudyCopy,(u.id,mid))
            if not copy:raise
            pid=copy.pdf_id
        return redirect(url_for("pdf_workspace.editor",pid=pid))

    @bp.post("/pdfs/shared/<int:mid>/unpublish")
    def unpublish_pdf(mid):
        u=require()
        if not administrator(u):abort(403)
        material=db.session.get(PublishedStudyPDF,mid)
        if not material or material.publisher_id!=u.id:abort(404)
        material.active=False
        db.session.commit()
        flash("Apostila retirada da coleção compartilhada. Cópias pessoais já abertas continuam intactas.")
        return redirect(material_back(material.source_pdf_id))

    @bp.route("/pdfs",methods=["GET","POST"])
    def pdf_home():
        u=require()
        # Compatibility with old bookmarked stage URLs and forms.
        if request.method=="POST" or any(k in request.args for k in ("subject","stage","view","activity")):
            return library()
        shared=PublishedStudyPDF.query.filter_by(active=True)
        return render_template("pdf_portal.html",page="contests",bb_contest=motor["bb_card"](),federal_contests=motor["federal_cards"](),national_contests=motor["catalog_groups"](),pending_contests=motor["pending_for_catalog"](),ses_count=48+shared.filter_by(contest="ses").count(),
                               seedf_count=shared.filter_by(contest="seedf").count(),
                               personal_count=StudyPDF.query.filter_by(user_id=u.id).filter(~StudyPDF.id.in_(db.select(PDFTrash.pdf_id)),
                                    ~StudyPDF.id.in_(db.select(PDFSesLink.pdf_id)),~StudyPDF.id.in_(db.select(PDFRoleLink.pdf_id)),
                                    ~StudyPDF.id.in_(active_shared_copies()),~StudyPDF.id.in_(motor["personal_pdf_ids"]())).count())

    @bp.get("/pdfs/seedf")
    def seedf_contest():
        require()
        return render_template("pdf_portal.html",page="seedf",integrated=motor["seedf_integrated_card"](),seedf_count=PublishedStudyPDF.query.filter_by(active=True,contest="seedf").count())

    @bp.get("/pdfs/ses")
    def ses_contest():
        require()
        counts={cargo:n for cargo,n in db.session.execute(db.select(PublishedStudyPDF.cargo,db.func.count(PublishedStudyPDF.id)).where(PublishedStudyPDF.active.is_(True),PublishedStudyPDF.contest=="ses").group_by(PublishedStudyPDF.cargo))}
        roles=pdf_catalog.ses_roles()
        motor_counts=motor["ses_counts"]()
        for role in roles:role["available"]=counts.get(role["id"],0)+(48 if role["id"]==20 else motor_counts.get(role["id"],0))
        return render_template("pdf_portal.html",page="ses",roles=roles)

    @bp.route("/pdfs/ses/<int:cargo>",methods=["GET","POST"])
    def ses_cargo(cargo):
        u=require()
        try:rows=pdf_catalog.ses_stages(cargo)
        except KeyError:abort(404)
        if request.method=="GET" and cargo==20:
            return nutrition_collection()
        if request.method=="POST":
            n=request.form.get("stage",type=int)
            if n not in rows:abort(400)
            f=request.files.get("pdf")
            if not f:abort(400)
            raw=f.read(9*1024*1024+1)
            try:reader=pdf_catalog.validate_pdf(raw)
            except Exception:
                flash("PDF inválido, protegido ou acima de 9 MB / 250 páginas.")
                return redirect(url_for("pdf_workspace.ses_cargo",cargo=cargo,stage=n))
            d=StudyPDF(user_id=u.id,title=(request.form.get("title","").strip() or f.filename or "Material")[:200],data=raw,pages=len(reader.pages))
            db.session.add(d);db.session.flush()
            db.session.add(PDFRoleLink(pdf_id=d.id,cargo=cargo,stage=n));db.session.commit()
            return redirect(url_for("pdf_workspace.editor",pid=d.id))
        return render_ses_collection(u,cargo,rows)

    def render_ses_collection(u,cargo,rows):
        subject=request.args.get("subject","")
        stage=request.args.get("stage",type=int)
        subjects=list(dict.fromkeys(r["subject"] for r in rows.values()))
        if subject and subject not in subjects:abort(404)
        if request.args.get("stage") and stage not in rows:abort(404)
        entries=[r for n,r in rows.items() if (not subject or r["subject"]==subject) and (stage is None or stage==n)]
        saved={l.stage:l.pdf_id for l in PDFSesLink.query.filter_by(user_id=u.id,cargo=cargo).all()}
        trashed={v for v, in db.session.execute(db.select(PDFTrash.pdf_id).where(PDFTrash.pdf_id.in_(list(saved.values())))).all()} if saved else set()
        shared,copies,removed=shared_rows(u,"ses",cargo,subject,stage)
        personal=db.session.execute(db.select(StudyPDF.id,StudyPDF.title,StudyPDF.pages,PDFRoleLink.stage).join(PDFRoleLink,PDFRoleLink.pdf_id==StudyPDF.id).where(StudyPDF.user_id==u.id,PDFRoleLink.cargo==cargo,
            ~StudyPDF.id.in_(db.select(PDFTrash.pdf_id)),~StudyPDF.id.in_(active_shared_copies()))).all()
        personal_trash=db.session.execute(db.select(StudyPDF.id,StudyPDF.title,PDFRoleLink.stage).join(PDFRoleLink,PDFRoleLink.pdf_id==StudyPDF.id).join(PDFTrash,PDFTrash.pdf_id==StudyPDF.id).where(StudyPDF.user_id==u.id,PDFRoleLink.cargo==cargo,
            ~StudyPDF.id.in_(active_shared_copies()))).all()
        return render_template("nutrition_library.html",rows=entries,all_rows=list(rows.values()),subjects=subjects,subject=subject,stage=stage,saved=saved,trashed=trashed,total=len(rows),
            cargo=cargo,cargo_name=pdf_catalog.ses_plan()[str(cargo)][0],bundled=cargo==20,shared=shared,copies=copies,removed=removed,personal=personal,personal_trash=personal_trash,engine_rows=motor["ses_rows"](cargo,u) if cargo!=20 else {},
            can_publish=administrator(u),user_id=u.id,used_copy_ids={v for v, in db.session.execute(db.select(PublishedStudyCopy.pdf_id).where(PublishedStudyCopy.user_id==u.id)).all()})

    @bp.post("/pdfs/<int:pid>/delete")
    def delete_pdf(pid):
        u=require()
        d=db.session.get(StudyPDF,pid,with_for_update=True)
        if not d or d.user_id!=u.id:abort(404)
        if not db.session.get(PDFTrash,pid):
            db.session.add(PDFTrash(pdf_id=pid,deleted_at=now()))
            db.session.commit()
        flash("Apostila movida para a lixeira. Você pode restaurá-la com todas as anotações.")
        return redirect(material_back(pid))
    @bp.post("/pdfs/<int:pid>/restore")
    def restore_pdf(pid):
        u=require()
        d=db.session.get(StudyPDF,pid,with_for_update=True)
        if not d or d.user_id!=u.id:abort(404)
        deleted=db.session.get(PDFTrash,pid)
        if deleted:
            db.session.delete(deleted)
            db.session.commit()
        flash("Apostila restaurada com seus vínculos e anotações.")
        return redirect(material_back(pid))

    @bp.get("/pdfs/ses/20")
    def nutrition_collection():
        return render_ses_collection(require(),20,nutrition_library.catalog())

    @bp.post("/pdfs/ses/20/<int:n>/open")
    def nutrition_open(n):
        u=require()
        rows=nutrition_library.catalog()
        if n not in rows:abort(404)
        # Serialize creation per owner on PostgreSQL. Unique key also protects retries.
        db.session.execute(db.select(db.metadata.tables["user"].c.id).where(db.metadata.tables["user"].c.id==u.id).with_for_update()).first()
        link=PDFSesLink.query.filter_by(user_id=u.id,cargo=20,stage=n).first()
        if link:
            if db.session.get(PDFTrash,link.pdf_id):
                flash("Esta apostila está na lixeira. Restaure-a para manter suas anotações.")
                return redirect(url_for("pdf_workspace.nutrition_collection",stage=n))
            return redirect(url_for("pdf_workspace.editor",pid=link.pdf_id))
        try:
            raw=nutrition_library.pdf_for(n)
            pages=len(PdfReader(BytesIO(raw)).pages)
            row=rows[n]
            d=StudyPDF(user_id=u.id,title=f"SES-DF • Nutricionista • Etapa {n:02d} — {row['title']}",data=raw,pages=pages)
            db.session.add(d);db.session.flush()
            db.session.add(PDFSesLink(pdf_id=d.id,user_id=u.id,cargo=20,stage=n))
            db.session.commit()
            pid=d.id
        except IntegrityError:
            db.session.rollback()
            link=PDFSesLink.query.filter_by(user_id=u.id,cargo=20,stage=n).first()
            if not link:raise
            pid=link.pdf_id
        return redirect(url_for("pdf_workspace.editor",pid=pid))

    @bp.route("/pdfs/seedf/estudos",methods=["GET","POST"])
    def library():
        u=require()
        subject,stage,anchor=selected_stage(request.values)
        aid=request.values.get("activity",type=int)
        readonly=request.args.get("view")=="1" or aid is not None
        if aid is not None:
            if aid not in activities:abort(404)
            subject=activities[aid]["subject"];stage=sequence[aid];anchor=stage_members[stage][0]
        if request.method=="POST":
            if readonly or not subject or stage is None:
                flash("Anexe o PDF pela biblioteca, selecionando a disciplina e a etapa.")
                return redirect(url_for("pdf_workspace.library",subject=subject,stage=stage))
            f=request.files.get("pdf")
            if not f:abort(400)
            raw=f.read(9*1024*1024+1)
            try:
                if len(raw)>9*1024*1024 or not raw.startswith(b"%PDF"):raise ValueError()
                reader=PdfReader(BytesIO(raw))
                if reader.is_encrypted or not 1<=len(reader.pages)<=250:raise ValueError()
            except Exception:
                flash("PDF inválido, protegido ou acima de 9 MB / 250 páginas.")
                return redirect(url_for("pdf_workspace.library",subject=subject,stage=stage))
            title=(request.form.get("title","").strip() or f.filename or "Material")[:200]
            d=StudyPDF(user_id=u.id,title=title,data=raw,pages=len(reader.pages));db.session.add(d);db.session.flush()
            db.session.add(PDFStudyLink(pdf_id=d.id,subject=subject,activity_id=anchor))
            db.session.commit()
            return redirect(url_for("pdf_workspace.editor",pid=d.id))
        query=StudyPDF.query.filter_by(user_id=u.id).filter(~StudyPDF.id.in_(db.select(PDFTrash.pdf_id)),~StudyPDF.id.in_(db.select(PDFSesLink.pdf_id)),~StudyPDF.id.in_(db.select(PDFRoleLink.pdf_id)),~StudyPDF.id.in_(active_shared_copies()),~StudyPDF.id.in_(motor["personal_pdf_ids"]()))
        if subject:
            query=query.join(PDFStudyLink,PDFStudyLink.pdf_id==StudyPDF.id).filter(PDFStudyLink.subject==subject)
            if stage is not None:query=query.filter(db.or_(PDFStudyLink.activity_id.in_(stage_members[stage]),PDFStudyLink.activity_id.is_(None)))
        docs=query.options(defer(StudyPDF.data)).order_by(StudyPDF.id.desc()).all()
        links={l.pdf_id:l for l in PDFStudyLink.query.join(StudyPDF,StudyPDF.id==PDFStudyLink.pdf_id).filter(StudyPDF.user_id==u.id).all()}
        trash=[] if readonly else StudyPDF.query.filter_by(user_id=u.id).filter(~StudyPDF.id.in_(db.select(PDFSesLink.pdf_id)),~StudyPDF.id.in_(db.select(PDFRoleLink.pdf_id)),~StudyPDF.id.in_(active_shared_copies()),~StudyPDF.id.in_(motor["personal_pdf_ids"]())).join(PDFTrash,PDFTrash.pdf_id==StudyPDF.id).options(defer(StudyPDF.data)).order_by(PDFTrash.deleted_at.desc()).all()
        shared,copies,removed=shared_rows(u,"seedf",0,subject,stage)
        return render_template("pdf_workspace.html",trash=trash,docs=docs,doc=None,subject=subject,stage=stage,readonly=readonly,subjects=subjects,links=links,stage_options=stage_options,stage_names=stage_names,sequence=sequence,shared=shared,copies=copies,removed=removed,can_publish=administrator(u),user_id=u.id,used_copy_ids={v for v, in db.session.execute(db.select(PublishedStudyCopy.pdf_id).where(PublishedStudyCopy.user_id==u.id)).all()},used_sources={x.source_pdf_id for x in PublishedStudyPDF.query.filter_by(publisher_id=u.id).options(defer(PublishedStudyPDF.data)).all()})
    @bp.get("/pdfs/<int:pid>")
    def editor(pid):
        d=owned(pid);link=db.session.get(PDFStudyLink,pid)
        return render_template("pdf_workspace.html",doc=d,docs=[],link=link,stage=link_stage(link),stage_names=stage_names,ses_link=db.session.get(PDFSesLink,pid),role_link=db.session.get(PDFRoleLink,pid),motor_back=motor["link_for_pdf"](pid),video_search_enabled=pdf_video_search.configured())
    @bp.post("/pdfs/<int:pid>/assign")
    def assign(pid):
        owned(pid)
        if motor["link_for_pdf"](pid) or db.session.get(PDFSesLink,pid) or db.session.get(PDFRoleLink,pid) or PublishedStudyCopy.query.filter_by(pdf_id=pid).first():abort(400)
        subject,stage,anchor=selected_stage(request.form)
        if not subject or stage is None:
            flash("Escolha uma disciplina e uma etapa para vincular o material.")
            return redirect(url_for("pdf_workspace.library"))
        link=db.session.get(PDFStudyLink,pid)
        if not link:link=PDFStudyLink(pdf_id=pid);db.session.add(link)
        link.subject=subject;link.activity_id=anchor;db.session.commit()
        flash("Vínculo atualizado. O PDF e suas anotações foram mantidos.")
        return redirect(url_for("pdf_workspace.library",subject=subject,stage=stage))
    @bp.get("/pdfs/<int:pid>/original")
    def original(pid):
        d=owned(pid)
        response=send_file(BytesIO(d.data),mimetype="application/pdf",download_name="apostila-original.pdf",as_attachment=request.args.get("download")=="1",max_age=0)
        response.headers["Cache-Control"]="private, no-store"
        return response
    @bp.route("/pdfs/<int:pid>/page/<int:page>",methods=["GET","POST"])
    def markup(pid,page):
        d=owned(pid)
        if not 1<=page<=d.pages:abort(404)
        m=db.session.get(PDFMarkup,(pid,page))
        if request.method=="GET":
            response=jsonify(items=json.loads(m.content) if m else [])
            response.headers["Cache-Control"]="private, no-store"
            return response
        data=request.get_json(silent=True)
        if not isinstance(data,list) or len(data)>1000:return jsonify(error="Anotações inválidas"),400
        for a in data:
            if not isinstance(a,dict) or a.get("kind") not in ("highlight","box","text","pen","underline","strike","arrow") or a.get("color") not in ("#ffff00","#ff6666","#66ccff","#66dd88","#222222"):abort(400)
            for k in ("x","y","w","h"):
                v=a.get(k)
                if not isinstance(v,(int,float)) or isinstance(v,bool) or not math.isfinite(v) or not 0<=v<=1:abort(400)
            if a["x"]+a["w"]>1.000001 or a["y"]+a["h"]>1.000001:abort(400)
            if not isinstance(a.get("text",""),str) or len(a.get("text",""))>2000:abort(400)
            points=a.get("points",[])
            if not isinstance(points,list) or len(points)>2000:abort(400)
            for p in points:
                if not isinstance(p,list) or len(p)!=2 or any(not isinstance(v,(int,float)) or not math.isfinite(v) or not 0<=v<=1 for v in p):abort(400)
            for key,lo,hi,default in (("fontSize",8,72,14),("stroke",1,12,3)):
                v=a.get(key,default)
                if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not lo<=v<=hi:return jsonify(error="Propriedade inválida: "+key),400
            if a.get("font","sans-serif") not in ("sans-serif","serif","monospace"):return jsonify(error="Fonte inválida"),400
            if a["kind"]=="arrow" and len(points)!=2:return jsonify(error="Seta inválida"),400
        if not m:m=PDFMarkup(pdf_id=pid,page=page);db.session.add(m)
        m.content=json.dumps(data,ensure_ascii=False)
        try:db.session.commit()
        except Exception:
            db.session.rollback();app.logger.exception("Falha ao salvar anotações PDF");return jsonify(error="Falha de gravação no banco"),503
        return jsonify(ok=True)
    def note_document(pid,lock=False):
        u=require()
        query=db.select(StudyPDF.id,StudyPDF.pages,StudyPDF.title).where(StudyPDF.id==pid,StudyPDF.user_id==u.id)
        if lock:query=query.with_for_update()
        d=db.session.execute(query).first()
        if not d or db.session.get(PDFTrash,pid):abort(404)
        return d

    @bp.post("/pdfs/<int:pid>/video-search")
    def video_search(pid):
        note_document(pid)
        data=request.get_json(silent=True)
        if not isinstance(data,dict) or data.get("consent") is not True:abort(400)
        query=data.get("query")
        if not isinstance(query,str) or not 3<=len(query.strip())<=300 or any(ord(ch)<32 for ch in query):abort(400)
        try:
            results=pdf_video_search.search(query.strip())
        except ValueError as exc:
            return jsonify(error=str(exc)),503
        response=jsonify(videos=results)
        response.headers["Cache-Control"]="private, no-store"
        return response

    default_note_style=dict(fontSize=24,font="sans-serif",bold=False,italic=False,color="#183049")
    def valid_note_style(value):
        if not isinstance(value,dict) or set(value)!=set(default_note_style):return False
        return (type(value["fontSize"]) is int and 12<=value["fontSize"]<=72
                and value["font"] in ("sans-serif","serif","monospace")
                and type(value["bold"]) is bool and type(value["italic"]) is bool
                and value["color"] in ("#183049","#222222","#b91c1c","#1d4ed8","#17654e","#7c3aed"))

    def note_payload(note,style):
        formatting=default_note_style.copy()
        if style:
            try:
                candidate=json.loads(style.content)
                if valid_note_style(candidate):formatting=candidate
            except (TypeError,ValueError):pass
        return dict(text=note.text if note else "",version=note.version if note else 0,style=formatting)

    @bp.route("/pdfs/<int:pid>/notes/<int:page>",methods=["GET","POST"])
    def page_note(pid,page):
        d=note_document(pid,lock=request.method=="POST")
        if not 1<=page<=d.pages:abort(404)
        note=db.session.get(PDFPageNote,(pid,page))
        style=db.session.get(PDFPageNoteStyle,(pid,page))
        current=note_payload(note,style)
        if request.method=="GET":
            response=jsonify(**current)
            response.headers["Cache-Control"]="private, no-store"
            return response
        data=request.get_json(silent=True)
        if not isinstance(data,dict):abort(400)
        value=data.get("text")
        version=data.get("version")
        if not isinstance(value,str) or len(value)>20000 or "\x00" in value or type(version) is not int or version<0:abort(400)
        formatting=data.get("style",current["style"])
        if not valid_note_style(formatting):abort(400)
        if current["text"]==value and current["style"]==formatting:return jsonify(ok=True,**current)
        if version!=current["version"]:
            return jsonify(error="A folha foi alterada em outra aba ou dispositivo.",**current),409
        if not note:
            note=PDFPageNote(pdf_id=pid,page=page,version=0,text="")
            db.session.add(note)
        note.text=value
        note.version+=1
        note.updated_at=now()
        if formatting!=current["style"]:
            if not style:
                style=PDFPageNoteStyle(pdf_id=pid,page=page)
                db.session.add(style)
            style.content=json.dumps(formatting,ensure_ascii=False)
        try:
            db.session.commit()
        except Exception:
            db.session.rollback()
            app.logger.exception("Falha ao salvar folha lateral do PDF")
            return jsonify(error="Falha de gravação no banco. O texto digitado foi mantido na tela."),503
        return jsonify(ok=True,**note_payload(note,style))

    @bp.get("/pdfs/<int:pid>/notes-export")
    def export_notes(pid):
        d=note_document(pid)
        rows=PDFPageNote.query.filter_by(pdf_id=pid).order_by(PDFPageNote.page).all()
        content=[d.title,"Anotações por página",""]
        for note in rows:
            if note.text.strip():content.extend(["Página "+str(note.page),note.text,""])
        response=send_file(BytesIO(("\n".join(content)+"\n").encode("utf-8-sig")),mimetype="text/plain",as_attachment=True,download_name="anotacoes-do-pdf.txt",max_age=0)
        response.headers["Cache-Control"]="private, no-store"
        return response

    @bp.get("/pdfs/<int:pid>/export")
    def export(pid):
        d=owned(pid);writer=PdfWriter(clone_from=BytesIO(d.data))
        from pypdf.generic import DictionaryObject, NameObject, NumberObject, TextStringObject
        for m in PDFMarkup.query.filter_by(pdf_id=pid).all():
            page=writer.pages[m.page-1]
            if page.rotation:page.transfer_rotation_to_content()
            box=page.cropbox;w=float(box.width);h=float(box.height);left=float(box.left);bottom=float(box.bottom)
            for a in json.loads(m.content):
                x=left+a["x"]*w;y=bottom+(1-a["y"]-a["h"])*h;x2=x+a["w"]*w;y2=y+a["h"]*h
                color=a["color"][1:];rect=(x,y,x2,y2)
                if a["kind"]=="highlight":
                    annotation=Highlight(rect=rect,quad_points=ArrayObject([FloatObject(v) for v in (x,y2,x2,y2,x,y,x2,y)]),highlight_color=color)
                elif a["kind"] in ("underline","strike"):
                    annotation=DictionaryObject({NameObject("/Type"):NameObject("/Annot"),NameObject("/Subtype"):NameObject("/Underline" if a["kind"]=="underline" else "/StrikeOut"),NameObject("/Rect"):ArrayObject([FloatObject(v) for v in rect]),NameObject("/QuadPoints"):ArrayObject([FloatObject(v) for v in (x,y2,x2,y2,x,y,x2,y)]),NameObject("/C"):ArrayObject([FloatObject(int(color[i:i+2],16)/255) for i in (0,2,4)]),NameObject("/F"):NumberObject(4)})
                elif a["kind"]=="box":annotation=Rectangle(rect=rect)
                elif a["kind"]=="text":annotation=FreeText(text=a.get("text",""),rect=rect,font_size=str(a.get("fontSize",12))+"pt",font_color=color,bold=bool(a.get("bold",False)),italic=bool(a.get("italic",False)),font={"sans-serif":"Helvetica","serif":"Times-Roman","monospace":"Courier"}.get(a.get("font"),"Helvetica"))
                elif a["kind"]=="arrow":
                    pts=[FloatObject(v) for p in a.get("points",[]) for v in (left+p[0]*w,bottom+(1-p[1])*h)]
                    if len(pts)!=4:continue
                    annotation=DictionaryObject({NameObject("/Type"):NameObject("/Annot"),NameObject("/Subtype"):NameObject("/Line"),NameObject("/Rect"):ArrayObject([FloatObject(v) for v in (x-12,y-12,x2+12,y2+12)]),NameObject("/L"):ArrayObject(pts),NameObject("/LE"):ArrayObject([NameObject("/None"),NameObject("/ClosedArrow")]),NameObject("/C"):ArrayObject([FloatObject(int(color[i:i+2],16)/255) for i in (0,2,4)]),NameObject("/BS"):DictionaryObject({NameObject("/W"):FloatObject(a.get("stroke",3))}),NameObject("/F"):NumberObject(4)})
                else:
                    pts=[FloatObject(v) for p in a.get("points",[]) for v in (left+p[0]*w,bottom+(1-p[1])*h)]
                    if len(pts)<4:continue
                    annotation=DictionaryObject({NameObject("/Type"):NameObject("/Annot"),NameObject("/Subtype"):NameObject("/Ink"),NameObject("/Rect"):ArrayObject([FloatObject(v) for v in (left,bottom,left+w,bottom+h)]),NameObject("/InkList"):ArrayObject([ArrayObject(pts)]),NameObject("/C"):ArrayObject([FloatObject(int(color[i:i+2],16)/255) for i in (0,2,4)]),NameObject("/F"):NumberObject(4)})
                annotation[NameObject("/F")]=NumberObject(int(annotation.get("/F",0))|4) # PDF print flag
                writer.add_annotation(page_number=m.page-1,annotation=annotation)
        out=BytesIO();writer.write(out);out.seek(0)
        response=send_file(out,mimetype="application/pdf",as_attachment=request.args.get("print")!="1",download_name="material-anotado.pdf",max_age=0)
        response.headers["Cache-Control"]="private, no-store"
        return response
    app.register_blueprint(bp)

