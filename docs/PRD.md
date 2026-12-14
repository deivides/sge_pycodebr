# PRD — SGE (Sistema de Gestão de Estoque)

> Versão 1.0 — 2026-12-13. Gerado pelo workflow spec-driven da Imersão IA para
> Devs a partir de `docs/prompt-bruto-prd.md` e de auditoria real do código.
> Convenção: **[ATUAL]** = existe hoje; **[LACUNA]** = falta e entra no escopo
> desta versão; **[FUTURO]** = fora do escopo agora.

## 1. Visão Geral do Produto

### 1.1 Problema
Pequenos negócios (varejo, eletrônicos, reposição) controlam estoque em
planilha ou caderno: custo travado, ruptura descoberta tarde, margem invisível
e nenhuma previsão. Soluções de mercado são caras, em inglês ou excessivas
para quem tem 1-3 pessoas operando.

### 1.2 Solução
SGE: sistema web de gestão de estoque em pt-BR — produtos, entradas, saídas,
métricas e insights de IA — leve o suficiente para rodar em uma VPS simples e
claro o suficiente para ser entregue como serviço.

### 1.3 Público-Alvo
Dono/gerente de pequeno negócio (persona Gestor) e funcionário que registra
movimentações (persona Operador).

### 1.4 Proposta de Valor
"Saiba o que tem, o que vende e o que falta — em português, sem planilha, com
um analista de IA que aponta ruptura e margem."

## 2. Objetivos e Métricas de Sucesso

### 2.1 Objetivos de Negócio
1. SGE pronto para primeira venda/implantação em cliente real.
2. Integridade de dados garantida (estoque nunca negativo, movimentações
   auditáveis).
3. Custo de operação baixo (uma VPS + Postgres).

### 2.2 KPIs de Produto
- Cobertura de testes dos caminhos críticos (signals, validação de saída,
  permissões, API): suíte verde no CI.
- Zero saídas que negativem estoque (validação ativa).
- Tempo de onboarding de um novo negócio < 1 dia (seed + deploy).

## 3. Personas e Casos de Uso

### 3.1 Gestor (dono do negócio)
Cadastra produtos/fornecedores, define preços, acompanha dashboard e insights
de IA, cria usuários Operador, exporta relatórios.

### 3.2 Operador (funcionário)
Registra entradas e saídas, consulta produtos e níveis de estoque. Não altera
preços nem exclui registros.

### 3.3 Implantação (você)
Sobe o sistema em VPS/Docker para cada cliente, cria o usuário Gestor inicial
e grupos via seeds.

## 4. Escopo

### 4.1 Dentro do escopo (v1.x)
Integridade de estoque com validação; perfis Gestor/Operador; suíte de testes
com CI; relatórios (movimentações, produtos parados, ABC) com export CSV;
dashboard com alertas determinísticos; API endurecida (throttling, paginação,
erros consistentes); README/CLAUDE.md atualizados; settings de produção e
docker-compose de deploy; fuso America/Bahia.

### 4.2 Fora do escopo (futuro) **[FUTURO]**
Multi-tenant SaaS (uma instância, vários negócios) — decisão de modelo de
venda separada; emissão fiscal; integrações de marketplace; app mobile; PDV;
Stripe/pagamentos; multiusuário simultâneo com isolamento por filial.

## 5. Arquitetura Técnica **[ATUAL]** (fatos auditados)

- Django 5.1.5 + DRF 3.15.2 + SimpleJWT 5.4.0; anthropic SDK 2.3.0.
- SQLite (dev) / PostgreSQL 15 (docker-compose, serviço `sge_db`); seleção por
  `DB_HOST`; secrets via `.env` (python-dotenv).
- Apps: `app` (settings, urls, home, metrics, agent, templates compartilhados)
  e domínio `brands`, `categories`, `suppliers`, `products`, `inflows`,
  `outflows`, `authentication` (apenas JWT endpoints).
- Padrão por app: models/forms/views(CBV+Login+Permission)/serializer/urls/
  templates. HTML CRUD em `/.../list|create|<pk>/detail|update|delete`; API em
  `api/v1/<plural>/` (JWT + DjangoModelPermissions).
- Estoque: `Product.quantity` apenas via signals `post_save` na criação de
  Inflow (+) e Outflow (−); sem views de update/delete para movimentações
  (decisão mantida).
- IA: `app/agent.py` — snapshot JSON limitado (amostras de 40), JSON schema de
  saída (summary + insights kind/title/detail), cache 30 min + cooldown 60 s,
  `/agent/insights/` GET/POST, 503 com mensagem pt-BR em falha.
- Front: Tailwind v4 CDN + Bootstrap Icons, dark slate/indigo, componentes em
  `app/templates/components/`; sem build step.
- Lint: flake8 (E501 ignorado). Docker: web + Postgres, migrate no start.

### 5.1 Diagrama (alto nível)
```
Browser ─► Django (CBV HTML) ─► Postgres/SQLite
   │         ▲
   │         └── templates Tailwind CDN
   └─► /api/v1/* ─► DRF generics ─► JWT + ModelPermissions
Claude Opus 5.5 ◄── snapshot JSON (agent.py) ◄── /agent/insights/
```

### 5.2 Decisões de arquitetura (ADRs resumidos)
- **ADR-1 [ATUAL]:** estoque somente por signals na criação — mantém histórico
  imutável de movimentações; reforçar com testes diretos dos signals.
- **ADR-2 [NOVA]:** validação de estoque em `OutflowForm.clean()` +
  `Outflow.clean()` (camada de dados), nunca só em UI; signals continuam como
  única fonte de alteração de `quantity`.
- **ADR-3 [NOVA]:** perfis via Groups do Django (`Gestor`, `Operador`) +
  management command de seed; sem custom user model nesta fase (risco baixo,
  migração cara).
- **ADR-4 [NOVA]:** testes nativos Django (TestCase); CI GitHub Actions
  rodando flake8 + testes no SQLite de dev.
- **ADR-5 [NOVA]:** `TIME_ZONE = 'America/Bahia'` (produto pt-BR, cliente-alvo).
- **ADR-6 [FUTURO]:** multi-tenant (FK tenant em todos os models) — só após
  decisão de modelo de venda.

## 6. Requisitos Funcionais

1. **RF-01 Estoque nunca negativo [LACUNA — crítica]:** saída maior que o
   estoque atual é rejeitada com mensagem pt-BR clara em form e model clean.
2. **RF-02 Perfis [LACUNA]:** grupos `Gestor` e `Operador` com permissões
   coletadas via seeds (`python manage.py seed_groups`); Gestor: tudo;
   Operador: view produtos + add inflow/outflow + consultas.
3. **RF-03 Suíte de testes [LACUNA]:** models, signals (inflow soma, outflow
   subtrai, sem alterar em edição), validação de saída, permissões das CBV
   (login necessário, permissão necessária), API (401 sem JWT, 403 sem
   permissão), forms com filtros.
4. **RF-04 Relatórios [LACUNA]:** página de movimentações com filtro por
   período/produto/tipo; produtos parados (sem saída em N dias); curva ABC por
   valor de venda; export CSV em todos.
5. **RF-05 Alertas determinísticos [LACUNA]:** no dashboard, cards de ruptura
   (`quantity <= 0`), críticos (abaixo de limiar configurável por produto —
   campo `min_stock`, default 5) e parados; painel de IA mantido como está.
6. **RF-06 API endurecida [LACUNA]:** throttling por usuário/anônimo,
   paginação padronizada, formatos de erro consistentes (DRF exception
   handler), mantendo contratos existentes.
7. **RF-07 Docs [LACUNA]:** README reflita Tailwind/testes/deploy; CLAUDE.md
   atualizado a cada sprint.
8. **RF-08 Produção [LACUNA]:** `settings` endurecidos por env (DEBUG=False,
   hosts, SSL), docker-compose de prod, comando/roteiro de backup do Postgres.
9. **RF-09 Dashboard/UX [ATUAL]:** listas com filtros, paginação 10, métricas
   e painel de IA — sem regressão visual (Tailwind dark slate/indigo).

## 7. Requisitos Não-Funcionais

- **Segurança:** permissões obrigatórias em toda view nova; CSRF mantido;
  API exige JWT; `DEBUG=False` em prod; sem secrets em código.
- **Performance:** queries com `select_related` nas listas de relatório;
  paginação; snapshot de IA limitado (já é).
- **Integridade:** `PROTECT` nas FKs (já é); transações na validação de saída
  (`select_for_update` no produto durante a criação da saída, evita corrida).
- **Idioma:** pt-BR na UI, inglês no código; `TIME_ZONE = America/Bahia`.
- **Observabilidade:** logging em `agent.py` já existe; manter e estender a
  validação de saída com log de rejeição.
- **Manutenção:** flake8 limpo; todo sprint atualiza CLAUDE.md.

## 8. Design System **[ATUAL]**

Tema dark slate/indigo com Tailwind v4 (CDN), ícones Bootstrap. Componentes
reutilizáveis em `app/templates/components/` (stat_card, form_card,
pagination, sidebar, header, page_header, row_actions, delete_card,
agent_panel, métricas). Regra: novas telas (relatórios, alertas) reutilizam
esses componentes e o mesmo tema — nada de CSS avulso.

## 9. Roadmap em Sprints (cada sprint termina com validação manual)

### Sprint 1 — Integridade de estoque (crítica)
1.1 `Outflow.clean()` + `OutflowForm.clean()` validando
`quantity <= product.quantity` (mensagem pt-BR).
1.2 `select_for_update`/transação na criação da saída.
1.3 Testes: saída válida subtrai; saída maior que estoque é rejeitada; inflow
soma; edição não reprocessa signals; corrida simulada.
1.4 Validação manual: tentar registrar saída maior que o estoque → erro claro;
registrar saída válida → estoque reduz; `python manage.py test` verde.

### Sprint 2 — Perfis e seeds
2.1 `seed_groups` (Gestor/Operador com permissões) em `app/management/`.
2.2 Testes de permissão nas CBV e API para os dois perfis + anônimo.
2.3 Validação manual: Operador consegue registrar saída, não consegue excluir
produto nem acessar admin de marca/categoria; Gestor tem acesso total.

### Sprint 3 — Suíte completa + CI
3.1 Testes de API (JWT 401/403, CRUD por app), forms e filtros.
3.2 GitHub Actions: flake8 + `manage.py test` (SQLite dev).
3.3 Badge no README.
3.4 Validação manual: CI verde no PR; `python manage.py test` local verde.

### Sprint 4 — Relatórios e alertas
4.1 App `reports` (ou views em `app/`): movimentações filtráveis, produtos
parados, curva ABC; export CSV.
4.2 Campo `min_stock` no Product (default 5, migração).
4.3 Cards de alerta no dashboard.
4.4 Validação manual: filtros corretos, CSV abre no Excel com acentos OK
(BOM UTF-8), alertas refletem o banco.

### Sprint 5 — API endurecida + produção
5.1 Throttling DRF, paginação global, error handler consistente.
5.2 `settings` de prod por env + compose de prod + rotina de backup.
5.3 README/CLAUDE.md finais.
5.4 Validação manual: deploy de teste via compose; throttling bloqueia abuso
(429); backup restaura em banco vazio.

### Fase futura (decisão de negócio) **[FUTURO]**
Multi-tenant SaaS, onboarding self-service, billing/planos (ver Encontro Elite
#14), emissão fiscal, integrações de marketplace.

## 10. Riscos e Mitigações

- **Corrida de estoque (venda simultânea):** mitigada por transação +
  `select_for_update` na Sprint 1.
- **Migração `min_stock` em produção com dados:** default seguro (5) e
  reversível.
- **Signals frágeis (bulk operations):** documentado no CLAUDE.md — criar
  movimentações sempre via ORM individual; testes guardam esse contrato.
- **Escopo inflando:** sprints de ~1 semana com validação manual — nada entra
  fora do PRD sem passar pelo feature planner (novo prompt bruto).

## 11. Glossário

- **Movimentação:** Inflow (entrada) ou Outflow (saída).
- **Ruptura:** produto com estoque ≤ 0.
- **Parado:** produto sem saída nos últimos N dias (N configurável, default 30).
- **Curva ABC:** ranking de produtos por valor vendido (A = ~80% do valor).
- **Seeds:** management command que cria dados padrão (grupos/permissões).
