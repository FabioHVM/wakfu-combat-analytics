# Relatório Completo — Wakfu Combat Analytics

Data: 10 de dezembro de 2026

## O que mudou nesta revisão (10/12/2026)

- **Badges competitivas nos relatórios públicos (`ui/public_view.py`, `services/badges.py`)**: o relatório público de partidas (`?match=<id>`) passou a calcular e exibir no placar interativo as mesmas badges táticas disponíveis no perfil do usuário (*First Blood*, *Executor*, *Carrasco*, *Anjo da Guarda*, *Clutch*, entre outras), garantindo paridade visual e analítica entre o feed público e o histórico autenticado.
- **Abertura direta da página dedicada do combate a partir dos perfis (`ui/profile_view.py`, `ui/public_view.py`)**: adicionados os botões **🔗 Abrir página do combate** (no cabeçalho do painel expandido do perfil autenticado) e **🔗 Abrir combate** (nos cards expansíveis do perfil público), permitindo navegar diretamente para a visualização completa (`?match=<id>`) sem perder a visualização rápida inline.
- **Refatoração estrutural das views (`ui/public_view.py` e `ui/profile_view.py`)**: eliminação de duplicação de marcação HTML e agregações estatísticas por meio de helpers reutilizáveis (`_avatar_classe_html`, `_formatar_timestamp`, `_fmt_num` e `_mapa_dano_recebido`), reduzindo ~200 linhas redundantes e mantendo 100% de compatibilidade com os testes existentes.
- **Notificações automáticas de novos cadastros via Supabase + Resend (`auth.users` + `pg_net`)**: estruturado gatilho (`trg_notificar_novo_cadastro` / `public.notificar_novo_cadastro_email()`) utilizando a extensão nativa `pg_net` para disparar alertas em tempo real via API do Resend a cada inserção em `auth.users`, informando e-mail, nickname Wakfu e data/hora (BRT) sem depender de servidores externos.
- **Suíte automatizada expandida para 116 testes (`tests/`)**: evolução de 102 para **116 testes unitários e de integração**, todos executados e aprovados localmente (`OK`) antes da publicação do commit `3d3ba12` na branch `main`.

### Entregas acumuladas na revisão anterior (09/12/2026)

- **Companion Agent `v1.1.0` — Notificador de Atualizações, Startup no Windows e Modo Standby (`companion_agent/app_updater.py`, `companion_agent/windows_startup.py`, `companion_agent/log_watcher.py`, `companion_agent/agent_main.py`)**:
  - **Verificação silenciosa via GitHub Releases**: consulta `releases/latest` de `FabioHVM/wakfu-combat-analytics` em segundo plano e exibe banner no topo da janela + balão na bandeja do sistema com botão de download direto sempre que houver versão superior à embarcada (`APP_VERSION = "1.1.0"`).
  - **Inicialização minimizada com o Windows**: registro opcional em `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` com a flag `--minimized` (sem exigir permissão de Administrador), subindo discretamente na bandeja do sistema ao ligar o PC.
  - **Modo Standby Inteligente**: detecção nativa via API Win32 (`CreateToolhelp32Snapshot` para `wakfu.exe` e fallback por título de janela `"WAKFU"`), mantendo o agente em standby (~0% CPU) enquanto o jogo está fechado e ativando a leitura do `wakfu_chat.log` automaticamente assim que o cliente abre.
  - **Endpoint dinâmico de download (`services/companion_download.py`)**: apontando para `https://github.com/FabioHVM/wakfu-combat-analytics/releases/latest/download/WakfuCombatSync.exe`.
- **Gatekeeper de Estase e Filtro de Ingestão PvM (`services/stasis_detector.py`, `services/repositories/combat_write_repo.py`)**: detecção automática do nível de Estase a partir do PV máximo real perdido pelo chefe derrotado ($\sum \text{Dano em PV} - \sum \text{Cura em PV}$) comparado ao catálogo de referência. Combates PvM de salas comuns, derrotas ou dificuldades abaixo do piso mínimo são descartados antes da gravação no Supabase:
  - **Calabouços nível modulado $\ge 200$**: aceitos a partir do **Estase 2** (dificuldade normal/competitiva).
  - **Calabouços nível modulado $< 200$**: aceitos a partir do **Estase 5**.
- **Catálogo de Escalabilidade de Estase e Classificação pelas 5 Pedras (`config/dungeon_stasis_catalog.json`, `scripts/generate_dungeon_stasis_catalog.py`, `scripts/classify_by_stones.py`)**: mapeamento das curvas oficiais de escalabilidade de PV do Wakfu (Estase 2 = base `100%` do Bestiário) para os 5 tipos de conteúdo (`2_room`, `3_room`, `4_room`, `3_player` e `ultimate_boss`), classificando os chefes pelos drops das respectivas pedras (*Pedra da Velocidade*, *Pedra do Equilíbrio*, *Pedra da Aventura*, *Pedra da Amizade* e *Pedra Suprema*).
- **Schema e Constraints de Estase no Supabase (`combates` e `matches`)**: colunas `stasis_level`, `boss_max_hp` e `content_type` protegidas por constraints `NOT VALID` e índices parciais em `(dungeon_name, stasis_level)` para o ranking de classes.
- **Score TT 1.1 (`services/score_tt.py`)**: recalibração do peso de controle (`papm` reduzido de `15.0` para `4.5`) com curva de retorno decrescente ($\sqrt{\text{excedente}}$ acima de 8 PA/PM drenados), inclusão de `PA_PM_Concedido` (peso `4.0`) no pilar Suporte, bônus de sobrevivência (`+8%`) e participação proporcional em abates (até `+10%` KP).
- **Dedução de vitória PvM e proteção de SVP (`services/class_detector.py`, `services/mvp.py`, `services/repositories/public_query_repo.py`)**: confirmação automática de vitória `Azul` quando 100% da equipe Vermelha é composta por monstros/chefes conhecidos e pelo menos `total_mobs - 1` são nocauteados, liberando `MVP` e impedindo que entidades PvM recebam `SVP`.
- **Ícones de magias no Perfil GPI e exportação PNG (`services/icon_cache.py`, `ui/placar.py`, `assets/js/placar_interativo.js`, `assets/css/perfil_gpi.css`)**: resolução em cache/Base64 de ícones locais de `assets/spells/` no modal interativo e no card PNG exportado (800x420).
- **Catálogo de chefes e classes**: reconhecimento de 136 chefes oficiais da Enciclopédia (114 de calabouço e 22 Supremos), 18 feitiços ativos de Beléfone e feitiços Sadida, proteção contra atribuição de classe jogável a mobs/chefes conhecidos e padronização de até `MAX_PLAYERS_PER_TEAM = 6` participantes visíveis nos cards.

## 1. Resumo executivo

O Wakfu Combat Analytics alcançou um ciclo funcional completo de ponta a ponta:

**Wakfu → log local → parser → telemetria normalizada → validação → Companion Agent → filtro de Estase → Supabase → dashboard**

A plataforma possui contrato de dados versionado, deduplicação por SHA-256, Score TT 1.1, detecção automática de dificuldade (Estase) por PV de chefe, badges competitivas unificadas entre perfis e relatórios públicos, RLS, modelo canônico de entidades, observabilidade local, empacotamento Windows (`v1.1.0` com notificador de atualizações, startup minimizado e modo Standby), notificações operacionais de novos cadastros via `pg_net` + Resend e uma suíte automatizada de **116 testes**.

O modelo de privacidade prevê perfis públicos por padrão; somente a exibição da tag Ankama pode ser ocultada pelo usuário no painel de privacidade. O Companion Agent consulta o perfil público da Ankama pela rede local do usuário, vincula os personagens encontrados ao perfil Supabase (incluindo atualização diária de níveis na entidade canônica `characters` e RPC `upsert_own_profile`), inicia minimizado com o Windows em modo Standby até o Wakfu abrir e verifica silenciosamente novas releases no GitHub.

A versão atual está pronta para um **piloto fechado** após a homologação final das migrações pendentes. Os principais passos antes da abertura pública ampla são:

1. Aplicar e validar as migrações restantes em produção (`20261207_characters_level.sql`, `20261209_ankama_public_by_default.sql` e as colunas/constraints de `stasis_level` em `combates` e `matches`), com backup prévio.
2. Executar o dry-run pós-reconciliação (`scripts/reconcile_legacy_match_ids.py`) e o audit RLS no ambiente de produção.
3. Assinar o `WakfuCombatSync.exe` via **SignPath Foundation** (programa gratuito para projetos Open Source via GitHub Actions) para eliminar o alerta preventivo do Microsoft Defender SmartScreen na primeira execução dos usuários.
4. Consolidar os benchmarks e o ranking de classes por calabouço e Estase a partir dos dados validados durante o piloto.

## 2. Estado atual da plataforma

### 2.1 Companion Agent (`v1.1.0`)

O agente desktop oferece:

- Monitoramento do `wakfu_chat.log` em modo Standby inteligente (aguarda `wakfu.exe` ou a janela `"WAKFU"` abrir para ativar o parser, consumindo ~0% de CPU enquanto o jogo está fechado).
- Opção nativa para iniciar minimizado na bandeja junto com o Windows (`HKCU\Software\Microsoft\Windows\CurrentVersion\Run` com `--minimized`, sem exigir privilégios de Administrador).
- Verificação silenciosa de atualizações via GitHub Releases (`FabioHVM/wakfu-combat-analytics`), exibindo banner no topo do painel e notificação na bandeja com link direto de download.
- Detecção de fim de combate e sincronização automática com Supabase, com fila local offline, retentativas e marcador local de partidas sincronizadas por conta.
- Cadastro de conta com e-mail, senha, nickname, servidor e tag Ankama, com busca opcional de personagens na Ankama feita pela rede local do usuário.
- Botão "Sincronizar Personagens Ankama" na tela conectada e atualização automática diária ao abrir o Companion, persistindo nomes, classes e níveis em `characters`.
- Exportação sanitizada de diagnóstico em ZIP (excluindo tokens e sessões).
- Empacotamento one-file em `WakfuCombatSync.exe` com verificação pré-build bloqueando secrets, logs e filas locais.
- Binário publicado na Release `v1.1.0` (`SHA-256`: `5734E075878814C7C856C90EE6DA0AA4DDF53C8A52950BD2CE02BF121B80F41D`).

### 2.2 Parser, telemetria e detecção de Estase

- Motor versão `1.0` identificando dano causado/recebido, cura, armadura/escudos, dano tanqueado, controle de PA/PM (removido, gerado e concedido), remoção de resistência, invocações, efeitos periódicos, nocautes por turno, equipes e resultado.
- `match_id` SHA-256 determinístico calculado sobre os participantes e todos os eventos normalizados.
- Detecção de nível de Estase em calabouços PvM (`services/stasis_detector.py`) pelo cálculo do PV máximo real perdido pelo chefe derrotado ($\sum \text{Dano em PV} - \sum \text{Cura em PV}$) cruzado com `config/dungeon_stasis_catalog.json` (136 chefes oficiais: 114 de calabouço e 22 Supremos).
- Script `scripts/reconcile_legacy_match_ids.py` disponível com `--dry-run` padrão e `--apply` explícito para consolidação de IDs históricos.

### 2.3 Classes e identificação

- Catálogo de feitiços (incluindo Beléfone e Sadida), normalização de aliases, perfil Ankama e diferenciação estrita entre jogadores, chefes, mobs e invocações.
- Bloqueio de inferência de classe jogável para mobs e chefes conhecidos mesmo quando utilizam magias catalogadas.
- Inferência comunitária auxiliar (`services/repositories/`) com janela de 90 dias, confiança mínima de 80 e comportamento conservador (`Desconhecida` em conflitos), executada em Python puro sem acoplamento com Streamlit.

### 2.4 Score TT 1.1 e Badges Táticas

- Score TT (`services/score_tt.py`) normalizado em `100,00 pts` por combate, com controle PA/PM sublinear ($\sqrt{\text{excedente}}$ acima de 8 PA/PM), suporte ofensivo (`PA_PM_Concedido`), bônus de sobrevivência (`+8%`) e participação em abates (`+10%` KP).
- Proteção competitiva: exige vencedor confirmado, impede MVP nocauteado e impede que entidades PvM recebam SVP.
- Badges táticas (`services/badges.py`) calculadas e exibidas tanto no placar interativo do perfil autenticado quanto nos relatórios públicos (`?match=<id>`).

### 2.5 Dashboard

- Perfil autenticado estilo OP.GG (`ui/profile_view.py`) com cards compactos expansíveis, radar hexagonal de atributos, rosca de desempenho recente, maestria por classe, aliados frequentes, modal **Perfil GPI** (com ícones de magias e exportação PNG 800x420) e botão **🔗 Abrir página do combate** para acesso direto ao relatório completo.
- Área pública (`ui/public_view.py`) com busca por jogador/tag Ankama/ID de partida, feed de partidas públicas recentes, rankings e meta da Temporada 0, perfis públicos com botão **🔗 Abrir combate** e relatório completo (`?match=<id>`) com badges competitivas, análise por equipe, timeline por turno e diagnóstico tático.
- Código de apresentação refatorado com helpers compartilhados para avatares de classe, formatação numérica/temporal e agregação de dano recebido.

## 3. Distribuição e código-fonte

- Repositório Git: `https://github.com/FabioHVM/wakfu-combat-analytics`.
- Releases publicadas: `v1.0.0` e `v1.1.0` (`https://github.com/FabioHVM/wakfu-combat-analytics/releases/latest`).
- Branch principal: `main`.
- Commit inicial registrado: `75089d0`.
- Último commit publicado e validado: `3d3ba12` (`main` e `origin/main`).
- Secrets locais protegidos pelo `.gitignore` (chaves de API e tokens de notificação mantidos exclusivamente no painel do Supabase/Streamlit Secrets).

## 4. Modelo de dados e automações de banco

### Entidades legadas e canônicas

- **Legado**: `profiles`, `combates`, `combate_participantes`, `logs_pendentes`, `telemetry_events`.
- **Canônico**: `profiles`, `characters`, `matches`, `match_participants` (com dual-write ativo durante a transição).

### Migrações e triggers principais

- Contrato canônico de telemetria, deduplicação por SHA-256, RLS, privacidade e exclusão segura por RPC (`delete_own_user_data`).
- `20261126` a `20261206`: visibilidade pública de perfis, máscara da coluna `ankama_tag` via view `public_profiles` com `security_barrier` e RPC `upsert_own_profile` (aplicados e homologados em staging).
- `20261207_characters_level.sql`: coluna `characters.level` com validação não negativa (aguarda aplicação/homologação final).
- `20261208_match_deduplication_by_user.sql`: deduplicação composta por `(match_id, user_id)` aplicada no projeto remoto.
- `20261209_ankama_public_by_default.sql`: padronização de `ankama_tag_publica = true` por padrão (aguarda aplicação no banco remoto).
- Colunas de Estase (`stasis_level`, `boss_max_hp`, `content_type`) com constraints `NOT VALID` (`stasis_level >= 5` para nível $< 200$ e `stasis_level >= 2` para nível $\ge 200$) e índices parciais em `(dungeon_name, stasis_level)`.
- **Trigger de alerta operacional (`trg_notificar_novo_cadastro`)**: função `public.notificar_novo_cadastro_email()` acionada `AFTER INSERT ON auth.users` utilizando `pg_net` (`net.http_post`) para envio de notificação por e-mail via API do Resend.

## 5. Segurança e privacidade

- RLS ativo em perfis, partidas, participantes e fila privada.
- Leitura direta de `ankama_tag` bloqueada por grants de coluna; exposição controlada pela view `public_profiles` respeitando `ankama_tag_publica`.
- Exclusão de conta via RPC `delete_own_user_data` remove fila, eventos pessoais e vínculos, preservando estatísticas comunitárias anonimizadas.
- Auditoria RLS e teste E2E concluídos com `PASS` no ambiente de staging (`45` grupos reconciliados, `0` pendências pós-aplicação).

## 6. Integridade, observabilidade e qualidade automatizada

- Validador de ingestão rejeita `match_id` inválido, eventos vazios, turnos $< 1$, valores negativos, equipes/vencedores inconsistentes e combates PvM sem chefe catalogado ou abaixo do Estase mínimo exigido.
- Observabilidade local no Companion Agent em JSONL sanitizado (taxa de eventos ignorados, falhas de sincronização, latência média, fila offline).
- Suíte automatizada cobrindo contrato de telemetria, parser, hash determinístico, Score TT 1.1, detecção de Estase, inferência comunitária, deduplicação por conta, repositórios de banco, rotas públicas, badges e cards de perfil.

Último resultado verificado na branch `main` (commit `3d3ba12` em 10 de dezembro de 2026):

```text
Ran 116 tests in 2.788s

OK
```