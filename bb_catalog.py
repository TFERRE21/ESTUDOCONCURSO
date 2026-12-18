"""Curated historical BB 2022/001 program, mapped to original study stages.

Reference: official corrected edital, sections 2, 7 and Anexo III (pp. 33–35).
Not a claim about the contents, salary or dates of a future selection.
"""
import hashlib

KEY = hashlib.sha256(b"bb-selecao-externa-2022-001").hexdigest()
TITLE = "Banco do Brasil — Escriturário"
STATE = "preparação pré-edital"
BOARD = "Cesgranrio"
OFFICIAL_PDF = "https://www.bb.com.br/docs/portal/dipes/EditalSelExtern2022001.pdf"
OFFICIAL_PAGE = "https://www.bb.com.br/site/concurso-bb/convocacao-e-posse-de-novos-funcionarios/"
NOTICE = "Seleção Externa 2022/001 (publicada em 23/12/2022)"
DETAIL = "Programa histórico para preparação pré-edital. Inscrições da seleção anterior encerradas; datas, vagas, remuneração e programa de eventual novo concurso dependem de novo edital."
COMMERCIAL = "Escriturário — Agente Comercial"
TECHNOLOGY = "Escriturário — Agente de Tecnologia"

# Each line is a self-contained lesson; subdivide broad edital items
# without implying that the official document assigns weight to topics.
DISCIPLINES = {
    "Língua Portuguesa": [
        "Interpretação: tema, ideia central, inferência e finalidade",
        "Ortografia e acentuação conforme a norma-padrão",
        "Morfologia e funções das classes de palavras",
        "Crase: contextos obrigatórios, proibidos e facultativos",
        "Sintaxe: termos da oração, coordenação e subordinação",
        "Pontuação e efeitos de sentido",
        "Concordância do verbo e do nome",
        "Regência dos nomes e dos verbos",
        "Pronomes átonos: posição antes, depois e dentro do verbo",
    ],
    "Língua Inglesa": [
        "Leitura em inglês: vocabulário essencial, cognatos e contexto",
        "Gramática para leitura: verbos, pronomes, conectores e estruturas da frase",
        "Estratégias de interpretação: skimming, scanning e inferências",
    ],
    "Matemática": [
        "Conjuntos numéricos: inteiros, racionais e reais; operações",
        "Contagem: princípio multiplicativo e combinatória elementar",
        "Unidades e conversões do sistema de medidas",
        "Proporcionalidade: razões, repartição e regra de três",
        "Percentuais, acréscimos e reduções",
        "Lógica de proposições: conectivos, equivalências e tabelas-verdade",
        "Conjuntos e operações entre conjuntos",
        "Relações, domínio, imagem e funções polinomiais",
        "Funções de crescimento exponencial e logaritmos",
        "Matrizes e operações matriciais",
        "Determinantes e suas propriedades",
        "Resolução de sistemas de equações lineares",
        "Sequências e progressões aritméticas",
        "Progressões geométricas",
    ],
    "Atualidades do Mercado Financeiro": [
        "Digitalização dos bancos: desafios, tendências e transformação do SFN",
        "Canais bancários pela internet e por aplicativos móveis",
        "Open Banking e evolução para Open Finance",
        "Modelos digitais de negócio: fintechs, startups e big techs",
        "Intermediação financeira não bancária (shadow banking)",
        "Papel da moeda: troca, conta e reserva de valor",
        "Criptoativos, Bitcoin e registros distribuídos (blockchain)",
        "Plataformas de marketplace e correspondentes bancários",
        "Arranjos e instituições de pagamento",
        "Pix e funcionamento dos pagamentos instantâneos",
        "Relacionamento digital e segmentação de clientes",
    ],
    "Matemática Financeira": [
        "Valor do dinheiro ao longo do tempo: capital, taxas e regimes",
        "Fluxos de caixa, diagramas e equivalência de capitais",
        "Juros simples: principal, montante, juros, taxa e duração",
        "Juros compostos: principal, montante, juros, taxa e duração",
        "Amortização de empréstimos pelo sistema Price",
        "Amortização constante (SAC) e comparação com Price",
    ],
    "Conhecimentos Bancários": [
        "SFN: entidades reguladoras, fiscalização e instituições operadoras",
        "Organização dos mercados de moeda, crédito, capitais e câmbio",
        "Política monetária: instrumentos usuais e quantitative easing",
        "Selic, operações compromissadas e depósitos remunerados no BCB",
        "Finanças públicas: orçamento, dívida e papéis do Tesouro",
        "Meios de pagamento: cartões de débito e crédito; crédito ao consumidor",
        "Crédito rural e caderneta de poupança",
        "Capitalização, consórcio e previdência",
        "Produtos de investimento e seguros",
        "Mercado de capitais: instrumentos e participantes",
        "Câmbio: agentes autorizados e transações fundamentais",
        "Regimes cambiais e distinção entre câmbio nominal e real",
        "Efeitos do câmbio sobre comércio exterior",
        "Prêmio de risco, diferencial de juros e circulação internacional de capitais",
        "Mercado interbancário e operações de liquidez",
        "Tesouraria, serviços de varejo e recuperação de créditos",
        "Curva de rendimentos, juros de curto prazo e juros reais versus nominais",
        "Garantias pessoais: aval, fiança e garantia bancária",
        "Garantias reais: penhor mercantil, hipoteca e alienação fiduciária",
        "Prevenção à lavagem de dinheiro: Lei 9.613/1998, Circular 3.978/2020 e Carta Circular 4.001/2020",
        "Autorregulação do setor bancário e regras SARB",
        "Confidencialidade de operações financeiras — LC 105/2001",
        "Tratamento de dados pessoais e LGPD — Lei 13.709/2018",
        "Integridade e responsabilização anticorrupção — Lei 12.846/2013 e Decreto 11.129/2022",
        "Proteção cibernética bancária — Resolução CMN 4.893/2021",
        "Valores, moral, virtudes, ética profissional e gestão da ética; Código de Ética do BB",
        "Responsabilidade socioambiental: política institucional do BB",
        "ASG: sustentabilidade, financiamento responsável e mercado de empresas",
    ],
    "Conhecimentos de Informática": [
        "Windows 10 (32 e 64 bits) e Linux SUSE SLES 15 SP2",
        "Microsoft 365 Word: documentos, formatação e edição",
        "Microsoft 365 Excel: fórmulas, funções, tabelas e gráficos",
        "Microsoft 365 PowerPoint: produção de apresentações",
        "Segurança da informação: princípios e mecanismos de proteção",
        "Proteção do computador: USB, hardening, antimalware e firewall local",
        "Gestão de arquivos, diretórios, informações e aplicativos",
        "Redes, internet e intranet: conceitos, serviços e ferramentas",
        "Navegação e pesquisa: Edge 91 e Firefox 78 ESR",
        "E-mail, fóruns, grupos de discussão e wikis",
        "Redes sociais: Twitter, Facebook, LinkedIn, WhatsApp, YouTube, Instagram e Telegram",
        "Inteligência de negócios e sistemas de apoio à decisão",
        "Análise de dados: fundamentos",
        "Educação a distância: ambientes e recursos",
        "Multimídia: reprodução, formatos e ferramentas de som e vídeo",
        "Colaboração remota: Teams, Webex, Hangout, Drive e Skype",
    ],
    "Vendas e Negociação": [
        "Estratégia: mercado, concorrência, posicionamento, identidade e reputação",
        "Segmentação de mercados e perfis de clientes",
        "Proposta de valor e percepção de benefícios pelo cliente",
        "Jornada e experiência do cliente",
        "Aprendizado das organizações e sustentabilidade",
        "Serviços: intangíveis, inseparáveis, variáveis e perecíveis",
        "Qualidade e melhoria de processos de serviço",
        "Etapas da venda: preparação, abordagem e diagnóstico",
        "Negociação, objeções, fechamento e acompanhamento pós-venda",
        "Marketing digital: leads e inbound marketing",
        "Persuasão responsável: copywriting e gatilhos mentais",
        "Ética na atividade comercial e conduta do vendedor",
        "Padrões de excelência no atendimento",
        "Venda por canais digitais e remotos",
        "Decisão de compra, comportamento e negociação com consumidores",
        "Relacionamento com clientes — Resolução CMN 4.949/2021",
        "Ouvidorias financeiras — Resolução CMN 4.860/2020",
        "Acessibilidade e direitos da pessoa com deficiência — Lei 13.146/2015",
        "Direitos do consumidor e fornecedores — Lei 8.078/1990",
    ],
    "Probabilidade e Estatística": [
        "Leitura e construção de tabelas e gráficos",
        "Medidas de centro e posição: média, moda, mediana, mínimo e máximo",
        "Amplitude, quartis, variância, desvio padrão e dispersão relativa",
        "Variáveis aleatórias e leis de probabilidade",
        "Probabilidade condicionada e teorema de Bayes",
        "População, amostra e métodos de amostragem",
        "Variância, covariância e correlação linear",
        "Distribuição binomial",
        "Distribuição normal",
        "Fundamentos de inferência estatística",
    ],
    "Tecnologia da Informação": [
        "Aprendizado de máquina: fundamentos e avaliação de modelos",
        "Algoritmos supervisionados e não supervisionados; processamento de linguagem natural",
        "Fundamentos de bancos de dados e SGBDs",
        "Modelo entidade-relacionamento e modelagem conceitual",
        "Modelo relacional e normalização",
        "SQL: padrão 2008, consultas e manipulação de dados",
        "PostgreSQL: fundamentos, objetos e consultas",
        "NoSQL: chave-valor, documentos, colunas e grafos",
        "MongoDB: documentos, coleções e operações",
        "Data warehouse e modelagem multidimensional",
        "Big data: pilares, preparação e visualização de dados",
        "Android API 30: desenvolvimento com Java e Kotlin",
        "iOS com Swift e Xcode 10",
        "Aplicativos multiplataforma com React Native 0.59",
        "Complexidade e busca linear ou binária em arrays",
        "Algoritmos de ordenação: bubble, selection e insertion sort",
        "Estruturas lineares: listas encadeadas, pilhas e filas",
        "Árvores binárias: conceitos e operações fundamentais",
        "Automação e configuração com Ansible",
        "Java SE 11: linguagem, objetos e APIs",
        "Java EE 8: fundamentos de aplicações empresariais",
        "TypeScript 4.0: tipos, funções e classes",
        "Python 3.9: linguagem aplicada a dados, ML e analytics",
        "NumPy e Pandas: arrays e preparação de dados tabulares",
        "SciPy e Matplotlib: computação científica e gráficos",
        "Scikit-learn: preparação, treinamento e avaliação de modelos",
    ],
    "Redação": [
        "Texto dissertativo-argumentativo: tema, tese e organização",
        "Argumentação coerente, coesão e progressão textual",
        "Norma-padrão, revisão e causas de nota zero na prova de redação",
        "Prática de redação: proposta inédita, planejamento e critérios de autocorreção",
    ],
}
BASIC = [("Língua Portuguesa", 10, 15), ("Língua Inglesa", 5, 5),
         ("Matemática", 5, 7.5), ("Atualidades do Mercado Financeiro", 5, 5)]
SPECIFIC = {
    COMMERCIAL: [("Matemática Financeira", 5, 7.5), ("Conhecimentos Bancários", 10, 15),
                 ("Conhecimentos de Informática", 15, 22.5), ("Vendas e Negociação", 15, 22.5)],
    TECHNOLOGY: [("Probabilidade e Estatística", 5, 7.5), ("Conhecimentos Bancários", 5, 7.5),
                 ("Tecnologia da Informação", 35, 52.5)],
}
ROLES = tuple(SPECIFIC)

def stages(role):
    result = []
    for section, matrix in (("Conhecimentos básicos", BASIC), ("Conhecimentos específicos", SPECIFIC[role]),
                            ("Redação — preparação complementar (item 7.3)", [("Redação", 0, 0)])):
        for subject, _, _ in matrix:
            for scope in DISCIPLINES[subject]:
                result.append(dict(subject=subject, scope=scope, section=section))
    return result

def metadata(role):
    return dict(notice=NOTICE, official_pdf=OFFICIAL_PDF, official_page=OFFICIAL_PAGE,
                basic=BASIC, specific=SPECIFIC[role], role=role, role_count=len(stages(role)),
                detail=DETAIL, salary="R$ 3.622,23", vacancies=2000, reserve=1000)

def vertical_pdf(role):
    """Printable original syllabus crosswalk, independent of the AI provider."""
    from io import BytesIO
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    metadata(role)  # validate role
    out=BytesIO()
    ink=colors.HexColor("#183049"); green=colors.HexColor("#17654e")
    doc=SimpleDocTemplate(out,pagesize=A4,rightMargin=40,leftMargin=40,topMargin=42,bottomMargin=42,
                          title=TITLE+" — "+role,author="EstudoConcurso")
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle("BBTopic",fontName="Helvetica",fontSize=10,leading=14,textColor=ink,spaceAfter=4))
    styles.add(ParagraphStyle("BBHeading",fontName="Helvetica-Bold",fontSize=13,leading=17,textColor=green,spaceBefore=12,spaceAfter=5,keepWithNext=True))
    story=[]
    def p(t,style="BBTopic"):story.append(Paragraph(escape(str(t)),styles[style]))
    p("EstudoConcurso | Edital verticalizado","Title")
    p(TITLE+" — "+role,"Heading2")
    p(NOTICE+" · "+BOARD)
    p(DETAIL)
    p("Ensino médio | 30 horas semanais | regime CLT | remuneração inicial no edital: R$ 3.622,23.")
    p("Por área: 2.000 vagas imediatas e 1.000 em cadastro de reserva. Inscrições anteriores: 23/12/2022 a 06/03/2023; prova em 23/04/2023; resultado final em 14/07/2023.")
    p("Prova histórica: 70 questões de cinco alternativas, 100 pontos; 5 horas incluindo redação. Exigia-se pelo menos metade dos pontos no total e em cada bloco; nenhum componente podia ser zerado. Redação eliminatória, mínimo 70/100.")
    p("Matriz de prova e pesos","BBHeading")
    table=[["Disciplina","Questões","Pontos / 100"]]
    for subject,q,points in BASIC+SPECIFIC[role]:
        table.append([subject,str(q),str(points).replace(".",",")])
    table.extend([["Total objetiva","70","100"],["Redação (eliminatória)","1 texto","70/100 mínimo"]])
    t=Table(table,colWidths=[295,65,105],repeatRows=1,hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),green),("TEXTCOLOR",(0,0),(-1,0),colors.white),("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"),("FONTNAME",(0,1),(-1,-1),"Helvetica"),("FONTSIZE",(0,0),(-1,-1),9),("VALIGN",(0,0),(-1,-1),"MIDDLE"),("ALIGN",(1,0),(-1,-1),"CENTER"),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#eef3f5")]),("BOTTOMPADDING",(0,0),(-1,-1),7),("TOPPADDING",(0,0),(-1,-1),6)]))
    story.append(t)
    p("Fonte oficial: "+OFFICIAL_PDF)
    p("Cronologia: "+OFFICIAL_PAGE)
    p("Roteiro autoral de "+str(len(stages(role)))+" etapas. A ordem e a subdivisão são pedagógicas; não representam pesos oficiais por assunto. Os quatro passos de redação são complemento do item 7.3.","BBTopic")
    last=None
    for n,row in enumerate(stages(role),1):
        group=(row["section"],row["subject"])
        if group!=last:
            p(row["section"]+" | "+row["subject"],"BBHeading")
            last=group
        p("%03d.  [  ]  "%n+row["scope"])
    def footer(canvas,d):
        canvas.setFont("Helvetica",8);canvas.setFillColor(ink)
        canvas.drawString(40,22,"EstudoConcurso • Base histórica BB 2022/001")
        canvas.drawRightString(A4[0]-40,22,str(d.page))
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return out.getvalue()
