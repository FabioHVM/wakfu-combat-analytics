# Relatório Completo — Wakfu Combat Analytics

Data: 30 de novembro de 2026

## 1. Resumo executivo

O Wakfu Combat Analytics alcançou um ciclo funcional completo:

**Wakfu → log local → parser → telemetria normalizada → validação → Companion Agent → Supabase → dashboard**

A plataforma possui contrato de dados versionado, deduplicação por SHA-256, Score TT 1.0, RLS, modelo canonico de entidades, observabilidade local, empacotamento Windows e uma suíte automatizada. Todos os perfis são públicos; somente a exibição da tag Ankama pode ser ocultada pelo usuário. A visibilidade de partidas continua sujeita às regras próprias. O código está publicado no GitHub em `https://github.com/FabioHVM/wakfu-combat-analytics`.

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
- Empacotamento one-file em `WakfuCombatSync.exe`.
- Verificação pré-build que bloqueia secrets, sessões, logs e filas locais.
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

### 2.3 Classes e identificação

A detecção de classe usa:

- Catálogo de feitiços.
- Normalização de aliases.
- Perfil Ankama quando disponível.
- Diferenciação entre humanos, chefes, mobs e invocações.
- Conservadorismo: conflitos ou falta de evidência permanecem como `Desconhecida`.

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

## 3. Distribuição e código-fonte

- Repositório Git: `https://github.com/FabioHVM/wakfu-combat-analytics`.
- Branch principal: `main`.
- Commit inicial registrado: `75089d0`.
- Branch local e remota sincronizadas sem alterações pendentes no último checkpoint.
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
- `characters`: personagem, classe e servidor.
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

## 5. Segurança e privacidade

### Controles implementados

- RLS em perfis, partidas, participantes e fila privada.
- A migração de 27/11 define perfis públicos por padrão e atualiza perfis existentes para `is_publico = true` e `consentimento_compartilhamento = true`.
- A tag Ankama só é exibida quando `ankama_tag_publica` está habilitado.
- A leitura de perfis e personagens passa a ser pública; partidas continuam sujeitas aos campos de visibilidade e às policies do remetente.
- Escritura restrita ao proprietário ou remetente.
- Exclusão remove fila, eventos pessoais e vínculos.
- Dados comunitários são preservados anonimizados.

Essa migração torna públicos os perfis existentes e define esse comportamento como padrão. A única opção de ocultação de perfil é a tag Ankama; a migração deve ser aplicada primeiro em staging e validada com sessões `anon` e `authenticated`. Ela ainda não foi executada no Supabase remoto.

### Controles e homologação disponíveis

- Migração de exclusão segura por RPC `delete_own_user_data`.
- Script read-only de auditoria RLS, grants, policies, views e índices.
- Script E2E destruivo opt-in exclusivamente para staging.
- Testes locais de exclusão por RPC e preservação de dados comunitários.

### Controles ainda pendentes de validação

- Executar todas as migrações no ambiente Supabase staging.
- Testar usuários diferentes com `anon` e `authenticated`.
- Confirmar que a tag Ankama fica oculta quando `ankama_tag_publica` está desabilitado.
- Validar que uma partida privada não expõe participantes.
- Testar a exclusão da conta ponta a ponta.
- Revisar policies após alterações nas tabelas canonicas.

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
- Exclusão segura pela RPC no Supabase.
- Auditoria dos scripts de staging.
- Insights de partida, histórico de perfil, rotas públicas e visibilidade pública no banco.
- Detecção de log e ícone de personagem no agente.
- Classificação com modo explícito, suporte inicial a Belefone e hash que considera todos os eventos.

Resultado verificável:

```text
Resultado mais recente: 60 testes executados localmente, todos aprovados.
```

## 9. Riscos técnicos restantes

### Supabase real

Os modelos e migrations estão implementados no repositório, mas ainda precisam ser aplicados e auditados no ambiente remoto. Em particular, a migração de privacidade torna públicos perfis existentes; revisar os dados expostos em staging antes de produção.

### Compatibilidade da deduplicação

A composição do `match_id` foi ampliada para considerar todos os eventos e seus detalhes. IDs gerados pela versão anterior não são automaticamente convertidos; reprocessar logs antigos antes de reconciliar IDs pode inserir registros duplicados, pois o índice único só compara chaves idênticas.

### Identificação humana

Jogadores sem feitiço conhecido ou perfil Ankama ainda podem permanecer como `Desconhecida`. O histórico comunitário de personagem pode melhorar essa inferência com preservação de ambiguidades.

### Crescimento de dados

Os eventos completos em JSONB devem permanecer como detalhe bruto. Métricas agregadas e índices serão necessários à medida que o volume crescer.

### Dependência do formato do log

Atualizações do cliente podem alterar textos e linhas. A mitigação depende de fixtures reais anonimizadas e monitoramento da taxa de eventos ignorados.

### Desempenho

Consultas comunitárias amplas exigirão índices adicionais, paginação por chave e possivelmente views ou cache antes de crescer o volume.

### Distribuição do Companion Agent

O instalador ainda não deve ser considerado distribuído automaticamente até existir um GitHub Release público. O dashboard possui estado desabilitado até `COMPANION_DOWNLOAD_URL` ser configurado nos Secrets do Streamlit. O binário deve ter SHA-256 publicado junto ao release.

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

1. Executar todas as migrações, incluindo a política de privacidade de 27/11, em uma base de staging dedicada.
2. Revisar a exposição dos perfis existentes e executar `scripts/audit_supabase_rls.sql`, exigindo somente `PASS`.
3. Configurar as variáveis do `test_supabase_e2e_staging.py`.
4. Executar o teste com `--confirm-staging` e validar usuários `anon` e `authenticated`.
5. Planejar a reconciliação de `match_id` legado antes de reprocessar logs antigos.
6. Aplicar as migrações em produção somente após as validações.

Passos adicionais já preparados:

1. Revisar as tabelas e policies criadas.
2. Criar dois usuários de teste.
3. Testar perfil público com tag Ankama visível/oculta e partida privada.
5. Executar exclusão completa em uma conta teste.
6. Inserir uma partida simulada em ambos os modelos.
7. Confirmar deduplicação por `match_id`.
8. Só então iniciar o piloto fechado com usuários reais.

## 13. Conclusão

A plataforma já deixou de ser apenas um MVP local. Ela possui os blocos essenciais de uma ferramenta comunitária confiável:

- Telemetria normalizada.
- Score interpretável.
- Duplicação controlada.
- Integridade validada.
- Privacidade e RLS.
- Fila resiliente.
- Observabilidade.
- Pipeline automatizado.
- Repositório publicado no GitHub.
- Botão preparado para distribuição do agente.
- Build seguro e auditavel do Companion Agent.
- Homologação E2E preparada para staging.

O principal direcionamento agora não é adicionar mais funcionalidades ao dashboard. É estabilizar o sistema real, validar o Supabase, medir a qualidade com partidas reais e só então expandir benchmarks, API e frontend público.
