"""Original concise primers: one real lesson per historical BB study stage.
The motor separately generates the deeper eight-question handouts. No API calls
are required to read these PDFs, and the first-version personal copy is immutable.
"""
from pathlib import Path
import random
import hashlib
import bb_catalog
import federal_catalog
import national_content

def load():
    result={};subject=None
    for line in (Path(__file__).parent/"data/bb_lessons.txt").read_text(encoding="utf8").splitlines():
        if line.startswith("# "):subject=line[2:];result[subject]=[]
        elif line.strip():result[subject].append(tuple(line.split("|")))
    assert set(result)==set(bb_catalog.DISCIPLINES)
    lessons={}
    for subject,topics in bb_catalog.DISCIPLINES.items():
        assert len(result[subject])==len(topics),subject
        for topic,facts in zip(topics,result[subject]):
            assert len(facts)==3 and all(len(x)>20 for x in facts),(subject,topic,facts)
            lessons[subject,topic]=facts
    return lessons
BB=load()
def federal_starters():
    facts={}
    for line in (Path(__file__).parent/"data/federal_primers.txt").read_text(encoding="utf8").splitlines():
        if line.strip():
            name,*parts=line.split("|")
            assert len(parts)==3,name
            facts[name]=tuple(parts)
    result={}
    for slug,exam in federal_catalog.EXAMS.items():
        for rid in exam["roles"]:
            seen=set()
            for row in federal_catalog.stages(rid):
                subject=row["subject"]
                if subject not in seen and subject in facts:
                    # An introduction to the first part of each discipline,
                    # not certification of all subitems in a combined stage.
                    result[federal_catalog.key(slug),subject,row["scope"]]=facts[subject]
                seen.add(subject)
    return result
FEDERAL=federal_starters()
def get(exam_key,subject,scope):
    if exam_key==bb_catalog.KEY:return BB.get((subject,scope))
    # Conservative exact match: interpretation primer only when the program
    # describes precisely this topic (no wider combined syllabus).
    return FEDERAL.get((exam_key,subject,scope))

def lesson(ctx,facts):
    theory,example,trap=facts
    rng=random.Random(int(hashlib.sha256(ctx["topic"].encode()).hexdigest(),16))
    statements=[(theory,True),(example,True),(trap,False)]
    rng.shuffle(statements)
    roman=("I","II","III")
    correct=" e ".join(roman[i] for i,s in enumerate(statements) if s[1])
    if ctx["format"]=="CE":
        questions=[dict(statement=claim,options=[],answer="C" if truth else "E",explanation=theory+" "+example) for claim,truth in statements]
    else:
        choices=["Apenas "+correct,"Apenas I","Apenas II","Apenas III","I, II e III"]
        rng.shuffle(choices)
        questions=[dict(statement="Analise as proposições: "+"\n"+"\n".join(f"{n}. {s[0]}" for n,s in zip(roman,statements))+"\nAssinale a alternativa que contém somente proposições corretas.",
             options=choices,answer="ABCDE"[choices.index("Apenas "+correct)],explanation="Corretas: "+correct+". A proposição restante é uma generalização incorreta. "+theory+" "+example)]
    return dict(simple=[theory],theory=[theory],examples=[example],traps=["Atenção: a afirmação a seguir está errada: "+trap,"Correção: "+theory],review=[theory,example],questions=questions)
def pdf(ctx,facts):
    return national_content.pdf_bytes({**ctx,"initial":True},lesson(ctx,facts))
