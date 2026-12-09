# Relatório Completo — Wakfu Combat Analytics

Data: 9 de dezembro de 2026

## O que mudou nesta revisão

- **Gatekeeper de Estase e Filtro de Ingestão PvM (`services/stasis_detector.py`, `services/repositories/combat_write_repo.py`)**: implementada a detecção automática do nível de Estase a partir do PV máximo real perdido pelo chefe derrotado ($\sum \text{Dano em PV} - \sum \text{Cura em PV}$) comparado ao catálogo de referência. Combates PvM de salas comuns, derrotas ou dificuldades abaixo do piso mínimo são descartados antes da gravação no Supabase para evitar inflar o banco e preparar a base do ranking de classes por calabouço e Estase:
  - **Calabouços nível modulado $\ge 200$**: aceitos a partir do **Estase 2** (dificuldade normal/competitiva).
  - **Calabouços nível modulado $< 200$**: aceitos a partir do **Estase 5**.
- **Catálogo de Escalabilidade de Estase e Classificação pelas 5 Pedras (`config/dungeon_stasis_catalog.json`, `scripts/generate_dungeon_stasis_catalog.py`, `scripts/classify_by_stones.py`)**: mapeadas as curvas oficiais de escalabilidade de PV do Wakfu (tomando o Estase 2 como base `100%` do Bestiário) para os 5 tipos de conteúdo (`2_room`, `3_room`, `4_room`, `3_player` e `ultimate_boss`), classificando os chefes pelos drops das respectivas pedras (*Pedra da Velocidade*, *Pedra do Equilíbrio*, *Pedra da Aventura*, *Pedra da Amizade* e *Pedra Suprema*) e extraindo seus PVs base da Enciclopédia oficial.
- **Schema e Constraints de Estase no Supabase (`combates` e `matches`)**: adicionadas as colunas `stasis_level`, `boss_max_hp` e `content_type` nos modelos legado e canônico, protegidas por constraints `NOT VALID` (preservando o histórico anterior e bloqueando novos inserts PvM fora da regra de Estase) e índices parciais em `(dungeon_name, stasis_level)` para o futuro ranking de classes.
- **Score TT 1.1 (`services/score_tt.py`)**: recalibrado o peso de controle (`papm` reduzido de `15.0` para `4.5`) com curva de retorno decrescente ($\sqrt{\text{excedente}}$ acima de 8 PA/PM drenados) e normalização pelo volume médio de dano/cura do combate, evitando que drenagem de PA/PM distorça o MVP/SVP em relação a dano, cura e tanque.
- **Suporte, sobrevivência e KP no Score TT 1.1**: `PA_PM_Concedido` (peso `4.0`) passou a pontuar dentro do pilar Suporte; jogadores sobreviventes recebem bônus de eficiência (`+8%`) e participação efetiva nos turnos de abate adiciona até `+10%` proporcionais ao KP.
- **Dedução de vitória PvM e proteção de SVP (`services/class_detector.py`, `services/mvp.py`, `services/repositories/public_query_repo.py`)**: em combates PvM onde 100% da equipe Vermelha é composta por monstros/chefes conhecidos e a equipe Azul sobrevive com pelo menos `total_mobs - 1` nocauteados (cobrindo o abate final que encerra o log sem linha individual de K.O.), o resultado passa a ser confirmado como `Azul`, liberando a badge `MVP` e impedindo que entidades PvM recebam `SVP`. Partidas históricas públicas são reconciliadas em tempo de exibição sem alterar o banco remoto.
- **Ícones de magias no Perfil GPI e exportação PNG (`services/icon_cache.py`, `ui/placar.py`, `assets/js/placar_interativo.js`, `assets/css/perfil_gpi.css`)**: implementada a resolução em cache/Base64 de ícones locais de `assets/spells/` (com fallback para URL do catálogo), exibindo os ícones ao lado do ranking das magias tanto no modal interativo quanto no card PNG exportado e sincronizando o cálculo de impacto das magias com o Score TT 1.1.
- Adicionado reconhecimento dos 18 feitiços ativos de Beléfone e dos feitiços Sadida observados nos combates, permitindo exibir as classes e seus ícones locais.
- A inferência de classe pela telemetria não atribui classe jogável a chefes, monstros ou invocações conhecidos, mesmo quando usam uma magia cadastrada para uma classe.
- A classificação de equipes PvM agora distingue jogadores de mobs por entidades conhecidas, sem usar "classe desconhecida" como sinônimo de inimigo. Nomes de NPCs do combate de Missiz Frizz foram acrescentados ao catálogo.
- Cards públicos de partidas antigas reavaliam classe, modo e equipes a partir da telemetria persistida, sem alterar os registros no Supabase.
- O vencedor continua `Indefinido` quando o registro não confirma uma equipe vencedora (lutas sem K.O. ou sem eliminação de equipe). Nem o destaque/MVP isolado, nem o K.O. de um único boss em meio a mobs vivos é usado para inventar o resultado.
- Foram adicionados testes de regressão para feitiços de Beléfone e Sadida, proteção contra classificar mobs como jogadores e distribuição de times PvM.
- O cliente Supabase foi extraído para `services/supabase_client.py`, com credenciais injetáveis, fallback por ambiente e acesso opcional a `st.secrets`; o módulo `services.database` mantém a API compatível e `.clear()`.
- Os serviços de configuração e download deixaram de importar Streamlit no topo e usam cache da biblioteca padrão; `analytics/` e `services/` podem ser importados sem Streamlit.
- A inferência comunitária foi isolada em Python puro; a consulta ao histórico público ficou na camada de repositório, mantendo a janela de 90 dias, confiança mínima 80 e resultado `Desconhecida` em conflitos.
- A normalização de eventos legados e canônicos foi centralizada em `analytics/event_normalizer.py`, compartilhada por insights e visualizações públicas.
- O banco foi modularizado em repositórios coesos dentro de `services/repositories/`; `services/database.py` virou uma fachada de compatibilidade, sem exigir alterações nos imports existentes.
- Foram removidos apenas os itens mortos confirmados: `carregar_historico_personagem`, `buscar_jogadores_global` e `_extrair_boss_pvm`; o histórico autenticado e o dual-write foram preservados.
- A busca pública por perfil passou a aceitar tags Ankama pela view mascarada `public_profiles`, respeitando `ankama_tag_publica`.
- O limite dos participantes nos cards públicos recentes e no histórico de perfis foi padronizado em `MAX_PLAYERS_PER_TEAM = 6`; ambos mostram seis nomes por equipe e omitem excedentes, como invocações e mobs.
- Os cards compactos do histórico passaram a expandir verticalmente para acomodar seis jogadores sem corte, com o controle lateral alinhado ao centro.
- Foram adicionados testes para confirmar os seis nomes e o truncamento de participantes extras nos dois tipos de card.
- Participantes sem classe identificada agora usam um ícone tático neutro nos cards públicos e de perfil, com dimensões alinhadas às demais classes; o histórico de perfil exibe vitória ou derrota pela perspectiva do jogador.
- O relatório detalhado permite baixar um card PNG 800x420 para Discord, renderizado localmente com Pillow, incluindo equipes, Score TT, MVP/SVP e os destaques de dano, cura e mitigação.
- O catálogo de chefes passou a ser sincronizado da Enciclopédia oficial: chefes de calabouço são identificados por drops com “Ficha” e Chefes Supremos pela família oficial.
- A lista sincronizada contém 136 chefes (114 de calabouço e 22 Supremos); três registros sem nome na fonte foram sinalizados e ignorados.
- A suíte completa passou de 96 para 102 testes na base de 7 de dezembro de 2026, incluindo casos de extração dos drops, paginação, Chefes Supremos e preservação do combate contra o Piu Real.

## 1. Resumo executivo

O Wakfu Combat Analytics alcançou um ciclo funcional completo:

**Wakfu → log local → parser → telemetria normalizada → validação → Companion Agent → filtro de Estase → Supabase → dashboard**

A plataforma possui contrato de dados versionado, deduplicação por SHA-256, Score TT 1.1, detecção automática de dificuldade (Estase) por PV de chefe, RLS, modelo canonico de entidades, observabilidade local, empacotamento Windows e uma suíte automatizada. O modelo de privacidade prevê perfis públicos; somente a exibição da tag Ankama pode ser ocultada pelo usuário. A visibilidade de partidas continua sujeita às regras próprias.

A entrega recente adicionou o cadastro pela máquina do usuário: o Companion Agent consulta o perfil público da Ankama pela rede local, vincula os personagens encontrados ao perfil Supabase e permite a criação da conta sem depender da consulta HTTP bloqueada pelo servidor do Streamlit. O site mantém o login e passou a orientar o download do Companion para novos cadastros, removendo o formulário duplicado e o bloco público de onboarding. O Supabase de staging já passou pela auditoria RLS, pelo teste E2E e pela reconciliação dos IDs legado/canônico; a aplicação em produção ainda depende de backup e homologação explícita. O código está publicado no GitHub em `https://github.com/FabioHVM/wakfu-combat-analytics`.

O Companion agora também permite sincronizar personagens Ankama manualmente e tenta atualizá-los silenciosamente uma vez por dia ao abrir uma sessão conectada. Nomes, classes e níveis são enviados à entidade canônica `characters`, e a lista do perfil é atualizada; a data só é gravada após as gravações remotas confirmarem sucesso. A migration que adiciona `characters.level` e as alterações locais de grants ainda precisam ser aplicadas e homologadas em staging.

A sincronização de partidas passou a incluir um marcador local por usuário e partida. Uma mesma conta não reenvia combate já processado; a mesma luta enviada por outra conta pode vincular os participantes à nova conta sem duplicar a partida. No banco, a migração `20261208_match_deduplication_by_user.sql` substitui a unicidade global da fila por uma unicidade composta de `match_id` e `user_id`.

A Conta Ankama passou a ser pública por padrão no código de novas contas. A migration `20261209_ankama_public_by_default.sql` foi criada para tornar novos perfis públicos por padrão e normalizar perfis existentes ao ser aplicada. O usuário pode alterar essa preferência posteriormente no painel de privacidade dentro do site. A sincronização de personagens usa o RPC proprietário `upsert_own_profile`, evitando atualizações diretas inseguras em `profiles`.

Na camada de ingestão PvM, o sistema agora filtra lutas de calabouço antes da gravação no banco: apenas vitórias contra chefes catalogados são persistidas, exigindo **Estase $\ge 5$** para calabouços abaixo do nível 200 e **Estase $\ge 2$** para calabouços de nível 200 ou superior, registrando `stasis_level`, `boss_max_hp` e `content_type` para viabilizar o futuro ranking de classes por calabouço e dificuldade.

A versão atual é adequada para um piloto fechado após a homologação de staging. Os principais pontos que ainda devem ser concluídos antes de um lançamento público são:

1. Aplicar e validar as migrações restantes em produção, incluindo `characters.level`, `20261209_ankama_public_by_default.sql` e as colunas/constraints de `stasis_level` em `combates` e `matches`, com backup prévio.
2. Executar o dry-run pós-reconciliação e o audit RLS no projeto real.
3. Fazer uma revisão com usuários competitivos e organizadores.
4. Publicar o primeiro instalador em GitHub Releases e construir benchmarks e o ranking de classes por calabouço e Estase.

## 2. Estado atual da plataforma

### 2.1 Companion Agent

O agente desktop oferece:

- Monitoramento do `wakfu_chat.log`.
- Detecção de fim de combate.
- Sincronização automática com Supabase.
- Fila local offline.
- Marcador local de partidas sincronizadas por conta.
- Retentativas de envio sem reprocessamento silencioso da mesma luta.
- Sessão persistida localmente.
- Ícone na bandeja do Windows.
- Status de parsing e sincronização.
- Contador de partidas processadas e enviadas.
- Exportação sanitizada de diagnóstico em ZIP.
- Botão configurável no dashboard para baixar o Companion Agent.
- Cadastro de conta com e-mail, senha, nickname, servidor e tag Ankama.
- Busca opcional de personagens no perfil público da Ankama feita pela rede local do usuário.
- Persistência dos personagens encontrados no perfil Supabase durante o cadastro.
- Botão "Sincronizar Personagens Ankama" na tela conectada e atualização automática diária ao abrir o Companion.
- Atualização de personagens, classes e níveis no perfil e na tabela canônica `characters`; a sincronização roda em segundo plano e pode ser repetida manualmente.
- A data da última sincronização bem-sucedida fica na sessão local; falhas da Ankama ou do Supabase não bloqueiam uma nova tentativa no mesmo dia.
- Cadastro resiliente: a conta pode ser criada mesmo quando a Ankama bloqueia temporariamente a consulta.
- Empacotamento one-file em `WakfuCombatSync.exe`.
- Verificação pré-build que bloqueia secrets, sessões, logs e filas locais.
- Binário atualizado versionado em `dist/WakfuCombatSync.exe`.
- Hash SHA-256 registrável no GitHub Release. O build atual é `03A7D9FDF928EC7C14800F34B981F754DE7D1E973DD1B1B6E3D2A9ABAA1556C6`.

O export não inclui o token de sessão.

### 2.2 Parser, telemetria e detecção de Estase

O motor identifica:

- Dano causado e recebido.
- Cura.
- Armadura e escudos.
- Dano tanqueado.
- Controle de PA e PM (removido, gerado e concedido).
- Remoção de resistência.
- Invocações.
- Efeitos periódicos.
- Nocautes por turno.
- Resultado, participantes e equipes.
- Nível de Estase em calabouços PvM (`services/stasis_detector.py`) pelo cálculo do PV máximo real perdido pelo chefe derrotado ($\sum \text{Dano em PV} - \sum \text{Cura em PV}$).

O parser possui versão `1.0`. O `match_id` SHA-256 é determinístico pelos participantes e por todos os eventos normalizados, incluindo magia e detalhes; a chave não depende apenas dos primeiros 15 eventos.

O reconhecimento de chefes também passou a usar evidência da Enciclopédia, além dos critérios legados por alcunha. `scripts/sincronizar_bosses_ankama.py` classifica chefes de calabouço quando algum drop contém “Ficha” e Chefes Supremos pela família “Chefes Supremos”, gerando `data/wakfu_bosses_pt.json`. Complementarmente, `scripts/generate_dungeon_stasis_catalog.py` e `scripts/classify_by_stones.py` consolidam `config/dungeon_stasis_catalog.json`, classificando cada chefe pelo tipo de instância (`2_room`, `3_room`, `4_room`, `3_player` e `ultimate_boss`) através das pedras de drop (*Pedra da Velocidade*, *Pedra do Equilíbrio*, *Pedra da Aventura*, *Pedra da Amizade* e *Pedra Suprema*) e aplicando as curvas oficiais de escalabilidade de Estase sobre o PV base (100% = Estase 2). O detector consulta os nomes exatos do catálogo, sem confundir outros Pius com chefes. O Piu Real é identificado pelo drop “Ficha Rudimentar”.

Na coleta de 7 de dezembro de 2026, foram gerados 136 registros: 114 chefes de calabouço e 22 Supremos. Três entradas sem nome (IDs 5931, 5932 e 5933) foram sinalizadas e ignoradas. A URL antiga com `monster_type[]=boss` não filtra os resultados atuais; o sincronizador percorre a paginação real e valida a contagem para não tratar todos os monstros como chefes. Para atualizar o catálogo, execute `python scripts\sincronizar_bosses_ankama.py` na raiz do projeto e reinicie o aplicativo.

A classificação usa o modo PvP/PvM explícito do log quando disponível, preservando a detecção de chefes e mobs conhecidos. Chefes como Missiz Frizz também são reconhecidos quando o nome do participante inclui a alcunha. Beléfone e Sadida têm mapeamentos explícitos de feitiços; os ícones locais de ambas as classes são carregados pelo nome da classe.

Nos relatórios públicos, partidas históricas têm classes, equipes, vencedor PvM por eliminação e badges MVP/SVP recalculados para exibição a partir dos eventos e nomes de entidades persistidos. A inferência de classe ignora chefes, monstros e invocações reconhecidos, para que uma magia de Beléfone usada por um mob não transforme o mob em jogador Beléfone. Essa correção de apresentação não regrava os registros originais do Supabase.

Foi adicionado `scripts/reconcile_legacy_match_ids.py` para recalcular os IDs com os eventos normalizados já persistidos nos modelos legado e canônico. O modo padrão é `--dry-run`; `--apply` é explícito. Duplicatas são consolidadas preservando os vínculos dos participantes, e referências canônicas ao registro legado sobrevivente são atualizadas antes da remoção de duplicatas. A execução requer `SUPABASE_URL` e `SUPABASE_SERVICE_ROLE_KEY`.

### 2.3 Classes e identificação

A detecção de classe usa:

- Catálogo de feitiços.
- Normalização de aliases.
- Perfil Ankama quando disponível.
- Diferenciação entre humanos, chefes, mobs e invocações.
- Identificação de Beléfone pelos 18 feitiços ativos informados e de Sadida pelos feitiços observados nos casos reais.
- Bloqueio de inferência de classe jogável para mobs e chefes conhecidos, mesmo quando a telemetria associa a eles uma magia do catálogo de classes.
- Conservadorismo: conflitos ou falta de evidência permanecem como `Desconhecida`.
- Inferência comunitária auxiliar para participantes ainda desconhecidos: considera partidas públicas recentes e validadas do mesmo personagem/servidor, e só escolhe uma classe quando a evidência concorda.

A inferência comunitária usa uma janela de 90 dias e confiança mínima de 80. Se houver classes diferentes, dados insuficientes ou nenhuma associação segura entre personagem e servidor, o resultado continua `Desconhecida`. Ela é aplicada no salvamento em nuvem; o parser offline não consulta o Supabase.

A camada `analytics/` recebe registros já carregados e não consulta o Supabase. Eventos legados e canônicos são convertidos por `analytics/event_normalizer.py`, que também fornece a normalização padrão de nomes de personagens. A consulta que localiza personagem, participantes e partidas públicas foi distribuída entre os repositórios de `services/repositories/`, enquanto `services/database.py` mantém uma fachada de compatibilidade para UI, Companion e testes. A configuração e criação do cliente ficam em `services/supabase_client.py`. O cliente aceita `url` e `key` injetáveis, prioriza variáveis de ambiente e consulta `st.secrets` apenas quando Streamlit está disponível. O cache e o carregamento do Companion usam `functools.lru_cache`, e os módulos de `analytics/` e `services/` são importáveis sem Streamlit instalado.

### 2.4 Score TT 1.1

O Score TT (`services/score_tt.py`) foi recalibrado com princípios de modelos competitivos (OP Score / Mobalytics GPI) para:

- Normalizar a participação relativa entre participantes (soma fechada em `100,00 pts`).
- Evitar inflação por drenagem de PA/PM: peso base reduzido (`4.5`) com retorno decrescente sublinear ($\sqrt{\text{excedente}}$ acima de 8 PA/PM) e normalização pela escala de volume médio de dano/cura da luta.
- Valorizar utilidade ofensiva de suporte: `PA_PM_Concedido` (peso `4.0`) soma diretamente no pilar Suporte ao lado de curas e escudos aliados.
- Premiar conversão de vantagem e sobrevivência: multiplicador de `+8%` para sobreviventes e até `+10%` proporcionais à participação em abates (KP) nos turnos de K.O. inimigo.
- Diferenciar dano aliado, inimigo e próprio.
- Separar MVP e SVP, impedindo MVP nocauteado e bloqueando monstros/chefes PvM de receberem SVP.
- Exigir confirmação de vencedor para seleção competitiva.

### 2.5 Dashboard

O dashboard Streamlit oferece:

- Perfil público com preferência independente para exibição da tag Ankama.
- Histórico de partidas em layout compacto de duas colunas, estilo OP.GG.
- Filtros rápidos por modo e classe, maestria por classe com nível atual e aliados frequentes.
- Cards expansíveis com MVP/SVP, Score TT, badges de insights e comparação das métricas dos participantes.
- Modal **Perfil GPI** com radar hexagonal (incluindo modo VS), insights táticos, ranking de contribuição das magias com ícones locais (`assets/spells/`) e exportação em PNG com ícones integrados.
- Cards públicos recentes e histórico de perfil exibem até seis participantes por equipe, conforme `config.constants.MAX_PLAYERS_PER_TEAM`; os cards do histórico expandem a altura sem cortar as linhas.
- Ordenação do histórico público pelo `match_timestamp` da luta, evitando que reenvios alterem a posição cronológica.
- Timeline por turno.
- Análise de equipe.
- Comparação de personagens.
- Visualizações Plotly.
- Configuração manual de equipes, classes e vencedor.
- Filtros por PvP e PvM.
- Rotas públicas e visualização pública dedicada (`ui/public_view.py`, `analytics/public_routes.py`).
- Reconciliação de classes, modo, vencedor PvM e badges MVP/SVP na exibição de partidas públicas antigas, usando os eventos já armazenados e sem alterar os dados remotos.
- Resultado público permanece `Indefinido` se a partida não tiver um vencedor confirmado; destaque por pontuação isolado não é tratado como prova de vitória.
- Insights de partida (`analytics/match_insights.py`) e histórico de perfil (`services/profile_history.py`).
- Login único no popover da barra superior, com criação de conta orientada ao Companion Agent.
- Remoção do bloco público duplicado de onboarding/download; o instalador continua disponível no fluxo de login e em estados próprios do perfil.

## 3. Distribuição e código-fonte

- Repositório Git: `https://github.com/FabioHVM/wakfu-combat-analytics`.
- Branch principal: `main`.
- Commit inicial registrado: `75089d0`.
- Última base sincronizada antes desta entrega: `d1a09ed` (`main` e `origin/main`).
- Secrets locais protegidos pelo `.gitignore`.
- Executáveis, caches, ambientes virtuais, logs e filas locais excluídos do versionamento.
- Link de download do Companion Agent configurável por `COMPANION_DOWNLOAD_URL` no Streamlit.

## 4. Modelo de dados

### Entidades legadas

- `profiles`.
- `combates` (incluindo `stasis_level`, `boss_max_hp` e `content_type`).
- `combate_participantes`.
- `logs_pendentes`.
- `telemetry_events`.

### Entidades canonicas

- `profiles`: conta e preferências.
- `characters`: personagem, classe, nível e servidor.
- `matches`: partida, resultado, timestamp, telemetria e metadados de calabouço (`dungeon_name`, `adjusted_level`, `stasis_level`, `boss_max_hp`, `content_type`).
- `match_participants`: vínculo com perfil, personagem, equipe e métricas.

As tabelas canonicas foram criadas em migração própria e recebem backfill das entidades legadas. O envio atual replica dados nos dois modelos enquanto a transição é concluída.

### Migrações principais

- Contrato canonico de telemetria.
- Reforço da deduplicação.
- RLS e privacidade.
- Integridade e observabilidade.
- Separação das entidades canonicas.
- Índices por perfil, personagem, temporada e timestamp.
- Enforcement de consentimento público.
- Visibilidade Ankama e claim global (`20261126_ankama_visibility_and_global_claim.sql`).
- Perfis públicos por padrão e preferência separada para exibição da tag Ankama (`20261127_public_profiles_ankama_privacy_only.sql`).
- Concessão explícita de leitura da view pública de perfis (`20261202_restrict_public_profiles_grants.sql`).
- Proteção por grants de coluna para impedir leitura direta de `ankama_tag`, mantendo a view pública mascarada (`20261203_profiles_ankama_column_privacy.sql`). A migration foi aplicada e validada no staging.
- Cascade do relacionamento `match_participants.match_id` durante reconciliação de IDs (`20261204_match_participants_match_id_update_cascade.sql`).
- Concessão de `select`, `update` e `delete` em tabelas de reconciliação para `service_role` (`20261205_reconcile_service_role_table_grants.sql`). Essas migrações foram incluídas no repositório, mas não substituem a homologação real no Supabase.
- Grants autenticados para escrita de perfil sem leitura direta de `ankama_tag`, além da recriação da view mascarada e RPC `upsert_own_profile` (`20261206_profiles_authenticated_write_grants.sql`).
- Coluna `characters.level` com validação de valor não negativo (`20261207_characters_level.sql`), usada pela sincronização recorrente do Companion. A migração precisa ser aplicada em staging antes de habilitar a sincronização contra o banco remoto.
- Deduplicação da fila por jogador e partida (`20261208_match_deduplication_by_user.sql`) aplicada no projeto remoto informado pelo usuário. A chave composta permite vincular uma luta já existente a outros participantes sem permitir repetição da mesma partida pela mesma conta.
- Conta Ankama pública por padrão no fluxo do Companion (`20261209_ankama_public_by_default.sql`), com alteração posterior disponível no painel de privacidade do site. A migration foi adicionada ao repositório e ainda aguarda aplicação e homologação no Supabase.
- Colunas `stasis_level`, `boss_max_hp` e `content_type` com constraints `NOT VALID` (`stasis_level >= 5` para nível $< 200$ e `stasis_level >= 2` para nível $\ge 200$) e índices parciais de ranking em `combates` e `matches`.

## 5. Segurança e privacidade

### Controles implementados

- RLS em perfis, partidas, participantes e fila privada.
- A migração de 27/11 define perfis públicos por padrão e atualiza perfis existentes para `is_publico = true` e `consentimento_compartilhamento = true`.
- A tag Ankama é pública por padrão em cadastros novos; o usuário pode desativar `ankama_tag_publica` no painel de privacidade do site. A normalização dos perfis existentes dependerá da aplicação da migration `20261209_ankama_public_by_default.sql`.
- A migração de 02/12 concede leitura da view `public_profiles` a `anon` e `authenticated`; a migração de 03/12 restringe a leitura direta de `ankama_tag` em `profiles` e expõe o valor apenas pela view, com `security_barrier` e `NULL` quando a preferência está desabilitada. O aplicativo foi ajustado para não selecionar a coluna protegida diretamente.
- A leitura de perfis e personagens passa a ser pública; partidas continuam sujeitas aos campos de visibilidade e às policies do remetente.
- Escritura restrita ao proprietário ou remetente.
- Exclusão remove fila, eventos pessoais e vínculos.
- Dados comunitários são preservados anonimizados.

Essa migração torna públicos os perfis existentes e define esse comportamento como padrão. A única opção de ocultação de perfil é a tag Ankama. As migrações de privacidade foram aplicadas e validadas no staging; produção ainda aguarda backup e aplicação controlada.

### Controles e homologação disponíveis

- Migração de exclusão segura por RPC `delete_own_user_data`.
- Script read-only de auditoria RLS, grants por coluna, policies de visibilidade de partidas, view mascarada, RPC e índices.
- Script E2E destrutivo opt-in exclusivamente para staging; verifica perfis/personagens públicos, visibilidade da tag, partidas privadas e exclusão/anonimização.
- Testes locais de exclusão por RPC e preservação de dados comunitários.

### Estado da homologação e controles pendentes

- A auditoria RLS no staging foi concluída com todos os controles em `PASS`.
- O E2E de staging foi concluído com perfis públicos, tag mascarada, partidas privadas, deduplicação e exclusão ponta a ponta.
- A reconciliação foi aplicada no staging: `45` grupos tiveram referências atualizadas na primeira execução; o pós-aplicação retornou `0` novos mapeamentos e nenhum registro incompleto.
- Os dados legados e canônicos não devem mais exigir reconciliação no staging, mas o dry-run deve ser repetido antes de tocar a produção.
- `20261207_characters_level.sql` ainda precisa ser aplicada e homologada em staging para validar o nível dos personagens; confirmar que a sessão autenticada faz upsert apenas dos próprios personagens.
- `20261209_ankama_public_by_default.sql` precisa ser aplicada e validada antes da normalização remota dos perfis existentes; até lá, os usuários remotos continuam sujeitos ao valor já armazenado em `ankama_tag_publica`.
- Produção ainda aguarda backup, aplicação das migrações validadas e nova auditoria RLS.

O E2E recebeu `SUPABASE_URL` como URL raiz do projeto Supabase e concluiu a homologação em staging. Antes de qualquer execução adicional, confirme que o valor não seja o endpoint JWKS (`/auth/v1/.well-known/jwks.json`) nem pertença ao ambiente de produção. O arquivo local permanece ignorado pelo Git.

## 6. Integridade e qualidade

O validador rejeita ou alerta para:

- `match_id` ausente ou invalido.
- Menos de dois participantes.
- Eventos vazios ou colunas obrigatórias ausentes.
- Turnos menores que um.
- Valores negativos.
- Vencedor fora das equipes participantes.
- Nocaute de participante desconhecido.
- Actor ou alvo fora dos participantes.
- Ordem temporal monotônica invalida.
- Intervalo temporal invalido.
- Tipos de evento desconhecidos.
- Combates PvM sem chefe catalogado derrotado ou abaixo do Estase mínimo exigido para a faixa de nível da instância.

A confiança começa em 100 e é reduzida por tipos desconhecidos, falta de equipes, falta de vencedor e erros estruturais.

## 7. Observabilidade

O agente registra localmente:

- Tipo e resultado do evento.
- `match_id`.
- Versão do parser e do esquema.
- Detalhes da operação.
- Duração em milissegundos.

O painel agrega:

- Taxa diária de eventos ignorados.
- Falhas de sincronização no dia.
- Latência média de ingestão.
- Volume diário de partidas.
- Fila offline.
- Última sincronização.

O JSONL local é protegido no export, que não inclui token ou sessão.

## 8. Qualidade automatizada

A suíte automatizada cobre, entre outros:

- Contrato da telemetria.
- Parser com fixture anonimizada.
- Hash deterministico e deduplicação.
- Integridade de turnos e vencedores.
- Normalização e equilíbrio de pesos do Score TT.
- Casos de PvP, PvM e entidades ignoradas.
- Instrumentação do agente.
- Export seguro sem sessão.
- Integração Supabase mockada.
- Fila offline com recuperação e esgotamento.
- Fluxo completo com partida simulada.
- Build seguro do executável Windows.
- Detecção e restauração de personagens.
- Sincronização Ankama manual/diária, atualização de perfil e entidade canônica e retentativa após falha.
- Exclusão segura pela RPC no Supabase.
- Auditoria dos scripts de staging.
- Insights de partida, histórico de perfil, rotas públicas e visibilidade pública no banco.
- Detecção de log e ícone de personagem no agente.
- Classificação com modo explícito, mapeamento dos feitiços de Beléfone e Sadida, proteção contra inferência de classe em mobs e hash que considera todos os eventos.
- Regressões de times PvM com participantes desconhecidos, mobs com nomes conhecidos e resultado público indeterminado quando não há vencedor confirmado.
- Extração do catálogo oficial de chefes por drop de fichas, reconhecimento de Chefes Supremos e preservação da luta contra o Piu Real sem classificar Pius comuns como chefes.
- Reconciliação/mesclagem de IDs legado e canônico e preservação de vínculos dos participantes.
- Inferência comunitária conservadora: histórico consistente, conflito de classes e descarte de evidência privada, antiga ou abaixo da confiança mínima.
- Marcador local por conta para impedir repetição silenciosa da mesma luta.
- Vinculação da mesma partida por contas diferentes e ordenação do histórico pela data real da partida.
- Conta Ankama pública por padrão no fluxo de cadastro, com opção de ocultação no perfil.
- Cliente Supabase configurável por injeção, com fallback por ambiente e integração opcional com Streamlit.
- Importação de `analytics/` e `services/` sem Streamlit e inferência comunitária separada da consulta ao banco.
- Normalização compartilhada de eventos legados/canônicos e nomes de personagens, com testes de equivalência.
- Busca pública por tag Ankama pela view mascarada `public_profiles` e remoção segura das duplicidades não utilizadas confirmadas.
- Modularização do banco em repositórios de autenticação/perfil, escrita dual, consultas públicas e histórico legado.
- Cards públicos e do histórico de perfis exibem os seis primeiros participantes de cada equipe, truncando excedentes; os testes confirmam a apresentação dos nomes e o truncamento.

Últimos resultados verificáveis na base anterior:

```text
102 testes executados localmente em 7 de dezembro de 2026, todos aprovados (OK).
```

Os testes cobrem o Companion, o parser, telemetria, perfil, partidas públicas, reconciliação de IDs, histórico, rotas públicas, configuração do cliente Supabase, normalização legada/canônica, importação das camadas sem Streamlit, cards de partida com seis participantes por equipe, o card compartilhável e a sincronização do catálogo de chefes. A suíte completa é executada com `python.exe -m unittest discover -s tests`. Recomenda-se adicionar testes unitários dedicados para `services/stasis_detector.py` cobrindo as curvas dos 5 tipos de calabouço e o corte de nível `>= 200` (Estase $\ge 2$) versus `< 200` (Estase $\ge 5$).

## 9. Riscos técnicos restantes

### Supabase real

Os modelos e migrations estão implementados no repositório, mas ainda precisam ser aplicados e auditados no ambiente remoto. Em particular, a migração de privacidade torna públicos perfis existentes; revisar os dados expostos em staging antes de produção. `20261209_ankama_public_by_default.sql` foi criada e enviada ao GitHub, mas ainda aguarda aplicação remota.

### Manutenção e calibração do catálogo de Estase

Novos calabouços ou chefes com múltiplas fases/invulnerabilidades que alterem o dano líquido registrado no log podem divergir do PV base da Enciclopédia. O script `scripts/generate_dungeon_stasis_catalog.py --calibrate-log` mitiga esse risco recalibrando a curva do chefe a partir de uma run real e travando o registro com `calibrated_from_log: true`.

### Fila `logs_pendentes` com combates ignorados

Partidas PvM rejeitadas pelo gatekeeper de Estase retornam `Partida PvM ignorada:` em `salvar_combate_nuvem`. O consumidor da fila `logs_pendentes` deve garantir que esses registros sejam marcados como `processado = true` para evitar reavaliação contínua.

### Compatibilidade da deduplicação

A composição do `match_id` foi ampliada para considerar todos os eventos e seus detalhes. O script `scripts/reconcile_legacy_match_ids.py` agora recalcula IDs usando eventos salvos, identifica divergências e mescla duplicatas nos modelos legado e canônico. Antes de reprocessar logs antigos, revisar a saída do dry-run; `--apply` exige chave `service_role` e altera dados remotos.

A deduplicação agora possui duas camadas complementares: o Companion impede reenvio local da mesma luta pela mesma conta, enquanto o Supabase usa `(match_id, user_id)` na fila para permitir que uma luta comunitária seja vinculada a contas diferentes. Ao reconhecer uma partida já existente no processamento em nuvem, o serviço atualiza vínculos e participantes sem criar novo registro nem mover o timestamp original.

### Identificação humana

Jogadores sem feitiço conhecido ou perfil Ankama ainda podem permanecer como `Desconhecida`. A inferência comunitária reduz esses casos quando há histórico público, recente e consistente do mesmo personagem/servidor; conflitos continuam desconhecidos. A qualidade dessa inferência depende da associação correta do personagem e da confiança dos registros históricos.

### Crescimento de dados

Os eventos completos em JSONB devem permanecer como detalhe bruto, agora mitigado pelo descarte de lutas PvM fora das faixas competitivas de Estase. Métricas agregadas e índices serão necessários à medida que o volume crescer.

### Dependência do formato do log

Atualizações do cliente podem alterar textos e linhas. A mitigação depende de fixtures reais anonimizadas e monitoramento da taxa de eventos ignorados.

### Desempenho

Consultas comunitárias amplas exigirão índices adicionais, paginação por chave e possivelmente views ou cache antes de crescer o volume.

### Distribuição do Companion Agent

O Companion está publicado em GitHub Releases como `v1.0.0`. O dashboard usa `COMPANION_DOWNLOAD_URL` quando configurado e agora aponta por padrão para o asset da Release, inclusive em implantações sem esse Secret. O SHA-256 do artefato publicado deve continuar sendo registrado em conjunto com cada Release; a atualização automática do agente ainda não está implementada.

### Migração de frontend

Streamlit atende ao piloto, mas a evolução para Next.js ou React deve ocorrer apenas depois da API e dos contratos serem estáveis.

## 10. Próximos passos recomendados

### Marco 11 — Piloto fechado com usuários reais

Prioridade: validar qualidade, privacidade e utilidade.

- Convidar jogadores competitivos e treinadores.
- Convidar organizadores de torneios e equipes do WDA.
- Executar partidas reais PvP e PvM (validando o filtro de Estase 2+ no 200+ e Estase 5+ abaixo do 200).
- Coletar casos de erro do parser e calibrar eventuais chefes multifase via `--calibrate-log`.
- Medir a experiência dos perfis públicos e da preferência de exibição da tag Ankama.
- Registrar feedback sobre MVP, SVP e Score TT 1.1.

Critério de conclusão: pelo menos um ciclo completo de usuário com registro, sincronização, perfil, partida, privacidade e exclusão funciona sem intervenção manual.

### Marco 12 — Benchmarks e rankings por temporada e calabouço/Estase

Depois da qualidade básica ser estabilizada:

- Criar o **Ranking de Classes por Calabouço e Estase** aproveitando o índice `(dungeon_name, stasis_level)` em `matches` e `match_participants` (taxa de escolha, média de Score TT, taxa de MVP e turnos médios por dificuldade).
- Definir períodos e identificadores de temporada.
- Criar agregados por classe e posição.
- Criar comparações dentro de faixas competitivas.
- Filtrar dados por tamanho de amostra mínima.
- Marcar amostras pequenas com baixa confiança.
- Preparar rankings públicos sem revelar tags Ankama ocultas nem dados de partidas privadas.
- Criar views ou tabelas agregadas para consulta rápida.

Critério de conclusão: benchmarks e rankings de calabouço/Estase reproduzíveis e explicáveis por classe, personagem e temporada.

### Marco 13 — API estável e separação do frontend

**Etapa 1 concluída em 4 de dezembro de 2026:** a configuração do cliente Supabase foi isolada e tornou-se injetável; a inferência comunitária em `analytics/` foi separada das consultas ao banco; os serviços podem ser importados sem Streamlit.

**Etapa 2 concluída em 4 de dezembro de 2026:** eventos legados/canônicos e nomes de personagens passaram a usar utilitários compartilhados; `soma_jogador` foi reaproveitada; funções realmente mortas foram removidas; a busca por tag Ankama passou pela view pública mascarada; e o antigo `services/database.py` foi dividido em repositórios coesos atrás de uma fachada compatível.

Esta preparação modulariza as fronteiras Python sem criar endpoints FastAPI nem substituir o dashboard.

- Congelar e documentar endpoints REST.
- Separar ingestão, analytics e apresentação.
- Transformar o dashboard em consumidor da API.
- Adicionar autenticação e limites de consulta.
- Preparar exportação CSV e JSON.
- Avaliar Next.js ou React para a experiência pública.
- Preservar Python como motor analítico.

Critério de conclusão: o frontend não conhece detalhes internos do parser nem do modelo Supabase.

## 11. Sequência executável

```mermaid
flowchart LR
    A[Aplicar migracoes no Supabase] --> B[Testes RLS reais]
    B --> C[Testes de privacidade e exclusao]
    C --> D[Piloto fechado]
    D --> E[Corrigir casos reais]
    E --> F[Ranking Calabouco/Estase e Benchmarks]
    F --> G[API publica versionada]
    G --> H[Frontend independente]
```

## 12. Recomendação prática imediata

O ambiente de staging já foi homologado. A próxima etapa é preparar a produção com controle explícito:

1. Fazer o backup completo do projeto Supabase de produção.
2. Aplicar em ordem todas as migrações pendentes, incluindo `20261207_characters_level.sql`, `20261209_ankama_public_by_default.sql` e o DDL de `stasis_level` / `boss_max_hp` / `content_type` nas tabelas `combates` e `matches`, antes de usar a sincronização ampliada.
3. Executar `scripts/audit_supabase_rls.sql` em produção e exigir somente `PASS`.
4. Executar `scripts/reconcile_legacy_match_ids.py --dry-run` em produção e revisar o plano antes de qualquer alteração.
5. Aplicar `--apply --confirm-staging` somente após a aprovação formal do plano e manter o backup disponível para reversão.
6. Executar novamente o E2E com contas e dados descartáveis em um staging atualizado; não executar o teste destrutivo em produção.

Passos adicionais já preparados:

1. Revisar as tabelas e policies criadas.
2. Criar dois usuários de teste.
3. Testar perfil público com tag Ankama visível/oculta e partida privada.
4. Executar exclusão completa em uma conta teste.
5. Inserir uma partida simulada em ambos os modelos.
6. Confirmar deduplicação por `match_id`, repetição bloqueada pela mesma conta e vinculação permitida por uma segunda conta.
7. Só então iniciar o piloto fechado com usuários reais.

## 13. Conclusão

A plataforma já deixou de ser apenas um MVP local. Ela possui os blocos essenciais de uma ferramenta comunitária confiável:

- Telemetria normalizada.
- Score TT 1.1 interpretável e equilibrado entre dano, cura, suporte, tanque e controle.
- Filtro inteligente de ingestão PvM por nível de Estase (`>= 5` abaixo do nível 200 e `>= 2` no nível 200+) baseado no PV real do chefe e no catálogo classificado pelas 5 pedras de calabouço.
- Duplicação controlada.
- Reconciliação explícita de IDs legados e inferência comunitária conservadora de classes.
- Integridade validada.
- Privacidade e RLS.
- Fila resiliente.
- Observabilidade.
- Pipeline automatizado.
- Repositório publicado no GitHub.
- Download do Companion disponível no login e no contexto adequado do perfil.
- Cadastro através do Companion, com busca Ankama pela rede local do usuário.
- Personagens vinculados ao perfil durante o cadastro e persistidos no Supabase.
- Build seguro e auditável do Companion Agent, com executável atualizado no repositório.
- Página pública sem o onboarding duplicado de sincronização.
- Reconciliação de IDs legado/canônico com proteção por grants e cascade.
- Homologação E2E concluída no staging, com auditoria RLS total em `PASS`.
- Reconciliação aplicada no staging e estabilizada no pós-aplicação, sem registros incompletos ou novos mapeamentos pendentes.
- Configuração e cliente Supabase extraídos para `services/supabase_client.py`, preservando a compatibilidade de `services.database.get_supabase_client` e seu método `.clear()`.
- Camada `analytics/` sem acesso de rede ou cliente Supabase; o carregamento do histórico comunitário pertence aos repositórios de serviço.
- Normalizador compartilhado para eventos legados/canônicos e nomes de personagens, com agregados reutilizando `soma_jogador`.
- Serviço modularizado em `services/repositories/`, com `services/database.py` preservado como fachada compatível para o piloto.
- Busca pública por tag Ankama pela view mascarada `public_profiles`, sem consultar diretamente dados ocultos.
- Serviços importáveis sem Streamlit, com acesso opcional a `st.secrets` apenas em runtime e cache via `functools.lru_cache`.
- Cards de partidas públicas e histórico de perfil com limite padronizado de seis participantes por equipe, layout sem corte e testes para nomes e excedentes.
- Dedução de vitória PvM por eliminação dos mobs, bloqueio de SVP para mobs/chefes e reconciliação automática das partidas salvas na exibição pública.
- Ícones de magias carregados em cache local e exibidos no modal Perfil GPI e no card PNG exportado.
- Catálogo da Enciclopédia oficial com 136 chefes identificados por drop de ficha ou família de Chefe Supremo; o Piu Real é classificado corretamente e Pius comuns permanecem mobs.
- Sincronizador paginado com intervalo de requisições, validação da contagem da fonte e aviso para registros sem nome.

O principal direcionamento agora não é adicionar mais funcionalidades ao dashboard. É estabilizar o sistema real, validar o Supabase, medir a qualidade com partidas reais e só então expandir os rankings de calabouço/Estase, benchmarks, endpoints FastAPI e frontend público independente.