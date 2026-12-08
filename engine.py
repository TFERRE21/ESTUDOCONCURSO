def level(total, correct, unique=0, reviewed=False, diverse=False):
    if not total: return "Não iniciado"
    p=100*correct/total
    if unique<5 or p<50: return "Iniciante"
    if unique<10 or p<70: return "Básico"
    if unique<15 or p<80: return "Intermediário"
    if unique<20 or p<90: return "Avançado"
    if p>=95 and unique>=30 and reviewed and diverse: return "Domínio comprovado"
    return "Especialista"

def advance(streak, stage, correct):
    streak=streak+1 if correct else 0
    return (0,stage+1) if streak==5 else (streak,stage)
