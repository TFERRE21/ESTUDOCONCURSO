from flask import Blueprint, request, render_template, redirect, abort
from urllib.parse import urlsplit
from sqlalchemy import func

def priority(official=None,incidence=None,difficulty=None,pending=None,review=None):
    pairs=[(35,official),(25,incidence),(25,difficulty),(10,pending),(5,review)]
    valid=[(w,v) for w,v in pairs if v is not None]
    return round(sum(w*max(0,min(100,v)) for w,v in valid)/sum(w for w,v in valid)) if valid else None

def install(app,db,require,Topic,Question,Attempt,Progress,allowed_topic,now):
    bp=Blueprint("recovery",__name__)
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
    @bp.route("/recovery",methods=["GET","POST"])
    def index():
        u=require()
        if request.method=="POST":
            title=request.form.get("title","").strip()
            if not title or len(title)>200:abort(400)
            link=request.form.get("link","").strip()
            if link:
                parsed=urlsplit(link)
                if parsed.scheme not in ("http","https") or not parsed.hostname or parsed.username or parsed.password or len(link)>1000:abort(400)
            tid=request.form.get("topic_id",type=int)
            if tid:
                allowed_topic(tid);db.get_or_404(Topic,tid)
            db.session.add(Difficulty(user_id=u.id,topic_id=tid,title=title,link=link,statement=request.form.get("statement","")[:20000],answer=request.form.get("answer","")[:4000],reasoning=request.form.get("reasoning","")[:10000]))
            db.session.commit()
            return redirect("/recovery")
        rows=Difficulty.query.filter_by(user_id=u.id).order_by(Difficulty.id.desc()).all()
        errors=db.session.query(Topic.name,Topic.id,func.count(Attempt.id)).join(Question,Question.topic_id==Topic.id).join(Attempt,Attempt.question_id==Question.id).filter(Attempt.user_id==u.id,Attempt.correct==False).group_by(Topic.id,Topic.name).order_by(func.count(Attempt.id).desc()).all()
        return render_template("recovery.html",rows=rows,errors=errors,topics=errors)
    @bp.post("/recovery/<int:did>")
    def update(did):
        u=require();d=db.get_or_404(Difficulty,did)
        if d.user_id!=u.id:abort(404)
        status=request.form.get("status")
        if status not in ("Em recuperação","Em treinamento","Aguardando revisão","Dificuldade superada"):abort(400)
        d.status=status;d.notes=request.form.get("notes","")[:20000]
        db.session.commit();return redirect("/recovery")
    app.register_blueprint(bp)
