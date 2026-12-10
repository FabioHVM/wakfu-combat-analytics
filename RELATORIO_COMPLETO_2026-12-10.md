# Relatório Técnico e Executivo — TikTatics (Wakfu Combat Analytics)

**Versão do Documento:** 2.0 (Atualizado em 10/12/2026)  
**Status da Plataforma:** Versão Alfa / Temporada 0 (Beta)

---

## 1. Visão Geral e Proposta de Valor

O **TikTatics (Wakfu Combat Analytics)** transforma o log local do cliente do MMORPG WAKFU em uma plataforma pública de inteligência competitiva, análise tática e classificação comunitária para jogadores, equipes e organizadores.

### Problema

A Ankama não oferece uma API pública adequada para aquisição contínua de telemetria detalhada de combate. Sem essa API:

- Estatísticas individuais não ficam disponíveis em uma plataforma central.
- Jogadores não conseguem comparar partidas e builds de forma padronizada.
- Organizadores precisam coletar evidências manualmente.
- Insights táticos ficam limitados à memória ou à gravação de vídeo.
- Não existe um histórico comunitário confiável de partidas e meta de classes.

### Solução

A plataforma combina:

1. **Telemetria local passiva:** o Companion Agent (`WakfuCombatSync.exe`) lê `wakfu_chat.log` em segundo plano, sem interferir na memória ou no cliente do jogo.
2. **Processamento padronizado:** o motor transforma textos não estruturados em eventos normalizados e métricas de combate.
3. **Crowdsourcing e Temporada 0 (Beta):** usuários sincronizam partidas validadas para construir o histórico público, o ranking oficial e o meta de classes do servidor (com destaque para **PvM em Estase Modulado**).
4. **Identificação assistida e privacidade granular:** partidas observadas são vinculadas aos personagens envolvidos, ocultando outros personagens da mesma conta nas buscas e perfis públicos.
5. **Análise pública estilo OP.GG:** o dashboard oferece perfis públicos e privados unificados, relatórios de partida, timeline turno a turno, página dedicada de Rankings & Meta e FAQ integrado.
6. **Deduplicação e integridade:** o hash SHA-256 e regras de validação impedem duplicidades, combates contra mobs comuns irrelevantes e partidas inválidas.

### Proposta de valor

| Público | Valor entregue |
|---|---|
| Jogadores casuais | Entendimento simples de desempenho, Score TT e evolução por personagem |
| Jogadores competitivos | Ranking da Temporada 0, Tier List de classes, diagnóstico tático e matchups |
| Líderes de equipes | Análise comparativa por equipe, composição e eficiência em calabouços modulados |
| Organizadores | Base de dados padronizada para torneios, scouting e histórico verificável |
| Comunidade | Histórico público em tempo real, meta de calabouços (DGs) e perfis pesquisáveis |

---

## 2. Arquitetura Técnica

### 2.1. Fluxo e componentes principais

```mermaid
flowchart LR
    A[Cliente Wakfu] --> B[Arquivo wakfu_chat.log]
    B --> C[Companion Agent Desktop]
    C --> D[Parser & Normalizador de Eventos]
    D --> E[Motor Analítico / Score TT]
    E --> F[REST API Supabase + RLS]
    F --> G[PostgreSQL]
    G --> H[Dashboard Streamlit - TikTatics]
    H --> I[Home, Perfis, Relatórios & Rankings]
```

### 2.2. Arquitetura do Frontend e Roteamento (`app.py` & `ui/`)

A camada de apresentação foi modularizada e enxugada para separar responsabilidades:

- **`app.py` (Bootstrap):** Configura `sys.path`, garante o runtime ativo do Streamlit (suportando execução direta via `python app.py` ou `streamlit run app.py`) com *lazy loading* para evitar inicialização duplicada.
- **`ui/dashboard.py` (Orquestrador & Navegação):**
  - Barra superior unificada com navegação rápida (`Início`), busca instantânea por personagem, `Tag#0000` ou `match_id`, e popover de conta em duas colunas (**"Já Possui Conta?"** na esquerda + **Download do Companion Agent & Badge Fundador** na direita).
  - Sincronização automática transparente em segundo plano (log local + fila de logs pendentes do Companion Agent).
  - Roteamento limpo via `st.query_params` (`?page=rankings`, `?player=...&server=...`, `?match=...`).
- **`ui/public_view.py` (Experiência Pública):**
  - Feed público paginado com normalização de classes, times PvM/PvP, badges de **PvM Rankeado**, nível modulado e calabouço.
  - Busca pública com distinção visual entre **Contas Vinculadas (elegíveis ao ranking)** e **Perfis sem Conta (elegíveis à badge Fundador)**, exibindo exclusivamente o personagem pesquisado por privacidade.
  - Modal explicativo (**"ℹ️ Como funciona?"**) detalhando as regras da Temporada 0.
  - Seção de **Perguntas Frequentes (FAQ)** em duas colunas e **rodapé institucional** traduzido e adaptado para o TikTatics.
- **`ui/rankings_view.py` (Painel Compacto + Página Dedicada):**
  - Painel resumido na Home com título clicável e botão **`Acesse ↗`**.
  - Página dedicada completa (`?page=rankings`) com KPIs do recorte, **Pódio Top 3**, **Tabela Oficial de Classificação**, **Jogadores em Calibração**, **Tier List automática (S / A / B / C)**, gráfico interativo **Winrate × Pickrate** (Plotly) e **Meta por Calabouço (DG)**.
- **`ui/profile_view.py`, `ui/placar.py`, `ui/team_analysis.py`, `ui/timeline_view.py`:** Layout unificado estilo OP.GG para perfis públicos/privados, placar interativo, análise comparativa de equipes, timeline por turno e diagnóstico tático por jogador.

### 2.3. Companion Agent Desktop (`WakfuCombatSync.exe`)

Stack: Python, Tkinter e Pystray.

Responsabilidades:

- Monitoramento incremental e passivo de `wakfu_chat.log` em segundo plano.
- Fluxo integrado de **Criação de Conta** e vinculação de personagens diretamente no desktop.
- Detecção de início e encerramento de partidas, classificação de modo (PvP, PvM Modulado, Espectador) e identificação de calabouços.
- Geração de identificador único SHA-256, persistência local offline e retentativas resilientes.
- Incentivo de adoção antecipada com atribuição automática da **badge exclusiva de Fundador** durante a Temporada 0.

### 2.4. Motor de Parsing, Normalização e Score TT

O motor converte o log em eventos estruturados e aplica regras de integridade:

- **Normalização e inferência:** Dedução de classes por magias/eventos, padronização de times em PvM, detecção de vencedor por eliminação e descarte automático de combates contra mobs comuns ou PvM não rankeado.
- **Score TT (evolução do Score OP):** Métrica versionada (`SCORE_TT_VERSION`) que avalia impacto tático real — dano causado, cura em aliados, geração de armadura/escudo, controle de PA/PM, remoção de resistência e sobrevivência — definindo **MVP** (destaque vencedor) e **SVP** (destaque perdedor).

### 2.5. Modelo de dados e Banco Comunitário (Supabase / PostgreSQL)

```text
profiles
├── id
├── nickname_wakfu
├── ankama_tag / ankama_tag_publica
├── servidor
└── badges (ex.: Fundador)

characters
├── id
├── profile_id
├── nome
├── classe
└── nivel

matches
├── match_id (SHA-256)
├── match_type (PvP / PvM)
├── is_ranked_pvm
├── adjusted_level
├── dungeon_name
├── winner_team
├── turn_count
├── match_timestamp
└── telemetry_json / classes_json / knockouts_json (JSONB)

match_participants
├── match_id
├── character_name
├── class_name
├── team
├── score_mvp (Score TT)
├── is_mvp
└── estatísticas agregadas
```

---

## 3. Funcionalidades Entregues (MVP + Evoluções da Versão Alfa)

### Companion Agent & Onboarding
- Monitoramento em tempo real e fila offline resiliente.
- Download direto no cabeçalho (`WakfuCombatSync.exe`) com guia passo a passo de cadastro e conquista da **badge Fundador**.
- Sincronização automática de logs pendentes ao abrir o dashboard autenticado.

### Telemetria & Regras Competitivas (Temporada 0 - Beta)
- Cálculo padronizado do **Score TT**, **MVP**, **SVP** e badges de partida.
- Filtro inteligente para exibição pública: oculta automaticamente lutas contra mobs comuns e PvM não modulado, destacando runs de **PvM Rankeado (Estase Modulado)** com nível ajustado e nome do calabouço.
- Critério de elegibilidade oficial no servidor (**Ogrest** ativo; Rubilax e Pandora preparados para expansão) com mínimo de partidas válidas e bloco de **jogadores em calibração**.

### Interface Pública, Rankings & Privacidade
- **Home Pública:** Feed recente paginado + painel de Rankings & Meta + FAQ em 2 colunas + rodapé legal oficial.
- **Página Dedicada de Rankings & Meta (`?page=rankings`):** Filtros por temporada, modo, servidor, faixa modulada, classe e calabouço; Pódio Top 3; Tier List (S/A/B/C); gráfico Winrate × Pickrate; e ranking de calabouços.
- **Privacidade Reforçada:** Nas buscas e perfis públicos, apenas o personagem consultado é exibido (ocultando os demais personagens da conta), com opção de ocultar a Conta Ankama e exclusão definitiva de dados conforme LGPD.

---

## 4. Diferenciais Competitivos

1. **Análise padronizada e versionada:** Converte logs brutos em métricas comparáveis (Score TT) entre jogadores, classes e faixas moduladas.
2. **Foco estratégico na Temporada 0 (PvM Modulado):** Resolve uma dor real da comunidade de Wakfu ao criar um ecossistema competitivo para calabouços modulados antes da abertura das temporadas PvP.
3. **Privacidade by Design:** Protege a identidade de personagens secundários (*alts*) nas buscas públicas, incentivando jogadores competitivos a sincronizarem suas partidas sem receio de exposição indesejada.
4. **Crowdsourcing defensável:** Deduplicação por SHA-256, validação de integridade e fila offline garantem qualidade e consistência crescente da base de dados.

---

## 5. Análise de Riscos Técnicos e Mitigações

| Risco | Impacto | Mitigação Implementada / Planejada |
|---|---|---|
| **Dependência do formato do log** | Atualizações do cliente podem alterar strings de combate | Parser modular versionado, normalizador de eventos dedicado e rejeição segura de linhas desconhecidas |
| **Deduplicação e integridade** | Envio duplicado ou partidas incompletas | Hash SHA-256 determinístico, validação de participantes/vencedor e descarte de combates triviais |
| **Privacidade de contas e *alts*** | Exposição de personagens secundários de um jogador | Exibição isolada apenas do personagem pesquisado, toggle para Conta Ankama e exclusão definitiva de conta |
| **Crescimento de JSONB e consultas** | Degradação de performance em rankings com alto volume | Separação entre JSONB bruto e métricas agregadas, paginação no feed e filtros direcionados por temporada/servidor |
| **Escalabilidade do Streamlit** | Limitações de concorrência em picos de acesso | Arquitetura desacoplada (`analytics/`, `services/`, `ui/`), preparando futura exposição via API REST para frontend React/Next.js |

---

## 6. Roadmap e Status de Execução

### Concluído (Marcos 1 a 12A)
- [x] **Contrato único de telemetria e versionamento do parser** (`parser_version` e normalizador de eventos).
- [x] **Deduplicação SHA-256 e validação de integridade** (rejeição de mobs comuns, PvM não rankeado e partidas inconsistentes).
- [x] **Formalização do Score TT, MVP e SVP** com explicação transparente na interface.
- [x] **Modelo Supabase, RLS e privacidade granular** (ocultação de *alts* na busca pública, toggle de Tag Ankama e exclusão de conta).
- [x] **Companion Agent instrumentado** com fila offline, retentativas e sincronização automática no dashboard.
- [x] **Lançamento da Temporada 0 (Beta) — PvM Modulado** com painel compacto, página dedicada de Rankings & Meta, Tier List de classes, Meta por Calabouço, FAQ e rodapé institucional.

### Próximos Passos Recomendados
1. **Monitoramento da Temporada 0 com jogadores reais:** Acompanhar a taxa de conversão de downloads do Companion Agent, calibração dos jogadores no servidor Ogrest e distribuição das classes nos Tiers S/A/B/C.
2. **Materialização e cache de rankings:** Criar views materializadas no PostgreSQL/Supabase conforme o volume de runs moduladas crescer.
3. **Abertura de novos servidores e modos:** Ativar Rubilax e Pandora e introduzir as temporadas ranqueadas de PvP (1v1 / 3v3) utilizando a mesma fundação analítica.
4. **Desacoplamento de API para escala:** Expor os serviços de `analytics/` e `services/` via FastAPI caso a audiência exija migração da camada visual para Next.js/React.