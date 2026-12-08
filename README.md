# EstudoConcurso

Plataforma de preparação para concursos. Primeira versão: Flask, PostgreSQL, interface responsiva e treinamento adaptativo.

## Implantação
Copie `.env.example` para `.env`, configure uma SECRET_KEY aleatória e senha do banco, execute `docker compose up -d --build`. A aplicação responde na porta 8080. Use HTTPS no proxy reverso e habilite COOKIE_SECURE=1.

Os dados ficam no volume PostgreSQL; não use `docker compose down -v` em produção.

Questões iniciais são autorais, não questões oficiais. Conteúdos pré-edital são estimativas. A integração de IA exige OPENAI_API_KEY. Não há garantia de aprovação.
