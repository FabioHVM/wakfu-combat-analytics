# Relatório Completo — Wakfu Combat Analytics

Data: 3 de dezembro de 2026

## 1. Resumo executivo

O Wakfu Combat Analytics alcançou um ciclo funcional completo:

**Wakfu → log local → parser → telemetria normalizada → validação → Companion Agent → Supabase → dashboard**

A plataforma possui contrato de dados versionado, deduplicação por SHA-256, Score TT 1.0, RLS, modelo canonico de entidades, observabilidade local, empacotamento Windows e uma suíte automatizada. O modelo de privacidade prevê perfis públicos; somente a exibição da tag Ankama pode ser ocultada pelo usuário. A visibilidade de partidas continua sujeita às regras próprias.

A entrega mais recente adicionou o cadastro pela máquina do usuário: o Companion Agent consulta o perfil público da Ankama pela rede local, vincula os personagens encontrados ao perfil Supabase e permite a criação da conta sem depender da consulta HTTP bloqueada pelo servidor do Streamlit. O site mantém o login e passou a orientar o download do Companion para novos cadastros, removendo o formulário duplicado e o bloco público de onboarding. As migrações recentes de reconciliação e de proteção da tag estão no repositório, mas sua validação no Supabase remoto continua pendente. O código está publicado no GitHub em `https://github.com/FabioHVM/wakfu-combat-analytics`.

O Companion agora também permite sincronizar personagens Ankama manualmente e tenta atualizá-los silenciosamente uma vez por dia ao abrir uma sessão conectada. Nomes, classes e níveis são enviados à entidade canônica `characters`, e a lista do perfil é atualizada; a data só é gravada após as gravações remotas confirmarem sucesso. A migration que adiciona `characters.level` e as alterações locais de grants ainda precisam ser aplicadas e homologadas em staging.

A versão atual é adequada para um piloto fechado. Os principais pontos que ainda devem ser concluídos antes de um lançamento público são:

1. Executar todas as migrações e a auditoria RLS no projeto Supabase staging.
2. Executar o teste E2E de contas, privacidade, duplicidade e exclusão.
3. Fazer uma revisão com usuários competitivos e organizadores.
4. Publicar o primeiro instalador em GitHub Releases e construir benchmarks.

## 2. Estado atual da plataforma

### 2.1 Companion Agent

O agente desktop oferece:

- Monitoramento do `wakfu_chat.log`.
- Detecção de fim de combate.
- Sincronização automática com Supabase.
- Fila local offline.
- Retentativas de envio.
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
- Hash SHA-256 registrável no GitHub Release.

O export não inclui o token de sessão.

### 2.2 Parser e telemetria

O motor identifica:

- Dano causado e recebido.
- Cura.
- Armadura e escudos.
- Dano tanqueado.
- Controle de PA e PM.
- Remoção de resistência.
- Invocações.
- Efeitos periódicos.
- Nocautes por turno.
- Resultado, participantes e equipes.

O parser possui versão `1.0`. O `match_id` SHA-256 é determinístico pelos participantes e por todos os eventos normalizados, incluindo magia e detalhes; a chave não depende apenas dos primeiros 15 eventos.

A classificação usa o modo PvP/PvM explícito do log quando disponível, preservando a detecção de mobs conhecidos. Isso evita classificar duelos de classes ainda desconhecidas como PvM. Belefone foi incluído no catálogo de classes e seu ícone local é reconhecido; a detecção automática da classe ainda depende do catálogo de magias ou do perfil Ankama.

Foi adicionado `scripts/reconcile_legacy_match_ids.py` para recalcular os IDs com os eventos normalizados já persistidos nos modelos legado e canônico. O modo padrão é `--dry-run`; `--apply` é explícito. Duplicatas são consolidadas preservando os vínculos dos participantes, e referências canônicas ao registro legado sobrevivente são atualizadas antes da remoção de duplicatas. A execução requer `SUPABASE_URL` e `SUPABASE_SERVICE_ROLE_KEY`.

### 2.3 Classes e identificação

A detecção de classe usa:

- Catálogo de feitiços.
- Normalização de aliases.
- Perfil Ankama quando disponível.
- Diferenciação entre humanos, chefes, mobs e invocações.
- Conservadorismo: conflitos ou falta de evidência permanecem como `Desconhecida`.
- Inferência comunitária auxiliar para participantes ainda desconhecidos: considera partidas públicas recentes e validadas do mesmo personagem/servidor, e só escolhe uma classe quando a evidência concorda.

A inferência comunitária usa uma janela de 90 dias e confiança mínima de 80. Se houver classes diferentes, dados insuficientes ou nenhuma associação segura entre personagem e servidor, o resultado continua `Desconhecida`. Ela é aplicada no salvamento em nuvem; o parser offline não consulta o Supabase.

### 2.4 Score TT 1.0

O Score TT foi formalizado para:

- Normalizar a participação relativa entre participantes.
- Evitar inflação por PA/PM concedido.
- Diferenciar dano aliado, inimigo e próprio.
- Separar MVP e SVP.
- Impedir MVP nocauteado.
- Exigir confirmação de vencedor para seleção competitiva.

### 2.5 Dashboard

O dashboard Streamlit oferece:

- Perfil público com preferência independente para exibição da tag Ankama.
- Histórico de partidas.
- Timeline por turno.
- Análise de equipe.
- Comparação de personagens.
- Visualizações Plotly.
- Configuração manual de equipes, classes e vencedor.
- Filtros por PvP e PvM.
- Rotas públicas e visualização pública dedicada (`ui/public_view.py`, `analytics/public_routes.py`).
- Insights de partida (`analytics/match_insights.py`) e histórico de perfil (`services/profile_history.py`).
- Login único no popover da barra superior, com criação de conta orientada ao Companion Agent.
- Remoção do bloco público duplicado de onboarding/download; o instalador continua disponível no fluxo de login e em estados próprios do perfil.

## 3. Distribuição e código-fonte

- Repositório Git: `https://github.com/FabioHVM/wakfu-combat-analytics`.
- Branch principal: `main`.
- Commit inicial registrado: `75089d0`.
- Última base sincronizada antes desta entrega: `21daba9` (`main` e `origin/main`).
- Secrets locais protegidos pelo `.gitignore`.
- Executáveis, caches, ambientes virtuais, logs e filas locais excluídos do versionamento.
- Link de download do Companion Agent configurável por `COMPANION_DOWNLOAD_URL` no Streamlit.

## 4. Modelo de dados

### Entidades legadas

- `profiles`.
- `combates`.
- `combate_participantes`.
- `logs_pendentes`.
- `telemetry_events`.

### Entidades canonicas

- `profiles`: conta e preferências.
- `characters`: personagem, classe, nível e servidor.
- `matches`: partida, resultado, timestamp e telemetria.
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
- Proteção por grants de coluna para impedir leitura direta de `ankama_tag`, mantendo a view pública mascarada (`20261203_profiles_ankama_column_privacy.sql`). Essa migração está no repositório e ainda precisa ser aplicada em staging.
- Cascade do relacionamento `match_participants.match_id` durante reconciliação de IDs (`20261204_match_participants_match_id_update_cascade.sql`).
- Concessão de `select`, `update` e `delete` em tabelas de reconciliação para `service_role` (`20261205_reconcile_service_role_table_grants.sql`). Essas migrações foram incluídas no repositório, mas não substituem a homologação real no Supabase.
- Grants autenticados para escrita de perfil sem leitura direta de `ankama_tag`, além da recriação da view mascarada e RPC `upsert_own_profile` (`20261206_profiles_authenticated_write_grants.sql`).
- Coluna `characters.level` com validação de valor não negativo (`20261207_characters_level.sql`), usada pela sincronização recorrente do Companion. A migração precisa ser aplicada em staging antes de habilitar a sincronização contra o banco remoto.

## 5. Segurança e privacidade

### Controles implementados

- RLS em perfis, partidas, participantes e fila privada.
- A migração de 27/11 define perfis públicos por padrão e atualiza perfis existentes para `is_publico = true` e `consentimento_compartilhamento = true`.
- A tag Ankama só é exibida quando `ankama_tag_publica` está habilitado.
- A migração de 02/12 concede leitura da view `public_profiles` a `anon` e `authenticated`; a migração de 03/12 restringe a leitura direta de `ankama_tag` em `profiles` e expõe o valor apenas pela view, com `security_barrier` e `NULL` quando a preferência está desabilitada. O aplicativo foi ajustado para não selecionar a coluna protegida diretamente.
- A leitura de perfis e personagens passa a ser pública; partidas continuam sujeitas aos campos de visibilidade e às policies do remetente.
- Escritura restrita ao proprietário ou remetente.
- Exclusão remove fila, eventos pessoais e vínculos.
- Dados comunitários são preservados anonimizados.

Essa migração torna públicos os perfis existentes e define esse comportamento como padrão. A única opção de ocultação de perfil é a tag Ankama; a migração deve ser aplicada primeiro em staging e validada com sessões `anon` e `authenticated`. Ela ainda não foi executada no Supabase remoto.

### Controles e homologação disponíveis

- Migração de exclusão segura por RPC `delete_own_user_data`.
- Script read-only de auditoria RLS, grants por coluna, policies de visibilidade de partidas, view mascarada, RPC e índices.
- Script E2E destrutivo opt-in exclusivamente para staging; verifica perfis/personagens públicos, visibilidade da tag, partidas privadas e exclusão/anonimização.
- Testes locais de exclusão por RPC e preservação de dados comunitários.

### Controles ainda pendentes de validação

- Executar todas as migrações no ambiente Supabase staging.
- Incluir `20261206_profiles_authenticated_write_grants.sql` e `20261207_characters_level.sql` na aplicação em staging; confirmar que a sessão autenticada pode atualizar seu perfil e fazer upsert apenas dos próprios personagens.
- Testar usuários diferentes com `anon` e `authenticated`.
- Executar a auditoria SQL e exigir somente `PASS`.
- Executar o E2E com `--confirm-staging`; ele apaga a Conta A de teste.
- Aplicar e validar a migração de grants de coluna antes de considerar a tag protegida no banco remoto.
- Revisar policies após alterações nas tabelas canonicas.

O E2E deve receber `SUPABASE_URL` como URL raiz do projeto Supabase. O valor atualmente mostrado no `secrets.toml` local aponta para o endpoint JWKS (`/auth/v1/.well-known/jwks.json`), não para a raiz; confirme/corrija a variável de ambiente usada pelo teste antes da homologação. O arquivo local permanece ignorado pelo Git.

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
- Normalização do Score TT.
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
- Classificação com modo explícito, suporte inicial a Belefone e hash que considera todos os eventos.
- Reconciliação/mesclagem de IDs legado e canônico e preservação de vínculos dos participantes.
- Inferência comunitária conservadora: histórico consistente, conflito de classes e descarte de evidência privada, antiga ou abaixo da confiança mínima.

Últimos resultados verificáveis nesta atualização:

```text
76 testes executados localmente após a implementação, todos aprovados (OK).
```

Os testes existentes cobrem o Companion, o parser, telemetria, perfil, partidas públicas, reconciliação de IDs, histórico e rotas públicas. A sincronização nova foi validada com respostas HTTP simuladas; a migration `characters.level` e os grants ainda precisam de validação em staging.

## 9. Riscos técnicos restantes

### Supabase real

Os modelos e migrations estão implementados no repositório, mas ainda precisam ser aplicados e auditados no ambiente remoto. Em particular, a migração de privacidade torna públicos perfis existentes; revisar os dados expostos em staging antes de produção.

### Compatibilidade da deduplicação

A composição do `match_id` foi ampliada para considerar todos os eventos e seus detalhes. O script `scripts/reconcile_legacy_match_ids.py` agora recalcula IDs usando eventos salvos, identifica divergências e mescla duplicatas nos modelos legado e canônico. Antes de reprocessar logs antigos, revisar a saída do dry-run; `--apply` exige chave `service_role` e altera dados remotos.

### Identificação humana

Jogadores sem feitiço conhecido ou perfil Ankama ainda podem permanecer como `Desconhecida`. A inferência comunitária reduz esses casos quando há histórico público, recente e consistente do mesmo personagem/servidor; conflitos continuam desconhecidos. A qualidade dessa inferência depende da associação correta do personagem e da confiança dos registros históricos.

### Crescimento de dados

Os eventos completos em JSONB devem permanecer como detalhe bruto. Métricas agregadas e índices serão necessários à medida que o volume crescer.

### Dependência do formato do log

Atualizações do cliente podem alterar textos e linhas. A mitigação depende de fixtures reais anonimizadas e monitoramento da taxa de eventos ignorados.

### Desempenho

Consultas comunitárias amplas exigirão índices adicionais, paginação por chave e possivelmente views ou cache antes de crescer o volume.

### Distribuição do Companion Agent

O binário foi atualizado e versionado em `dist/WakfuCombatSync.exe`, mas o fluxo de distribuição via GitHub Releases ainda precisa ser formalizado para fornecer integridade e atualização previsível. O dashboard já reconhece `COMPANION_DOWNLOAD_URL` nos Secrets do Streamlit e mantém um fallback para o binário versionado ou um estado desabilitado caso o artefato não esteja disponível. O SHA-256 do artefato publicado deve continuar sendo registrado em conjunto com cada Release.

### Migração de frontend

Streamlit atende ao piloto, mas a evolução para Next.js ou React deve ocorrer apenas depois da API e dos contratos serem estáveis.

## 10. Próximos passos recomendados

### Marco 11 — Piloto fechado com usuários reais

Prioridade: validar qualidade, privacidade e utilidade.

- Convidar jogadores competitivos e treinadores.
- Convidar organizadores de torneios e equipes do WDA.
- Executar partidas reais Pvp e PvM.
- Coletar casos de erro do parser.
- Medir a experiência dos perfis públicos e da preferência de exibição da tag Ankama.
- Registrar feedback sobre MVP, SVP e Score TT.

Critério de conclusão: pelo menos um ciclo completo de usuário com registro, sincronização, perfil, partida, privacidade e exclusão funciona sem intervenção manual.

### Marco 12 — Benchmarks e rankings por temporada

Depois da qualidade básica ser estabilizada:

- Definir períodos e identificadores de temporada.
- Criar agregados por classe e posição.
- Criar comparações dentro de faixas competitivas.
- Filtrar dados por tamanho de amostra mínima.
- Marcar amostras pequenas com baixa confiança.
- Preparar rankings públicos sem revelar tags Ankama ocultas nem dados de partidas privadas.
- Criar views ou tabelas agregadas para consulta rápida.

Critério de conclusão: benchmarks reproduzíveis e explicáveis por classe, personagem e temporada.

### Marco 13 — API estável e separação do frontend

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
    E --> F[Benchmarks por temporada]
    F --> G[API publica versionada]
    G --> H[Frontend independente]
```

## 12. Recomendação prática imediata

O próximo ato recomendado é validar o ambiente Supabase já preparado:

1. Configurar `SUPABASE_URL` com a URL raiz do projeto e preparar credenciais separadas para staging; não usar o endpoint JWKS como URL do cliente.
2. Executar as migrações pendentes, incluindo a política de privacidade de 27/11 e a migração de proteção por coluna, em uma base de staging dedicada.
3. Revisar a exposição dos perfis existentes e executar `scripts/audit_supabase_rls.sql`, exigindo somente `PASS`.
4. Executar `scripts/test_supabase_e2e_staging.py --confirm-staging` em staging descartável e validar usuários `anon` e `authenticated`.
5. Executar `scripts/reconcile_legacy_match_ids.py` em dry-run, revisar o plano e só então decidir pelo `--apply`.
6. Aplicar as migrações e executar a reconciliação em produção somente após as validações e backup apropriado.

Passos adicionais já preparados:

1. Revisar as tabelas e policies criadas.
2. Criar dois usuários de teste.
3. Testar perfil público com tag Ankama visível/oculta e partida privada.
4. Executar exclusão completa em uma conta teste.
5. Inserir uma partida simulada em ambos os modelos.
6. Confirmar deduplicação por `match_id`.
7. Só então iniciar o piloto fechado com usuários reais.

## 13. Conclusão

A plataforma já deixou de ser apenas um MVP local. Ela possui os blocos essenciais de uma ferramenta comunitária confiável:

- Telemetria normalizada.
- Score interpretável.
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
- Homologação E2E preparada para staging, ainda não executada no projeto remoto.

O principal direcionamento agora não é adicionar mais funcionalidades ao dashboard. É estabilizar o sistema real, validar o Supabase, medir a qualidade com partidas reais e só então expandir benchmarks, API e frontend público.
