# Prompt bruto — PRD do SGE (template Imersão IA para Devs)

> Gerado a partir de auditoria real do código em 2026-12-13. Este arquivo é o
> insumo do workflow spec-driven: prompt bruto → refinamento → PRD.md → sprints.

# Sobre o SGE

SGE (Sistema de Gestão de Estoque) é um sistema Django 5.1.5 para controle de
estoque de pequenos negócios, pronto para ser vendido como produto. Hoje ele já
está em produção local (Docker) e atende a operação básica: cadastrar marcas,
categorias, fornecedores e produtos; registrar entradas (compras) e saídas
(vendas); e visualizar um dashboard com métricas e um painel de insights
gerados por IA (Claude Opus 5.5) a partir de um snapshot limitado do banco.

O dono do produto quer transformá-lo em um produto comercializável para
pequenos negócios no Brasil (incluindo cidades do interior da Bahia), o que
exige: qualidade de engenharia (testes), integridade de dados (estoque nunca
negativo), controle de acesso por perfis, relatórios úteis e caminho claro de
deploy em produção. Idioma da interface e das mensagens: pt-BR (código e
identificadores em inglês).

# Sobre Arquitetura e Código

Estado real do código (auditado):

- Django 5.1.5, DRF 3.15.2 + SimpleJWT 5.4.0, python-dotenv, anthropic SDK 2.3.0.
- Banco: SQLite no dev; PostgreSQL 15 em docker-compose (serviço `sge_db`).
  Settings alternam automaticamente por `DB_HOST`; entrada `dev` do DATABASES
  é apenas alias SQLite.
- Autenticação padrão do Django (não é custom user). Login/logout HTML em
  `/login/`, `/logout/`. JWT via `authentication/urls.py` em
  `api/v1/authentication/token/` (obtain/refresh/verify).
- 6 apps de domínio com layout idêntico: `brands`, `categories`, `suppliers`,
  `products`, `inflows`, `outflows` — cada um com `models.py`, `forms.py`,
  `views.py`, `serializer.py`, `urls.py`, `templates/<model>_<action>.html`.
- Views HTML: CBV genéricas + `LoginRequiredMixin` + `PermissionRequiredMixin`
  com permissões de model do Django (`<app>.view_<model>` etc.). Listas com
  filtros (icontains/ids) e paginação 10.
- API REST: `api/v1/<plural>/` por app, DRF generics, JWT +
  `DjangoModelPermissions` (defaults no settings).
- Quantidade de estoque: `Product.quantity` NÃO é editável em `ProductForm`;
  muda apenas via signals `post_save` em `inflows/signals.py` (soma) e
  `outflows/signals.py` (subtrai), só na criação. Por isso não existem views de
  update/delete para inflow/outflow (decisão arquitetural documentada).
- AI insights: `app/agent.py` — `agent_insights` em `/agent/insights/`
  (GET = cache, POST = refresh), snapshot JSON limitado (40 produtos por
  amostra), output estruturado por JSON schema (summary + insights
  kind/title/detail), cache 30 min com cooldown de 60 s, requer
  `ANTHROPIC_API_KEY`, falha vira HTTP 503 com mensagem pt-BR.
- Dashboard: `views.home` + `app/metrics.py` (métricas de produtos e vendas).
- Templates: Tailwind CSS v4 via CDN browser build + Bootstrap Icons, tema dark
  slate/indigo, componentes em `app/templates/components/`. README ainda cita
  Bootstrap (desatualizado).
- Docker: Dockerfile + docker-compose.yml (web + Postgres 15), migrate roda no
  start do container.
- Lint: flake8 (E501 ignorado).
- Configuração por ambiente: SECRET_KEY, DEBUG, ALLOWED_HOSTS e credenciais de
  DB lidos do `.env` com defaults de dev seguros.

Lacunas conhecidas (fonte do escopo do PRD):

1. ZERO testes automatizados (nenhum arquivo de test).
2. `outflows/signals.py` subtrai sem validar estoque disponível — produto pode
   negativar. Não há validação em form/model/signal.
3. Sem perfis de usuário (ex.: Gestor vs Operador) — só permissões granulares
   de model, sem seeds nem fluxo de criação de usuários pelo admin do negócio.
4. Sem relatórios (movimentações por período, produtos parados, curva ABC),
   sem export CSV.
5. Sem CI, sem rate limiting/throttling na API, sem docs da API.
6. README desatualizado (Bootstrap vs Tailwind real).
7. `TIME_ZONE = 'UTC'` para um produto pt-BR (candidato: America/Bahia).
8. Multi-tenant inexistente: todos os registros são globais (uma instalação =
   um negócio). Decisão a tomar para o modelo de venda.

# Regras e Decisões de arquitetura e boas práticas de código

- Manter a estrutura atual de apps e o padrão uniforme
  (models/forms/views/serializer/urls/templates) — não reescrever o que funciona.
- Integridade de estoque é a prioridade nº 1: qualquer movimentação deve
  continuar passando pelos models/s signals; a validação de estoque
  insuficiente deve entrar na camada de form/model clean (não apenas UI) e os
  signals devem ser testados diretamente.
- Testes nativos Django (TestCase) — sem pytest no MVP desta fase; fixtures
  simples ou factory_boy se aprovado. Cobertura obrigatória: signals de
  estoque, validação de saída, permissões de views, endpoints da API.
- flake8 continua como linter (E501 ignorado); manter estilo atual.
- Tailwind v4 CDN sem build step — não introduzir Node/build.
- Toda interface e mensagem nova em pt-BR; código e identificadores em inglês.
- Configuração sempre via ambiente (python-dotenv); nada sensível em código.
- Docker-first para deploy; Postgres é o banco de produção real.
- IA: manter snapshot limitado + JSON schema; nunca enviar dados sensíveis
  além do necessário; insights sempre em pt-BR e sem inventar números.

# Requisitos funcionais

1. Integridade de estoque: saída não pode deixar `Product.quantity` negativo
   (validação em form/model e teste de regressão dos signals).
2. Perfis de usuário: grupos `Gestor` (acesso total) e `Operador` (somente
   registrar movimentações e consultar), seeds via management command,
   atribuição pelo Django Admin.
3. Testes: suíte cobrindo models, signals, forms, views HTML (permissões) e
   endpoints API (auth + permissões), rodando em SQLite de dev e no Postgres
   do compose.
4. Relatórios: movimentações por período/produto, produtos parados, curva ABC
   por valor de venda, export CSV.
5. Dashboard evoluído: indicadores existentes + alertas de ruptura e produtos
   parados (sem IA, determinístico) ao lado do painel de IA.
6. API: throttling por usuário, paginação padronizada, tratamento de erro
   consistente; docs mínimas (README ou drf-spectacular se aprovado).
7. README atualizado (Tailwind, testes, deploy) e CLAUDE.md mantido vivo.
8. Deploy: settings de produção endurecidos (env), docker-compose de prod,
   checklist de backup do Postgres.
9. (Decisão aberta para revisão do dono) Multi-tenant por negócio (tenant FK
   em todos os models) — entra como fase futura v2 ou como requisito MVP,
   conforme o modelo de venda escolhido no PRD.

# Resultado esperado / Tarefa

Gerar `docs/PRD.md` completo do SGE seguindo a estrutura do PRD de referência
(Visão geral, Objetivos/KPIs, Personas, Escopo, Arquitetura com fatos
auditados, Requisitos funcionais e não-funcionais, Design System, Roadmap em
sprints de ~1 semana com critérios de validação manual por sprint, Riscos,
Glossário), em pt-BR, fundamentado exclusivamente nos fatos auditados acima —
sem inventar funcionalidades que não existem e marcando claramente o que é
estado atual, o que é lacuna e o que é proposta. Após aprovação do dono,
executar as sprints na ordem do roadmap, cada uma com prompt executor +
validação manual ao final.
