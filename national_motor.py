"""Persistent nationwide content queue, independent of personal study records."""
import hashlib
import json
import os
import threading
from datetime import timedelta, datetime
from zoneinfo import ZoneInfo
from io import BytesIO
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for, send_file
from sqlalchemy import text
from sqlalchemy.orm import defer
from pypdf import PdfReader
import learning
import nutrition_library
import pdf_catalog
import national_sources as sources
import national_content as content
import bb_catalog
import bb_initial
import federal_catalog
import seedf_integrated
import seedf_df_materials as seedf_df
import starter_content

def setting(name,default,low,high):
    try:return max(low,min(high,int(os.getenv(name,str(default)))))
    except ValueError:return default

def install(app,db,require,now,StudyPDF,PDFTrash):
    bp=Blueprint("national_motor",__name__)

    class NationalSource(db.Model):
        key=db.Column(db.String(120),primary_key=True)
        url=db.Column(db.String(900),nullable=False)
        last_check=db.Column(db.DateTime)
        status=db.Column(db.String(240),default="Aguardando coleta")
        total=db.Column(db.Integer,default=0)
    class NationalLead(db.Model):
        id=db.Column(db.Integer,primary_key=True)
        key=db.Column(db.String(64),unique=True,nullable=False)
        url=db.Column(db.String(900),nullable=False)
        title=db.Column(db.String(260),nullable=False)
        board=db.Column(db.String(120),nullable=False)
        state=db.Column(db.String(40),default="pendente",index=True)
        checked=db.Column(db.DateTime,index=True)
        error=db.Column(db.String(500))
    class NationalExam(db.Model):
        id=db.Column(db.Integer,primary_key=True)
        key=db.Column(db.String(64),unique=True,nullable=False)
        lead_id=db.Column(db.Integer,db.ForeignKey("national_lead.id"),index=True)
        title=db.Column(db.String(260),nullable=False)
        board=db.Column(db.String(120),nullable=False)
        url=db.Column(db.String(900),nullable=False)
        official_pdf=db.Column(db.String(900),nullable=False)
        fingerprint=db.Column(db.String(64),nullable=False)
        started=db.Column(db.String(10))
        deadline=db.Column(db.String(10))
        state=db.Column(db.String(40),nullable=False,index=True)
        created=db.Column(db.DateTime,default=now)
        updated=db.Column(db.DateTime,default=now)
        detail=db.Column(db.String(500))
    class NationalChunk(db.Model):
        id=db.Column(db.Integer,primary_key=True)
        exam_id=db.Column(db.Integer,db.ForeignKey("national_exam.id"),index=True,nullable=False)
        ordinal=db.Column(db.Integer,nullable=False)
        body=db.Column(db.Text,nullable=False)
        result=db.Column(db.Text)
        state=db.Column(db.String(30),default="pendente",index=True)
        tries=db.Column(db.Integer,default=0)
        retry=db.Column(db.DateTime)
        error=db.Column(db.String(500))
        __table_args__=(db.UniqueConstraint("exam_id","ordinal"),)
    class NationalRole(db.Model):
        id=db.Column(db.Integer,primary_key=True)
        exam_id=db.Column(db.Integer,db.ForeignKey("national_exam.id"),index=True,nullable=False)
        key=db.Column(db.String(64),nullable=False)
        name=db.Column(db.String(180),nullable=False)
        ses_code=db.Column(db.Integer,index=True)
        __table_args__=(db.UniqueConstraint("exam_id","key"),)
    class NationalMaterial(db.Model):
        id=db.Column(db.Integer,primary_key=True)
        key=db.Column(db.String(64),unique=True,nullable=False)
        exam_id=db.Column(db.Integer,db.ForeignKey("national_exam.id"),index=True,nullable=False)
        subject=db.Column(db.String(200),nullable=False)
        scope=db.Column(db.Text,nullable=False)
        state=db.Column(db.String(30),default="pendente",index=True)
        data=db.Column(db.LargeBinary)
        pages=db.Column(db.Integer)
        bundle_stage=db.Column(db.Integer)
        tries=db.Column(db.Integer,default=0)
        retry=db.Column(db.DateTime)
        error=db.Column(db.String(500))
        created=db.Column(db.DateTime,default=now)
    class NationalCuratedEdition(db.Model):
        material_id=db.Column(db.Integer,db.ForeignKey("national_material.id"),primary_key=True)
        version=db.Column(db.String(64),nullable=False)
        questions=db.Column(db.Integer,nullable=False)
    class NationalStep(db.Model):
        id=db.Column(db.Integer,primary_key=True)
        role_id=db.Column(db.Integer,db.ForeignKey("national_role.id"),nullable=False,index=True)
        material_id=db.Column(db.Integer,db.ForeignKey("national_material.id"),nullable=False,index=True)
        ordinal=db.Column(db.Integer,nullable=False)
        section=db.Column(db.String(140),nullable=False)
        __table_args__=(db.UniqueConstraint("role_id","ordinal"),)
    class NationalCopy(db.Model):
        user_id=db.Column(db.Integer,db.ForeignKey("user.id"),primary_key=True)
        step_id=db.Column(db.Integer,db.ForeignKey("national_step.id"),primary_key=True)
        pdf_id=db.Column(db.Integer,db.ForeignKey("study_pdf.id"),unique=True,nullable=False)
    class NationalCall(db.Model):
        id=db.Column(db.Integer,primary_key=True)
        created=db.Column(db.DateTime,default=now,index=True)
        purpose=db.Column(db.String(25),nullable=False)
    class NationalMotorState(db.Model):
        id=db.Column(db.Integer,primary_key=True)
        last_scan=db.Column(db.DateTime)
        last_cycle=db.Column(db.DateTime)
        ai_pause=db.Column(db.DateTime)
        detail=db.Column(db.String(500))
        turn=db.Column(db.Integer,default=0)

    calls_limit=lambda:setting("AUTO_CONTENT_DAILY_LIMIT",12,0,50)
    def enabled():
        return os.getenv("AUTO_CONTENT_ENABLED","1")=="1"
    def ai_enabled():
        return enabled() and os.getenv("AUTO_CONTENT_GROQ_ENABLED","1")=="1" and learning.provider()=="groq" and learning.enabled() and calls_limit()>0
    def br_today():
        return datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    def state():
        s=db.session.get(NationalMotorState,1)
        if not s:
            s=NationalMotorState(id=1);db.session.add(s);db.session.flush()
        return s
    def error_text(exc):
        # No API response bodies, URL tokens or credentials in the UI.
        if isinstance(exc,ValueError):return str(exc)[:400]
        return "Falha temporária de coleta ou processamento ("+type(exc).__name__+")."
    def role_key(name):return hashlib.sha256(sources.norm(name).encode()).hexdigest()
    def add_role(exam,name,code=None):
        key=role_key(name);r=NationalRole.query.filter_by(exam_id=exam.id,key=key).first()
        if not r:r=NationalRole(exam_id=exam.id,key=key,name=name[:180],ses_code=code);db.session.add(r);db.session.flush()
        return r
    def material(exam,subject,scope,bundle=None):
        key=content.material_key(exam.key,subject,scope,exam.board)
        m=NationalMaterial.query.filter_by(key=key).options(defer(NationalMaterial.data)).first()
        if not m:
            m=NationalMaterial(key=key,exam_id=exam.id,subject=subject,scope=scope,state="pronto" if bundle else "pendente",bundle_stage=bundle)
            db.session.add(m);db.session.flush()
        elif bundle and not m.bundle_stage:
            m.bundle_stage=bundle;m.state="pronto"
        return m
    def seed_ses():
        # The official-program plan is already versioned in the project. Match the
        # 48 authored PDFs by literal subject/scope; never copy another user's marks.
        key=hashlib.sha256(b"ses-df-edital-2026-12-15").hexdigest()
        if NationalExam.query.filter_by(key=key).first():return
        e=NationalExam(key=key,title="SES-DF — Edital de 15/12/2026",board="Cebraspe",url="/study-sheet/ses/20",official_pdf="Programa SES-DF já cadastrado na plataforma",fingerprint=key,state="programa cadastrado",detail="Datas de inscrição não verificadas pelo motor; consultar edital.")
        db.session.add(e);db.session.flush()
        bundled={(sources.norm(x["subject"]),sources.norm(x["scope"])):n for n,x in nutrition_library.catalog().items()}
        material_ids={}
        for role in pdf_catalog.ses_roles():
            r=add_role(e,role["name"],role["id"])
            for n,row in pdf_catalog.ses_stages(role["id"]).items():
                subject,scope=row["subject"],row["title"]
                k=content.material_key(e.key,subject,scope,e.board)
                if k not in material_ids:
                    m=material(e,subject,scope,bundled.get((sources.norm(subject),sources.norm(scope))));material_ids[k]=m.id
                db.session.add(NationalStep(role_id=r.id,material_id=material_ids[k],ordinal=n,section=row["section"]))
        db.session.commit()
    def seed_bb():
        # The historical BB plan is curated, not extracted by the worker. It must
        # be available even with the AI disabled. Serialize concurrent startups.
        if db.engine.dialect.name=="postgresql":
            db.session.execute(text("SELECT pg_advisory_xact_lock(892612170332)"))
        if NationalExam.query.filter_by(key=bb_catalog.KEY).first():
            db.session.commit()
            return
        e=NationalExam(key=bb_catalog.KEY,title=bb_catalog.TITLE,board=bb_catalog.BOARD,
            url=bb_catalog.OFFICIAL_PAGE,official_pdf=bb_catalog.OFFICIAL_PDF,
            fingerprint=bb_catalog.KEY,state=bb_catalog.STATE,detail=bb_catalog.DETAIL)
        db.session.add(e);db.session.flush()
        for name in bb_catalog.ROLES:
            r=add_role(e,name)
            for n,row in enumerate(bb_catalog.stages(name),1):
                m=material(e,row["subject"],row["scope"])
                if n==1 and m.state!="pronto":
                    ctx=dict(contest=e.title,board=e.board,subject=m.subject,topic=m.scope,
                             scope=m.scope,source=e.official_pdf,format="ABCDE")
                    raw=content.pdf_bytes(ctx,content.validate_lesson(bb_initial.LESSON,"ABCDE"))
                    m.data=raw;m.pages=len(pdf_catalog.validate_pdf(raw).pages);m.state="pronto"
                db.session.add(NationalStep(role_id=r.id,material_id=m.id,ordinal=n,section=row["section"]))
        db.session.commit()

    def seed_seedf_integrated():
        # Entire plan is added atomically and independently of any AI calls.
        # Stable step IDs and original SEEDF entries are never replaced.
        if db.engine.dialect.name=="postgresql":
            db.session.execute(text("SELECT pg_advisory_xact_lock(892612220501)"))
        if NationalExam.query.filter_by(key=seedf_integrated.KEY).first():
            db.session.commit();return
        c=seedf_integrated
        e=NationalExam(key=c.KEY,title=c.TITLE,board="Quadrix",url=c.URL,official_pdf=c.URL,
            fingerprint=c.KEY,state="programa cadastrado",detail=c.DETAIL,started="26/01/2027",deadline="08/03/2027")
        db.session.add(e);db.session.flush()
        r=add_role(e,c.ROLE)
        for n,row in enumerate(c.stages(),1):
            m=material(e,row["subject"],row["scope"])
            db.session.add(NationalStep(role_id=r.id,material_id=m.id,ordinal=n,section=row["section"]))
        db.session.commit()

    def seed_seedf_df_materials():
        # Publish curated originals in one transaction; never touch personal copies.
        if db.engine.dialect.name=="postgresql":
            db.session.execute(text("SELECT pg_advisory_xact_lock(892612220502)"))
        e=NationalExam.query.filter_by(key=seedf_integrated.KEY).first()
        r=NationalRole.query.filter_by(exam_id=e.id,name=seedf_integrated.ROLE).first() if e else None
        if not r:
            db.session.rollback();return
        rows=db.session.query(NationalStep,NationalMaterial).join(
            NationalMaterial,NationalStep.material_id==NationalMaterial.id).filter(
            NationalStep.role_id==r.id,NationalStep.ordinal.in_(seedf_df.STAGES)).options(
            defer(NationalMaterial.data)).order_by(NationalStep.ordinal).with_for_update().all()
        if len(rows)!=len(seedf_df.STAGES) or len({m.id for _,m in rows})!=len(rows) or any(
            not seedf_df.matches(e.key,st.ordinal,m.subject,m.scope) for st,m in rows):
            db.session.rollback()
            raise ValueError("Etapas de DF não correspondem ao edital integrado cadastrado.")
        try:
            for st,m in rows:
                lesson=seedf_df.lesson(st.ordinal)
                edition=db.session.get(NationalCuratedEdition,m.id)
                if edition and edition.version==lesson["version"] and m.state=="pronto" and m.data:
                    try:
                        if PdfReader(BytesIO(m.data)).metadata.subject==f'{seedf_df.EDITION} {lesson["version"]}':continue
                    except Exception:pass
                raw=seedf_df.pdf_bytes(st.ordinal)
                m.data=raw;m.pages=len(pdf_catalog.validate_pdf(raw).pages)
                m.state="pronto";m.error=None;m.retry=None;m.bundle_stage=None
                if not edition:
                    edition=NationalCuratedEdition(material_id=m.id)
                    db.session.add(edition)
                edition.version=lesson["version"];edition.questions=len(lesson["questions"])
            db.session.commit()
        except Exception:
            db.session.rollback();raise

    def seedf_integrated_card():
        e=NationalExam.query.filter_by(key=seedf_integrated.KEY).first()
        if not e:return None
        r=NationalRole.query.filter_by(exam_id=e.id,name=seedf_integrated.ROLE).first()
        return dict(id=r.id,total=len(seedf_integrated.ROWS)) if r else None

    def seed_federal():
        # Curated source programmes are available independently of the AI.
        if db.engine.dialect.name=="postgresql":
            db.session.execute(text("SELECT pg_advisory_xact_lock(892612170333)"))
        for slug,info in federal_catalog.EXAMS.items():
            key=federal_catalog.key(slug)
            if NationalExam.query.filter_by(key=key).first():continue
            e=NationalExam(key=key,title=info["title"],board=info["board"],url=info["url"],
                official_pdf=info["pdf"],fingerprint=key,state=info["state"],detail=info["detail"],
                started=info.get("started"),deadline=info.get("deadline"))
            db.session.add(e);db.session.flush()
            for rid,name in info["roles"].items():
                r=add_role(e,name)
                for n,row in enumerate(federal_catalog.stages(rid),1):
                    m=material(e,row["subject"],row["scope"])
                    db.session.add(NationalStep(role_id=r.id,material_id=m.id,ordinal=n,section=row["section"]))
        db.session.commit()
    def curated_counts(exam_ids):
        rows=db.session.query(NationalStep.role_id,NationalMaterial.state,NationalMaterial.subject,
            NationalMaterial.scope,NationalExam.key).join(NationalRole,NationalRole.id==NationalStep.role_id).join(
            NationalExam,NationalExam.id==NationalRole.exam_id).join(NationalMaterial,NationalMaterial.id==NationalStep.material_id
            ).filter(NationalRole.exam_id.in_(exam_ids)).all()
        counts={}
        for rid,status,subject,scope,key in rows:
            c=counts.setdefault(rid,dict(total=0,ready=0,initial=0))
            c["total"]+=1
            if status=="pronto":c["ready"]+=1
            elif starter_content.get(key,subject,scope):c["initial"]+=1
        return counts
    def federal_cards():
        exams=NationalExam.query.filter(NationalExam.key.in_(federal_catalog.BY_KEY)).all()
        groups={}
        for e in exams:groups.setdefault(federal_catalog.BY_KEY[e.key]["group"],[]).append(e)
        result=[]
        for group,es in groups.items():
            counts=curated_counts([e.id for e in es])
            result.append(dict(group=group,title=federal_catalog.GROUPS[group],
                board="FGV" if group=="rfb" else "FGV / Cebraspe",roles=len(counts),
                steps=sum(x["total"] for x in counts.values()),ready=sum(x["ready"] for x in counts.values()),
                initial=sum(x["initial"] for x in counts.values()),historical=group=="bcb"))
        return result

    def bb_card():
        e=NationalExam.query.filter_by(key=bb_catalog.KEY).first()
        if not e:return None
        roles=NationalRole.query.filter_by(exam_id=e.id).count()
        total,ready=db.session.query(db.func.count(NationalStep.id),db.func.sum(db.case((NationalMaterial.state=="pronto",1),else_=0))).select_from(NationalStep).join(NationalRole,NationalRole.id==NationalStep.role_id).join(NationalMaterial,NationalMaterial.id==NationalStep.material_id).filter(NationalRole.exam_id==e.id).one()
        return dict(id=e.id,roles=roles,steps=total,ready=ready or 0,initial=total-(ready or 0))

    def add_lead(url,title,board):
        if len(url)>900:return False
        key=hashlib.sha256(url.encode()).hexdigest()
        l=NationalLead.query.filter_by(key=key).first()
        if l:return False
        db.session.add(NationalLead(key=key,url=url,title=(title or "Edital localizado")[:260],board=board,state="pendente"));return True
    def seed_official_leads():
        added=0
        for url,title,board in sources.INITIAL_LEADS:
            if add_lead(url,title,board):added+=1
        if added:db.session.commit()
    def discover_one():
        # Rotate sources, instead of issuing hundreds of requests simultaneously.
        existing={x.key:x for x in NationalSource.query.all()}
        chosen=min(sources.SOURCES,key=lambda x:existing[x[0]].last_check if x[0] in existing and existing[x[0]].last_check else datetime.min)
        board,url,_=chosen;row=existing.get(board)
        if row and row.last_check and row.last_check>now()-timedelta(hours=3):return
        if not row:row=NationalSource(key=board,url=url);db.session.add(row)
        try:
            links=sources.discover(chosen);added=0
            # The complete index is saved as lightweight leads; requests are queued.
            for href,title in links[:1500]:
                if add_lead(href,title,board):added+=1
            row.total=len(links);row.status=f"{len(links)} links identificados; {added} novos. Abertura não presumida."
        except Exception as exc:
            db.session.rollback()
            row=db.session.get(NationalSource,board)
            if not row:row=NationalSource(key=board,url=url);db.session.add(row)
            row.status=error_text(exc)
        row.last_check=now();state().last_scan=now();db.session.commit()

    def check_lead():
        # Recheck the official sources daily. Prioritize identified current
        # pages and never consume Groq for simple registration discovery.
        cutoff=now()-timedelta(hours=24)
        q=NationalLead.query.filter(db.or_(NationalLead.checked.is_(None),NationalLead.checked<cutoff))
        priority=[url for url,_,_ in sources.INITIAL_LEADS]
        lead=q.order_by(db.case((db.and_(NationalLead.checked.is_(None),NationalLead.url.in_(priority)),0),
                                (NationalLead.state.in_(("aberto","aberto sem edital")),1),
                                (NationalLead.checked.is_(None),2),else_=3),
                        db.case((NationalLead.board=="PCI (pistas)",1),else_=0),
                        NationalLead.checked.asc().nullsfirst(),NationalLead.id).first()
        if not lead:return False
        lid=lead.id;verified_dates=None
        try:
            if lead.board=="PCI (pistas)" and not sources.official(lead.url):
                p=sources.page(lead.url);matches=sources.official_links(p)
                for url,label in matches:add_lead(url,label,"Fonte oficial")
                lead.state="pista";lead.error=f"{len(matches)} links oficiais identificados; notícia não comprova inscrições."
            else:
                if not sources.official(lead.url):raise ValueError("Aguardando link oficial.")
                from urllib.parse import urlsplit
                if lead.url.rstrip("/").lower() in (federal_catalog.RFB_URL.rstrip("/").lower(),federal_catalog.RFB_PDF.lower()):
                    lead.state="já cadastrado";lead.error="Programa oficial da Receita Federal já cadastrado e verticalizado."
                    lead.checked=now();db.session.commit();return True
                if lead.board=="Cebraspe" and urlsplit(lead.url).path.rstrip("/").lower().endswith("/ses_df_26_especialista"):
                    lead.state="já cadastrado";lead.error="Programa SES-DF Especialista já cadastrado na coleção própria."
                    lead.checked=now();db.session.commit();return True
                direct=urlsplit(lead.url).path.lower().endswith(".pdf")
                prepared=None
                if direct:
                    prepared=sources.read_notice(lead.url)
                    body=" ".join(t for _,t in prepared[2]);title=lead.title
                    candidates=[(lead.url,lead.title,1)]
                else:
                    p=sources.page(lead.url);body=p.body;title=p.title or lead.title
                    candidates=sources.pdf_links(p)
                if sources.closed_evidence(body):
                    raise ValueError("A fonte indica suspensão, encerramento ou cancelamento; geração suspensa.")
                verified_dates=sources.open_evidence(body,br_today())
                errors=[];found=False
                # Some boards show dates only inside the opening notice. Check
                # each official PDF, but never override an explicit closure.
                if not candidates:raise ValueError("Edital de abertura em PDF não identificado na página oficial.")
                for href,label,_ in candidates:
                    try:
                        final,digest,pages=prepared if direct else sources.read_notice(href)
                        dates=verified_dates or sources.open_evidence(" ".join(t for _,t in pages),br_today())
                        if not dates:raise ValueError("Inscrições abertas não confirmadas na página ou edital oficial.")
                        key=hashlib.sha256(("official:"+digest).encode()).hexdigest()
                        e=NationalExam.query.filter_by(key=key).first()
                        if final==federal_catalog.RFB_PDF:
                            lead.state="já cadastrado";lead.error="Programa oficial da Receita Federal já cadastrado e verticalizado.";lead.checked=now();db.session.commit();return True
                        if not e:
                            # Same document URL, changed bytes: preserve prior
                            # progress/copies but do not generate outdated PDFs.
                            for previous in NationalExam.query.filter_by(official_pdf=final).filter(NationalExam.fingerprint!=digest,NationalExam.state!="substituído").all():
                                previous.state="substituído";previous.detail="Uma nova versão foi identificada na mesma URL oficial. As cópias antigas foram preservadas."
                            e=NationalExam(key=key,lead_id=lead.id,title=title[:260],board=lead.board if lead.board!="Fonte oficial" else "Não identificada",url=lead.url,official_pdf=final,fingerprint=digest,started=dates[0],deadline=dates[1],state="extraindo")
                            db.session.add(e);db.session.flush()
                            for n,chunk in enumerate(sources.chunks(pages),1):
                                db.session.add(NationalChunk(exam_id=e.id,ordinal=n,body=chunk))
                        else:
                            e.started,e.deadline=dates;e.updated=now()
                            prior=db.session.get(NationalLead,e.lead_id) if e.lead_id else None
                            if prior and prior.state!="aberto":e.lead_id=lead.id
                            if e.state=="encerrado":
                                pending=NationalChunk.query.filter_by(exam_id=e.id,state="pendente").first()
                                has_steps=NationalStep.query.join(NationalRole).filter(NationalRole.exam_id==e.id).first()
                                e.state="extraindo" if pending else "parcial" if has_steps else "conferir"
                        found=True
                    except Exception as exc:errors.append(error_text(exc))
                if not found:raise ValueError(errors[0] if errors else "Nenhum edital legível.")
                lead.title=title[:260];lead.state="aberto";lead.error="Edital oficial localizado; extração por etapas." if not errors else "Alguns documentos requerem conferência."
        except Exception as exc:
            db.session.rollback();lead=db.session.get(NationalLead,lid)
            lead.state="aberto sem edital" if verified_dates else "a conferir";lead.error=error_text(exc)
            if verified_dates:lead.title=title[:260]
            for e in NationalExam.query.filter_by(lead_id=lid).filter(NationalExam.state.notin_(("encerrado","substituído","conferir"))).all():
                e.detail="A fonte ou o documento requer nova conferência; geração suspensa até confirmação."
        lead.checked=now();db.session.commit()
        return True
    def age_status():
        today=br_today()
        for e in NationalExam.query.filter(NationalExam.deadline.isnot(None)).all():
            try:
                expired=datetime.strptime(e.deadline,"%d/%m/%Y").date()<today
            except ValueError:continue
            if expired and e.state not in ("encerrado","substituído"):
                e.state="encerrado";e.updated=now()
        db.session.commit()
    def count_calls():
        since=now().replace(hour=0,minute=0,second=0,microsecond=0)
        return NationalCall.query.filter(NationalCall.created>=since).count()
    def budget(purpose):
        if not ai_enabled():return False
        s=state()
        if s.ai_pause and s.ai_pause>now():return False
        if count_calls()>=calls_limit():return False
        # Respect the existing app-wide allowance as well as background cap.
        since=now().replace(hour=0,minute=0,second=0,microsecond=0)
        usage=db.metadata.tables.get("ai_usage")
        interactive=db.session.execute(db.select(db.func.count()).select_from(usage).where(usage.c.created>=since)).scalar() if usage is not None else 0
        if interactive+count_calls()>=setting("AI_DAILY_GLOBAL_LIMIT",50,1,500):return False
        db.session.add(NationalCall(purpose=purpose));db.session.commit();return True
    def retry_item(item,exc):
        item.tries=(item.tries or 0)+1;item.error=error_text(exc)
        # Quota interruptions are not a permanent content failure.
        quota=re_search_quota(item.error)
        if quota:
            item.tries=max(0,item.tries-1);item.retry=now()+timedelta(hours=24);state().ai_pause=item.retry;item.state="pendente"
        elif item.tries>=3:item.state="conferir";item.retry=None
        else:item.state="pendente";item.retry=now()+timedelta(minutes=30*item.tries)
        db.session.commit()
    def re_search_quota(value):
        return any(x in value.casefold() for x in ("429","cota","limite","saldo","401","403","chave groq","modelo"))
    def finalize_exam(eid):
        e=db.session.get(NationalExam,eid)
        chunks=NationalChunk.query.filter_by(exam_id=eid).order_by(NationalChunk.ordinal).all()
        if any(c.state=="pendente" for c in chunks):return
        roles={};topics=[];incomplete=any(c.state!="pronto" for c in chunks)
        for c in chunks:
            if c.state!="pronto":continue
            parsed=json.loads(c.result)
            for r in parsed["roles"]:roles.setdefault(sources.norm(r),r)
            for row in parsed["topics"]:
                for r in row["roles"]:
                    if r!="*":roles.setdefault(sources.norm(r),r)
                topics.append(row)
        if not roles or not topics:
            e.state="conferir";e.detail="Não foi possível identificar cargos e programa com evidência literal.";db.session.commit();return
        mapping={k:add_role(e,r) for k,r in roles.items()}
        for key,r in mapping.items():
            seen=set();ordinal=0
            for t in topics:
                if "*" not in t["roles"] and key not in {sources.norm(x) for x in t["roles"]}:continue
                m=material(e,t["subject"],t["scope"])
                if m.id in seen:continue
                seen.add(m.id);ordinal+=1
                if not NationalStep.query.filter_by(role_id=r.id,ordinal=ordinal).first():db.session.add(NationalStep(role_id=r.id,material_id=m.id,ordinal=ordinal,section=t["section"]))
        e.state="parcial" if incomplete else "programa extraído"
        e.detail="Extração parcial: há trechos para conferência." if incomplete else "Extração automática com evidência literal; confira eventuais omissões e retificações."
        e.updated=now();db.session.commit()
    def extract_one():
        c=NationalChunk.query.join(NationalExam,NationalExam.id==NationalChunk.exam_id).filter(NationalExam.state=="extraindo",NationalExam.lead_id.in_(db.select(NationalLead.id).where(NationalLead.state=="aberto")),NationalChunk.state=="pendente",db.or_(NationalChunk.retry.is_(None),NationalChunk.retry<=now())).options(defer(NationalChunk.result)).order_by(NationalChunk.exam_id,NationalChunk.ordinal).first()
        if not c or not budget("extracao"):return False
        cid=c.id;eid=c.exam_id
        try:
            # Groq only. No provider fallback to a paid API.
            raw=content.groq_json(content.EXTRACT_PROMPT,{"trecho":c.body})
            parsed=content.parse_chunk(raw,c.body)
            exam=db.session.get(NationalExam,eid)
            for name in dict.fromkeys(parsed["roles"]+[r for item in parsed["topics"] for r in item["roles"] if r!="*"]):
                add_role(exam,name)
            c.result=json.dumps(parsed,ensure_ascii=False);c.state="pronto";c.error=None;db.session.commit()
        except Exception as exc:
            db.session.rollback();retry_item(db.session.get(NationalChunk,cid),exc)
        finalize_exam(eid);return True
    def generate_one():
        q=NationalMaterial.query.join(NationalExam,NationalExam.id==NationalMaterial.exam_id).filter(db.or_(NationalExam.state.in_(("programa cadastrado","programa extraído","parcial",bb_catalog.STATE)),db.and_(NationalExam.key.in_(federal_catalog.BY_KEY),NationalExam.state=="encerrado")),db.or_(NationalExam.lead_id.is_(None),NationalExam.lead_id.in_(db.select(NationalLead.id).where(NationalLead.state=="aberto"))),NationalMaterial.state=="pendente",db.or_(NationalMaterial.retry.is_(None),NationalMaterial.retry<=now())).options(defer(NationalMaterial.data))
        # Alternate historical BB, other curated plans (SES) and open notices.
        # Shares the same existing budget; no extra calls or billing changes.
        choices=(NationalExam.key==bb_catalog.KEY, NationalExam.key==federal_catalog.key("rfb"),
                 NationalExam.key.in_([federal_catalog.key(x) for x in ("bcb-a","bcb-t","bcb-p")]),
                 NationalExam.lead_id.isnot(None),db.and_(NationalExam.lead_id.is_(None),NationalExam.key.notin_([bb_catalog.KEY,*federal_catalog.BY_KEY])))
        prefer=choices[((state().turn or 0)//2)%len(choices)]
        m=q.filter(prefer).order_by(NationalMaterial.tries,NationalMaterial.id).first() or q.order_by(NationalMaterial.tries,NationalMaterial.id).first()
        if not m or not budget("apostila"):return False
        mid=m.id
        try:
            e=db.session.get(NationalExam,m.exam_id)
            fmt=learning.format_for(e.board)
            ctx=dict(contest=e.title,board=e.board,subject=m.subject,topic=m.scope,scope=m.scope,source=e.official_pdf,format=fmt)
            prompt=content.LESSON_PROMPT
            if e.key in federal_catalog.BY_KEY:
                f=federal_catalog.BY_KEY[e.key]
                ctx["notice"]=f["notice"]
                if f["group"]=="bcb":
                    prompt+=" Base histórica: não apresente programa, áreas, pesos ou datas do novo edital como confirmados. Atualize a teoria quando norma histórica tiver sido revogada; sinalize necessidade de consultar fontes oficiais. Segurança institucional: trate conceitos gerais, prevenção e conformidade, sem instruções táticas."
                else:
                    prompt+=" Base: edital da Receita Federal de 18/12/2026. Cubra todos os subitens deste escopo; confira normas oficiais vigentes e não invente fatos."
            if e.key==seedf_integrated.KEY:
                prompt+=" Base: edital SEEDF 50/2026, cargos 73 e 74. Questões autorais C/E Quadrix; explique de forma simples, cubra todos os subitens do escopo, não invente disposições legais. Para primeiros socorros, use orientações gerais seguras e recomende fontes oficiais."
            if e.key==bb_catalog.KEY:
                prompt+=" Use o programa histórico 2022/001. Não sugira que um futuro edital já foi publicado. Use questões de cinco alternativas (Cesgranrio)."
                if m.subject=="Redação":
                    prompt+=" Inclua nos exemplos uma proposta inédita de texto dissertativo-argumentativo, planejamento e trechos-modelo comentados; nas questões, avalie estrutura, coesão e argumentação."
            raw=content.groq_json(prompt,ctx)
            data=content.validate_lesson(raw,fmt);pdf=content.pdf_bytes(ctx,data)
            reader=pdf_catalog.validate_pdf(pdf)
            # A curated publication may have arrived while the model was running.
            db.session.refresh(m,attribute_names=["state"],with_for_update=True)
            if m.state!="pendente" or db.session.get(NationalCuratedEdition,mid):
                db.session.rollback();return True
            m.data=pdf;m.pages=len(reader.pages);m.state="pronto";m.error=None;db.session.commit()
        except Exception as exc:
            db.session.rollback()
            current=db.session.get(NationalMaterial,mid,with_for_update=True)
            if current and current.state=="pendente" and not db.session.get(NationalCuratedEdition,mid):retry_item(current,exc)
            else:db.session.rollback()
        return True
    def cycle():
        seed_ses()
        seed_seedf_integrated()
        seed_seedf_df_materials()
        seed_federal()
        seed_official_leads()
        discover_one()
        import time
        started_at=time.monotonic()
        for _ in range(setting("AUTO_CONTENT_DISCOVERY_BATCH",5,1,10)):
            if not check_lead() or time.monotonic()-started_at>=95:break
        age_status()
        s=state();s.turn=(s.turn or 0)+1;turn=s.turn;db.session.commit()
        # Alternate extraction and lesson generation so new notices do not starve content.
        if turn%2:
            if not extract_one():generate_one()
        else:
            if not generate_one():extract_one()
        s=state();s.last_cycle=now();s.detail="Ciclo concluído. Materiais e marcações pessoais preservados.";db.session.commit()
    started=False
    def start():
        nonlocal started
        if started or not enabled() or learning.provider()=="chatgpt_plan" or db.engine.dialect.name!="postgresql":return
        started=True
        def loop():
            import time
            # One worker across processes and deployments; connection-scoped lock
            # is released automatically if a process stops.
            while True:
                try:
                    with app.app_context():
                        with db.engine.connect() as gate:
                            locked=gate.execute(text("SELECT pg_try_advisory_lock(892612170331)")).scalar()
                            if locked:
                                try:cycle()
                                except Exception:
                                    db.session.rollback();app.logger.exception("Motor nacional: falha em ciclo")
                                    try:s=state();s.last_cycle=now();s.detail="Ciclo interrompido; nova tentativa automática.";db.session.commit()
                                    except Exception:db.session.rollback()
                                finally:gate.execute(text("SELECT pg_advisory_unlock(892612170331)"))
                except Exception:app.logger.exception("Motor nacional indisponível; nova tentativa")
                time.sleep(setting("AUTO_CONTENT_INTERVAL_SECONDS",180,120,3600))
        threading.Thread(target=loop,name="estudo-motor-nacional",daemon=True).start()

    def back_for_step(step):
        role=db.session.get(NationalRole,step.role_id)
        if role.ses_code:return url_for("pdf_workspace.ses_cargo",cargo=role.ses_code,stage=step.ordinal)
        return url_for("national_motor.role_page",rid=role.id)+"#etapa-"+str(step.ordinal)
    def link_for_pdf(pid):
        cp=NationalCopy.query.filter_by(pdf_id=pid).first()
        if not cp:return None
        st=db.session.get(NationalStep,cp.step_id)
        return back_for_step(st) if st else None
    def personal_pdf_ids():return db.select(NationalCopy.pdf_id)
    def ses_counts():
        return {code:ready for code,ready in db.session.query(NationalRole.ses_code,db.func.count(NationalStep.id)).join(NationalStep,NationalStep.role_id==NationalRole.id).join(NationalMaterial,NationalStep.material_id==NationalMaterial.id).filter(NationalRole.ses_code.isnot(None),NationalMaterial.state=="pronto").group_by(NationalRole.ses_code)}
    def ses_rows(cargo,u):
        r=NationalRole.query.filter_by(ses_code=cargo).first()
        if not r:return {}
        return rows_for_role(r,u)
    def rows_for_role(r,u):
        rows=db.session.query(NationalStep,NationalMaterial).join(NationalMaterial,NationalStep.material_id==NationalMaterial.id).filter(NationalStep.role_id==r.id).options(defer(NationalMaterial.data)).order_by(NationalStep.ordinal).all()
        cps={x.step_id:x.pdf_id for x in NationalCopy.query.filter_by(user_id=u.id).all()}
        trashed={n for n, in db.session.execute(db.select(PDFTrash.pdf_id).where(PDFTrash.pdf_id.in_(list(cps.values())))).all()} if cps else set()
        e=db.session.get(NationalExam,r.exam_id)
        editions=dict(db.session.query(NationalCuratedEdition.material_id,NationalCuratedEdition.questions).filter(
            NationalCuratedEdition.material_id.in_([m.id for _,m in rows])).all())
        return {s.ordinal:dict(step=s,material=m,pdf_id=cps.get(s.id),trashed=cps.get(s.id) in trashed,
            curated_questions=editions.get(m.id),initial=bool(starter_content.get(e.key,m.subject,m.scope))) for s,m in rows}
    def catalog_groups():
        # One card per official competition page, even when the organizer
        # publishes separate opening notices for multiple education levels.
        records=db.session.execute(db.select(NationalExam.id,NationalExam.lead_id,NationalExam.title,
            NationalExam.board,NationalExam.deadline,NationalExam.state,
            db.func.count(db.distinct(NationalRole.id)).label("roles"),
            db.func.count(NationalStep.id).label("steps"),
            db.func.count(db.distinct(db.case((NationalMaterial.state=="pronto",NationalStep.id),else_=None))).label("ready"))
            .select_from(NationalExam).join(NationalLead,NationalLead.id==NationalExam.lead_id)
            .outerjoin(NationalRole,NationalRole.exam_id==NationalExam.id)
            .outerjoin(NationalStep,NationalStep.role_id==NationalRole.id)
            .outerjoin(NationalMaterial,NationalMaterial.id==NationalStep.material_id)
            .where(NationalLead.state=="aberto",NationalExam.state.notin_(("encerrado","substituído")))
            .group_by(NationalExam.id,NationalExam.lead_id,NationalExam.title,NationalExam.board,NationalExam.deadline,NationalExam.state)
            .order_by(NationalExam.title,NationalExam.id)).mappings().all()
        groups={}
        for row in records:
            try:
                if row["deadline"] and datetime.strptime(row["deadline"],"%d/%m/%Y").date()<br_today():continue
            except ValueError:continue
            gid=row["lead_id"]
            card=groups.setdefault(gid,dict(id=gid,title=row["title"],board=row["board"],roles=0,steps=0,ready=0,documents=0,deadline=row["deadline"],processing=False))
            card["roles"]+=row["roles"];card["steps"]+=row["steps"];card["ready"]+=row["ready"];card["documents"]+=1
            card["processing"]|=row["state"] in ("extraindo","parcial","conferir")
        return list(groups.values())
    def pending_for_catalog():
        # Only directly located official pages are displayed as "in review".
        # Never present an unverified news lead as an open competition.
        urls=[u for u,_,_ in sources.INITIAL_LEADS] if br_today()<=datetime(2027,2,1).date() else []
        return NationalLead.query.filter(db.or_(
            db.and_(NationalLead.url.in_(urls),NationalLead.state.in_(("pendente","a conferir"))),
            db.and_(NationalLead.state=="aberto sem edital",NationalLead.checked>=now()-timedelta(hours=24))
        )).order_by(NationalLead.id).limit(30).all()
    @bp.get("/pdfs/nacional/edital/<int:lid>")
    def contest_page(lid):
        require();lead=db.get_or_404(NationalLead,lid)
        exams=NationalExam.query.filter_by(lead_id=lead.id).filter(NationalExam.state.notin_(("encerrado","substituído"))).order_by(NationalExam.id).all()
        if not exams:abort(404)
        exam_ids=[e.id for e in exams]
        roles=NationalRole.query.filter(NationalRole.exam_id.in_(exam_ids)).order_by(NationalRole.name,NationalRole.id).all()
        counts={r[0]:dict(total=r[1],ready=r[2] or 0) for r in db.session.query(NationalStep.role_id,db.func.count(NationalStep.id),db.func.sum(db.case((NationalMaterial.state=="pronto",1),else_=0))).join(NationalRole,NationalRole.id==NationalStep.role_id).join(NationalMaterial,NationalMaterial.id==NationalStep.material_id).filter(NationalRole.exam_id.in_(exam_ids)).group_by(NationalStep.role_id)}
        chunks=NationalChunk.query.filter(NationalChunk.exam_id.in_(exam_ids)).count()
        done=NationalChunk.query.filter(NationalChunk.exam_id.in_(exam_ids),NationalChunk.state=="pronto").count()
        return render_template("national_motor.html",page="exam",exam=exams[0],documents=exams,group_title=lead.title,roles=roles,counts=counts,chunks=chunks,done=done)
    @bp.get("/pdfs/nacional")
    def home():
        require()
        # Display real status, never mock counts or unverified vacancies.
        exams=NationalExam.query.order_by(NationalExam.created.desc()).all()
        counts={r[0]:dict(total=r[1],ready=r[2] or 0) for r in db.session.query(NationalRole.exam_id,db.func.count(NationalStep.id),db.func.sum(db.case((NationalMaterial.state=="pronto",1),else_=0))).join(NationalStep,NationalStep.role_id==NationalRole.id).join(NationalMaterial,NationalMaterial.id==NationalStep.material_id).group_by(NationalRole.exam_id)}
        leads=NationalLead.query.filter(NationalLead.state!="aberto").order_by(NationalLead.checked.desc().nullslast(),NationalLead.id.desc()).limit(30).all()
        stats={"ready":NationalMaterial.query.filter_by(state="pronto").count(),"pending":NationalMaterial.query.filter_by(state="pendente").count(),"review":NationalMaterial.query.filter_by(state="conferir").count(),"leads":NationalLead.query.count(),"calls":count_calls(),"limit":calls_limit()}
        return render_template("national_motor.html",page="home",exams=exams,counts=counts,leads=leads,stats=stats,sources=NationalSource.query.order_by(NationalSource.key).all(),motor=db.session.get(NationalMotorState,1),enabled=enabled(),ai_enabled=ai_enabled())
    @bp.get("/pdfs/federais/<group>")
    def federal_page(group):
        require()
        exams=NationalExam.query.filter(NationalExam.key.in_([k for k,v in federal_catalog.BY_KEY.items() if v["group"]==group])).order_by(NationalExam.id).all()
        if not exams:abort(404)
        ids=[e.id for e in exams]
        roles=NationalRole.query.filter(NationalRole.exam_id.in_(ids)).order_by(NationalRole.exam_id,NationalRole.name).all()
        return render_template("national_motor.html",page="exam",exam=exams[0],documents=exams,group_title=federal_catalog.GROUPS[group],
            roles=roles,counts=curated_counts(ids),chunks=0,done=0,bb_exam=True,federal_group=group)
    @bp.get("/pdfs/nacional/concurso/<int:eid>")
    def exam_page(eid):
        require();e=db.get_or_404(NationalExam,eid)
        if e.key in federal_catalog.BY_KEY:return redirect(url_for("national_motor.federal_page",group=federal_catalog.BY_KEY[e.key]["group"]))
        roles=NationalRole.query.filter_by(exam_id=eid).order_by(NationalRole.name).all()
        counts={r[0]:dict(total=r[1],ready=r[2] or 0) for r in db.session.query(NationalStep.role_id,db.func.count(NationalStep.id),db.func.sum(db.case((NationalMaterial.state=="pronto",1),else_=0))).join(NationalRole,NationalRole.id==NationalStep.role_id).join(NationalMaterial,NationalMaterial.id==NationalStep.material_id).filter(NationalRole.exam_id==eid).group_by(NationalStep.role_id)}
        chunks=NationalChunk.query.filter_by(exam_id=eid).count();done=NationalChunk.query.filter_by(exam_id=eid,state="pronto").count()
        if e.key==bb_catalog.KEY:counts=curated_counts([eid])
        return render_template("national_motor.html",page="exam",exam=e,roles=roles,counts=counts,chunks=chunks,done=done,bb_exam=e.key==bb_catalog.KEY)
    @bp.get("/pdfs/nacional/cargo/<int:rid>")
    def role_page(rid):
        u=require();r=db.get_or_404(NationalRole,rid)
        if r.ses_code:return redirect(url_for("pdf_workspace.ses_cargo",cargo=r.ses_code))
        e=db.session.get(NationalExam,r.exam_id);rows=rows_for_role(r,u)
        return render_template("national_motor.html",page="role",exam=e,role=r,rows=rows,bb=bb_catalog.metadata(r.name) if e.key==bb_catalog.KEY and r.name in bb_catalog.ROLES else None,federal=federal_catalog.metadata(e.key,r.name),seedf_integrated=seedf_integrated.metadata() if e.key==seedf_integrated.KEY else None)
    @bp.get("/pdfs/nacional/cargo/<int:rid>/edital-verticalizado.pdf")
    def bb_vertical_pdf(rid):
        require();r=db.get_or_404(NationalRole,rid);e=db.session.get(NationalExam,r.exam_id)
        if e.key==seedf_integrated.KEY:
            return send_file(BytesIO(seedf_integrated.vertical_pdf()),mimetype="application/pdf",download_name="SEEDF_50_2026_Monitor_Apoio_edital_verticalizado.pdf")
        if e.key in federal_catalog.BY_KEY:
            meta=federal_catalog.metadata(e.key,r.name)
            if not meta:abort(404)
            return send_file(BytesIO(federal_catalog.vertical_pdf(e.key,r.name)),mimetype="application/pdf",download_name=meta["rid"]+"_edital_verticalizado.pdf")
        if e.key!=bb_catalog.KEY or r.name not in bb_catalog.ROLES:abort(404)
        name="BB_2022_001_"+("Comercial" if r.name==bb_catalog.COMMERCIAL else "Tecnologia")+"_edital_verticalizado.pdf"
        return send_file(BytesIO(bb_catalog.vertical_pdf(r.name)),mimetype="application/pdf",download_name=name)

    @bp.post("/pdfs/nacional/etapa/<int:sid>/abrir")
    def open_step(sid):
        u=require();s=db.get_or_404(NationalStep,sid);m=db.session.get(NationalMaterial,s.material_id)
        if not m:abort(404)
        e=db.session.get(NationalExam,m.exam_id)
        facts=starter_content.get(e.key,m.subject,m.scope)
        if m.state!="pronto" and not facts:abort(404)
        # The existing Nutricionista collection retains its original personal copy.
        role=db.session.get(NationalRole,s.role_id)
        if role.ses_code==20 and m.bundle_stage==s.ordinal:
            return redirect(url_for("pdf_workspace.nutrition_collection",stage=s.ordinal))
        db.session.execute(db.select(db.metadata.tables["user"].c.id).where(db.metadata.tables["user"].c.id==u.id).with_for_update()).first()
        copy=db.session.get(NationalCopy,(u.id,sid))
        if copy:
            if db.session.get(PDFTrash,copy.pdf_id):flash("Restaure sua cópia para recuperar suas marcações.");return redirect(back_for_step(s))
            return redirect(url_for("pdf_workspace.editor",pid=copy.pdf_id))
        raw=nutrition_library.pdf_for(m.bundle_stage) if m.bundle_stage else m.data
        if not raw and facts:
            raw=starter_content.pdf(dict(contest=e.title,board=e.board,subject=m.subject,topic=m.scope,scope=m.scope,
                source=e.official_pdf,format=learning.format_for(e.board)),facts)
        if not raw:abort(404)
        pages=len(PdfReader(BytesIO(raw)).pages)
        doc=StudyPDF(user_id=u.id,title=(f"{role.name} • Etapa {s.ordinal}: {m.subject} — {m.scope}")[:200],data=raw,pages=pages)
        db.session.add(doc);db.session.flush();db.session.add(NationalCopy(user_id=u.id,step_id=sid,pdf_id=doc.id));db.session.commit()
        return redirect(url_for("pdf_workspace.editor",pid=doc.id))

    @bp.get("/pdfs/nacional/etapa/<int:sid>/original")
    def original_step(sid):
        require();s=db.get_or_404(NationalStep,sid);m=db.session.get(NationalMaterial,s.material_id)
        if m.state!="pronto":abort(404)
        raw=nutrition_library.pdf_for(m.bundle_stage) if m.bundle_stage else m.data
        if not raw:abort(404)
        return send_file(BytesIO(raw),mimetype="application/pdf",download_name=f"apostila_etapa_{s.ordinal}.pdf")
    app.register_blueprint(bp)
    return {"start":start,"seed_ses":seed_ses,"seed_bb":seed_bb,"seed_federal":seed_federal,"seed_seedf_integrated":seed_seedf_integrated,"seed_seedf_df_materials":seed_seedf_df_materials,"seedf_integrated_card":seedf_integrated_card,"federal_cards":federal_cards,"bb_card":bb_card,"ses_rows":ses_rows,"ses_counts":ses_counts,"link_for_pdf":link_for_pdf,"personal_pdf_ids":personal_pdf_ids,"catalog_groups":catalog_groups,"pending_for_catalog":pending_for_catalog,"seed_official_leads":seed_official_leads,"check_lead":check_lead}
