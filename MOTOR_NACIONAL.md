# Motor nacional de apostilas
Acesso: Biblioteca PDF > Motor nacional (`/pdfs/nacional`). O menu lateral também tem atalho.
O serviço é independente das anotações e do cadastro pessoal: originais são públicos para contas autenticadas e a primeira abertura cria uma cópia individual protegida pelo editor existente. Não há alteração/exclusão de dados antigos.

## Operação
- Inicialização: somente no servidor PostgreSQL, em thread de fundo e com advisory lock único. Um ciclo a cada 180 s, sem web request do aluno. Reinícios preservam a fila e os originais.
- O programa já versionado da SES-DF é semeado uma vez: todos os 25 cargos, com reaproveitamento por identidade do assunto e escopo. Os 48 PDFs de Nutrição permanecem intactos; 654 vínculos de etapas dos 1.179 existentes usam os originais já autorais.
- Índices de bancas: Quadrix, Cebraspe, FGV, AOCP, IBFC e Vunesp. PCI é somente pista de descoberta, jamais fonte de apostila ou conteúdo programático. Outros domínios oficiais permitidos podem ser descobertos por links; sem afirmar cobertura integral do país. Coleta respeita robots.txt e limites de tamanho, não usa páginas protegidas, não contorna bloqueios.
- Só usa PDF de fonte oficial e inscrição confirmada por intervalo explícito de datas da página/documento. Links sem comprovação, PDF digitalizado sem texto, documentos com retificação complexa ou extração ambígua ficam para conferência. Não inventa vagas, salário ou datas.
- Extração em trechos com citações literais verificadas dentro do documento; cargos/assuntos não comprovados não são assumidos. O estado "parcial" sinaliza trechos não aproveitados. Pode haver omissões; confira sempre com o edital e retificações.
- Uma apostila autoral por assunto/escopo idêntico *dentro da mesma versão de edital*, não uma cópia por cargo. Contém explicação simples, teoria, exemplos, pegadinhas, revisão e oito questões inéditas comentadas. Validação estrutural automática, sem certificação de acurácia por professor. PDF com fonte e aviso de conferência.
- A IA é somente Groq, com a chave e modelo já configurados. Não ativa cobrança, não usa OpenAI ou login ChatGPT. O mecanismo não consegue verificar o plano de cobrança Groq: manter a conta no plano gratuito é necessário. Uma chamada reservada por requisição; sem fallback automático para modelos pagos. Cota/credencial recusada pausa novas gerações por 24h. A contagem também entra no limite global da IA.
- Monitorar fila, chamadas do dia, fontes, erros e progresso no painel. Não há promessa de cobertura completa ou prazo fixo. A velocidade depende das cotas e do volume de editais.

## Configuração
Variáveis de ambiente (também em compose.yaml):
- AUTO_CONTENT_ENABLED=1 — coleta, fila e geração; 0 desativa worker.
- AUTO_CONTENT_GROQ_ENABLED=1 — usa Groq existente; 0 pausa apenas IA.
- AUTO_CONTENT_DAILY_LIMIT=12 — chamadas automáticas por dia UTC, máximo 50, respeitando o limite global existente.
- AUTO_CONTENT_INTERVAL_SECONDS=180 — intervalo entre ciclos, mínimo 120.
- AI_PROVIDER=groq, GROQ_API_KEY e GROQ_MODEL — valores existentes. Nunca colocar chave no Git.

Testes locais sem rede: python -m unittest test_national_content -v.
Teste de integração em SQLite isolado: python -m unittest test_national_motor -v. O executor automático não roda em SQLite.
