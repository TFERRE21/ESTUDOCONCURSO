# EstudoConcurso

Plataforma de preparação para concursos. Primeira versão: Flask, PostgreSQL, interface responsiva e treinamento adaptativo.

## Implantação
Copie `.env.example` para `.env`, configure uma SECRET_KEY aleatória e senha do banco, execute `docker compose up -d --build`. A aplicação responde na porta 5000. Use HTTPS no proxy reverso e habilite COOKIE_SECURE=1.

Os dados ficam no volume PostgreSQL; não use `docker compose down -v` em produção.

Questões iniciais são autorais, não questões oficiais. Conteúdos pré-edital são estimativas. A integração de IA exige OPENAI_API_KEY. Não há garantia de aprovação.


## VPS com runtime Python (orientação anterior; veja a configuração atual ao final)

O runtime do painel pode executar o app diretamente e não iniciar o PostgreSQL do compose. A opção padrão usa `/app/instance/estudo.sqlite3`; esse diretório deve ser gravável. Isso, por si só, não garante persistência entre releases.

Para preservar o histórico, configure um volume persistente do painel, montado, por exemplo, em `/data`, e use `DATA_DIR=/data`. O diretório deve existir e ser gravável pelo usuário da aplicação. Mantenha `SECRET_KEY` igual entre deploys. Antes de trocar de diretório, identifique o arquivo de banco que contém os dados reais (inclusive nas releases anteriores, se necessário). Com os processos da aplicação parados, faça um backup consistente em um destino novo:

```sh
python storage.py /app/instance/estudo.sqlite3 /data/estudo.sqlite3
```

Não execute se o destino já contiver um banco: preserve ambos e confira os registros antes de decidir qual usar. O script não sobrescreve arquivos. Configure DATA_DIR somente após conferir o backup. Para uma instalação realmente nova, sem dados anteriores, autorize a criação inicial com ALLOW_NEW_DATABASE=1 e remova essa autorização após a primeira inicialização. Não use essa opção para solucionar perda de dados.

Alternativamente, configure DATABASE_URL para PostgreSQL persistente. A troca para PostgreSQL não transfere automaticamente o histórico SQLite; migre e valide os dados antes da troca.

Comando de execução recomendado, se a porta 5000 corresponder à configuração do painel:

```sh
python -m gunicorn --bind 0.0.0.0:5000 --workers 1 --threads 4 app:app
```

Após o deploy, confira /health, login, registros anteriores e persistência após reinicialização.


## Professor IA e pesquisa de concursos

A aula de hífen inclui teoria autoral e 24 itens de certo/errado, oito por dificuldade, sem depender de API. Os demais assuntos podem receber aulas e exercícios gerados sob demanda; o material é salvo no banco. Questões geradas são autorais e não oficiais. Confira a legislação vigente e o formato do edital: Quadrix e Cebraspe usam aqui certo/errado como referência, e outras bancas recebem alternativas A–E como referência.

Configure no ambiente da VPS (não no Git):
- OPENAI_API_KEY: chave de API de projeto.
- OPENAI_MODEL: modelo com suporte a Responses API e saída JSON (padrão gpt-4.1-mini).
- OPENAI_SEARCH_MODEL: modelo compatível com web_search (opcional).
- AI_DAILY_USER_LIMIT: padrão 15.
- AI_DAILY_GLOBAL_LIMIT: padrão 50.

A pesquisa é acionada pelo estudante e mostra as fontes retornadas; ainda não cadastra automaticamente resultados nem executa um robô periódico. A API tem cobrança separada da assinatura ChatGPT. Não exponha chaves no navegador. Limite gastos no projeto de API.

O endpoint /health indica se há configuração explícita de armazenamento e de IA, sem expor credenciais; storage_configured não comprova que o volume é persistente. Mantenha SECRET_KEY estável e recupere o banco anterior antes de ativar DATA_DIR. O login retorna à página solicitada, e a questão pendente permanece a mesma ao recarregar enquanto a sessão estiver válida.


## Modo gratuito (atual)

O provedor padrão agora é Groq. Configure AI_PROVIDER=groq, GROQ_API_KEY e GROQ_MODEL=openai/gpt-oss-120b. Crie uma chave em https://console.groq.com/keys e mantenha a conta no plano Free. As cotas podem mudar e não há fallback automático para a OpenAI paga. Para voltar voluntariamente à OpenAI, configure AI_PROVIDER=openai.

A pesquisa de concursos usa uma consulta pública de notícias RSS, independente do provedor de IA, e oferece links para consulta oficial. Os resultados são pistas de descoberta, não confirmação de edital ou inscrições. Se o serviço estiver indisponível, os links de consulta continuam disponíveis. O catálogo não é preenchido automaticamente por essa pesquisa. Nenhuma chamada paga de IA é usada para pesquisar concursos.

As aulas existentes e os dados do aluno são preservados. Não é necessário alterar SECRET_KEY, DATA_DIR nem o banco para trocar o provedor.


## Centro de estudos inteligente

Acesse /study-center ou os atalhos em cada conteúdo do edital. Inclui tutor contextual, diagnóstico de erros, resumos e mapas mentais textuais, correção pedagógica de redação, plano por matéria baseado no progresso, estruturação assistida de trechos do edital, flashcards e transcrição pelo Whisper Large V3 Turbo (Groq). Os materiais e cartões são persistidos por usuário. A revisão espaçada usa intervalos de 1, 2, 4, 8, 16, 32 e 60 dias; cartões difíceis voltam em 10 minutos. A leitura em voz alta usa o navegador e não consome a API de texto.

O usuário deve autorizar o envio do texto/áudio e contexto de estudo. O áudio não é armazenado pela aplicação; a transcrição fica no histórico. A estruturação do edital é uma proposta textual para conferência, não publicação automática. Questões externas devem ser coladas com seu enunciado; links são referências, não são baixados automaticamente. O plano não inventa pesos oficiais. A chave GROQ_API_KEY existente é suficiente; mantenha o plano gratuito e os limites. Não há fallback automático pago.

Depois do redeploy, teste /health, /contest-search e /study-center; confirme a geração real, revisão dos cartões e persistência do histórico.


## Proteção da conta e diagnóstico de persistência (orientação anterior de volume substituída pela configuração atual abaixo)

A sessão assinada agora é vinculada à identidade da conta e ao hash da senha, além do ID. Sessões criadas antes desta mudança exigem um novo login uma única vez. A opção Manter conectado permanece válida por 30 dias; a mesma SECRET_KEY precisa ser preservada entre releases.

Consulte /health: storage_mode=sqlite_release_directory indica banco no diretório da aplicação, potencialmente descartável. sqlite_volume_configured indica DATA_DIR definido, mas não comprova que o painel montou um volume persistente. PostgreSQL também exige armazenamento durável no servidor de banco.

Antes de outro redeploy, faça backup da base que contém o cadastro original, localize os volumes/releases anteriores se necessário e confirme qual arquivo possui os estudos. Monte um volume persistente gravável (por exemplo /data), copie a base com o comando storage.py documentado acima, sem sobrescrever outro banco, e configure DATA_DIR=/data. Somente após validar a cópia, configure REQUIRE_PERSISTENT_STORAGE=1 e remova ALLOW_NEW_DATABASE se estiver presente. Essa proteção recusa o SQLite padrão quando DATA_DIR e DATABASE_URL não estão configurados. Não habilite antes da migração, pois a aplicação pode recusar a inicialização.

Mantenha COOKIE_SECURE=1 no endereço HTTPS, SECRET_KEY original e as variáveis Groq. Não envie senhas ou chaves em logs. A mudança de código não recupera registros de volumes que já foram apagados.

Validação após redeploy: entre com a conta existente (não cadastre novamente), abra um concurso conhecido, confira as marcações, verifique /health e teste a permanência dos registros após reiniciar. Faça backup antes de testar outro redeploy.


## Configuração atual do armazenamento — runtime standalone

DATA_DIR, REQUIRE_PERSISTENT_STORAGE e ALLOW_NEW_DATABASE deixaram de controlar a escolha do banco SQLite. O aplicativo prioriza DB_HOST (PostgreSQL) ou DATABASE_URL; sem ambos, utiliza o caminho original /app/instance/estudo.sqlite3. Um DATA_DIR inexistente não impede mais a inicialização. A mudança não migra bancos nem apaga arquivos. Um banco padrão ausente poderá ser criado automaticamente; se os registros anteriores desaparecerem, interrompa novos cadastros e procure o banco original ou backups.

Para persistência real, configure DATABASE_URL com o banco existente em armazenamento durável (SQLite com caminho absoluto efetivamente montado, ou PostgreSQL após migração validada). Preserve SECRET_KEY. O diretório padrão da aplicação pode ser substituído pelo painel, portanto não garante durabilidade. O endpoint /health informa o modo efetivamente escolhido, sem expor credenciais.


## EstudoConcurso pessoal — usar sua franquia ChatGPT

Integração experimental Sign in with ChatGPT, exclusiva da instalação local do
proprietário. O site compartilhado da VPS continua com a configuração existente.
Não configure AI_PROVIDER=chatgpt_plan no deploy público. A integração de sites
remotos depende da elegibilidade e autorização da OpenAI.

Documentação oficial:
- https://developers.openai.com/siwc/token-sharing-open-source
- https://developers.openai.com/siwc/token-sharing-open-source/models-and-inference
- https://openai.com/policies/sign-in-with-chatgpt-terms/

### Windows

1. Instale Python 3.12 ou 3.13. Baixe o código do repositório em uma pasta pessoal.
2. Execute EstudoConcurso-ChatGPT.bat. Escolha 1 (Conectar conta ChatGPT).
3. Autorize no navegador oficial e selecione um modelo oferecido à conta.
   Configure os limites da aplicação em https://chatgpt.com/settings/usage antes
   de gerar conteúdo. Para não consumir créditos extras, desabilite seu uso
   nas configurações do ChatGPT. O aplicativo não compra créditos, não usa
   chave de API e não troca para provedor pago ao atingir limites.
4. Escolha 2 (Abrir plataforma pessoal), informe seu e-mail de proprietário
   e acesse http://127.0.0.1:5000. Cadastre a conta local, se ainda não existir.
5. Use o Professor IA e os recursos de geração de aula e exercícios já disponíveis
   no catálogo. A Central de Questões continua desativada.

Alternativamente, instale requirements-chatgpt-local.txt em ambiente virtual e
execute python run_chatgpt_local.py connect e python run_chatgpt_local.py serve.
Para encerrar a conexão, pare a plataforma e execute
python run_chatgpt_local.py disconnect. Para reautorizar uma conta registrada,
consulte accounts e use connect --account ID.

O armazenamento de autorização fica criptografado na pasta pessoal
~/.estudoconcurso-personal, com a chave guardada pelo cofre do sistema operacional.
A edição local só aceita loopback e o proprietário configurado. O banco local
local-study.sqlite3 é separado do PostgreSQL da VPS. Não existe sincronização
automática ou migração neste ajuste. Não copie credenciais para o GitHub,
não publique a porta local e não compartilhe a assinatura com outros usuários.
Se o cofre seguro não estiver disponível, a conexão é recusada.

O login real, o catálogo de modelos e a geração dependem da autorização da
OpenAI e precisam ser testados na conta do proprietário. O fluxo não permite
transcrição por áudio. O gerador automático completo de apostilas por edital
não faz parte deste ajuste: o novo provedor atende às funções de IA já existentes.
