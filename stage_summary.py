"""Read-only consolidation of legacy activity rows; overrides are stored separately."""
import hashlib
import json
from types import SimpleNamespace
from calendar import monthrange

def monthly_review(day):
    if not day:return None
    year=day.year+(day.month==12)
    month=day.month%12+1
    return day.replace(year=year,month=month,day=min(day.day,monthrange(year,month)[1]))

def summarize_stages(stage_members,entries,overrides,reviewed):
    summaries={}
    for n,ids in stage_members.items():
        original=[entries[i] for i in ids if i in entries]
        dates=[e.studied_on for e in original if e.studied_on]
        latest=max(dates,default=None)
        latest_rows=[e for e in original if e.studied_on==latest and latest is not None]
        due=monthly_review(latest)
        legacy_review_done=bool(due and latest_rows and all((e.activity_id,due) in reviewed for e in latest_rows))
        override=overrides.get(n)
        if override:
            s=SimpleNamespace(**{k:getattr(override,k) for k in ("status","studied_on","questions","correct","scored","minutes","notes","review_on","updated")})
            s.version="stage:"+override.updated.isoformat()
            s.review_done=(ids[0],s.review_on) in reviewed or (s.review_on==due and legacy_review_done)
        else:
            completed=sum(e.status=="Concluído" for e in original)
            touched=any(e.status!="Pendente" or e.studied_on or e.questions is not None or e.minutes is not None or e.notes for e in original)
            questions=sum(e.questions or 0 for e in original) if any(e.questions is not None for e in original) else None
            correct=sum(e.correct or 0 for e in original if e.questions is not None) if any(e.correct is not None for e in original) else None
            scored=sum(e.questions or 0 for e in original if e.correct is not None)
            minutes=sum(e.minutes or 0 for e in original) if any(e.minutes is not None for e in original) else None
            notes="\n\n".join(dict.fromkeys(e.notes for e in original if e.notes))
            # Keep all original notes in the history even if the aggregate exceeds the editor limit.
            s=SimpleNamespace(status="Concluído" if completed==len(ids) else "Em andamento" if touched else "Pendente",
                studied_on=latest,questions=questions,correct=correct,scored=scored,minutes=minutes,notes=notes,
                review_on=due,updated=max((e.updated for e in original if e.updated),default=None))
            revision=[(e.activity_id,e.updated.isoformat() if e.updated else "",e.status,str(e.studied_on),e.questions,e.correct,e.minutes,e.notes) for e in original]
            s.version="legacy:"+hashlib.sha256(json.dumps(revision,ensure_ascii=False).encode()).hexdigest()
            s.review_done=(ids[0],due) in reviewed or legacy_review_done
        s.activity_id=ids[0]
        s.stage=n
        s.has_override=bool(override)
        s.original=original
        summaries[n]=s
    return summaries

def stage_metrics(summaries,today):
    rows=list(summaries.values())
    total=sum(e.questions or 0 for e in rows)
    correct=sum(e.correct or 0 for e in rows)
    scored=sum(e.scored or 0 for e in rows)
    completed=sum(e.status=="Concluído" for e in rows)
    due=sum(bool(e.review_on and e.review_on<=today and not e.review_done) for e in rows)
    first=next((e for e in rows if e.status!="Concluído"),None)
    return dict(completed=completed,stage_completed=completed,total=total,correct=correct,scored=scored,
        percent=round(100*correct/scored,1) if scored else None,due=due,
        first=first.activity_id if first else None,first_sequence=first.stage if first else None)
