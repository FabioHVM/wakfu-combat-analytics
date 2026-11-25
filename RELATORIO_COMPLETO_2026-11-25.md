# Relatório Completo — Wakfu Combat Analytics

Data: 25 de novembro de 2026

## 1. Resumo executivo

O Wakfu Combat Analytics alcançou um ciclo funcional completo:

**Wakfu → log local → parser → telemetria normalizada → validação → Companion Agent → Supabase → dashboard**

A plataforma já possui contrato de dados versionado, deduplicação por SHA-256, Score TT 1.0, RLS, modelo canonico de entidades, privacidade por consentimento, observabilidade local e uma suíte automatizada com 28 testes.

A versão atual é adequada para um piloto fechado. Os principais pontos que ainda devem ser concluídos antes de um lançamento público são:

1. Aplicar e validar todas as migrações no Supabase.
2. Executar testes reais com contas, RLS e dados comunitários.
3. Fazer uma revisão com usuários competitivos e organizadores.
4. Construir benchmarks antes da migração ampla do frontend.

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

O parser possui versão `1.0` e produz um identificador SHA-256 deterministico por participantes e eventos essenciais.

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

- Perfil público e privado.
- Histórico de partidas.
- Timeline por turno.
- Análise de equipe.
- Comparação de personagens.
- Visualizações Plotly.
- Configuração manual de equipes, classes e vencedor.
- Filtros por PvP e PvM.

## 3. Modelo de dados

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

## 4. Segurança e privacidade

### Controles implementados

- RLS em perfis, partidas, participantes e fila privada.
- Perfis privados por padrão.
- Consentimento obrigatório para tornar perfil público.
- Visibilidade pública opcional por perfil e partida.
- Escritura restrita ao proprietário ou remetente.
- Exclusão remove fila, eventos pessoais e vínculos.
- Dados comunitários são preservados anonimizados.

### Controles ainda pendentes de validação

- Aplicar todas as migrações no ambiente Supabase real.
- Testar usuários diferentes com `anon` e `authenticated`.
- Confirmar que um perfil público nunca aparece sem consentimento.
- Validar que uma partida privada não expõe participantes.
- Testar a exclusão da conta ponta a ponta.
- Revisar policies após alterações nas tabelas canonicas.

## 5. Integridade e qualidade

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

## 6. Observabilidade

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

## 7. Qualidade automatizada

A suíte atual contém 28 testes, incluindo:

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

Resultado verificável:

```text
Ran 28 tests
OK
```

## 8. Riscos técnicos restantes

### Supabase real

Os modelos e migrations estão implementados no repositório, mas ainda precisam ser aplicados e auditados no ambiente remoto.

### Identificação humana

Jogadores sem feitiço conhecido ou perfil Ankama ainda podem permanecer como `Desconhecida`. O histórico comunitário de personagem pode melhorar essa inferência com preservação de ambiguidades.

### Crescimento de dados

Os eventos completos em JSONB devem permanecer como detalhe bruto. Métricas agregadas e índices serão necessários à medida que o volume crescer.

### Dependência do formato do log

Atualizações do cliente podem alterar textos e linhas. A mitigação depende de fixtures reais anonimizadas e monitoramento da taxa de eventos ignorados.

### Desempenho

Consultas comunitárias amplas exigirão índices adicionais, paginação por chave e possivelmente views ou cache antes de crescer o volume.

### Migração de frontend

Streamlit atende ao piloto, mas a evolução para Next.js ou React deve ocorrer apenas depois da API e dos contratos serem estáveis.

## 9. Próximos passos recomendados

### Marco 11 — Piloto fechado com usuários reais

Prioridade: validar qualidade, privacidade e utilidade.

- Convidar jogadores competitivos e treinadores.
- Convidar organizadores de torneios e equipes do WDA.
- Executar partidas reais Pvp e PvM.
- Coletar casos de erro do parser.
- Medir satisfação dos perfis público e privado.
- Registrar feedback sobre MVP, SVP e Score TT.

Critério de conclusão: pelo menos um ciclo completo de usuário com registro, sincronização, perfil, partida, privacidade e exclusão funciona sem intervenção manual.

### Marco 12 — Benchmarks e rankings por temporada

Depois da qualidade básica ser estabilizada:

- Definir períodos e identificadores de temporada.
- Criar agregados por classe e posição.
- Criar comparações dentro de faixas competitivas.
- Filtrar dados por tamanho de amostra mínima.
- Marcar amostras pequenas com baixa confiança.
- Preparar rankings públicos sem expor perfis privados.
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

## 10. Sequência executável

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

## 11. Recomendação prática imediata

O próximo ato recomendado é validar o ambiente Supabase já preparado:

1. Executar todas as migrações em uma base de staging.
2. Revisar as tabelas e policies criadas.
3. Criar dois usuários de teste.
4. Testar perfil público, perfil privado e partida privada.
5. Executar exclusão completa em uma conta teste.
6. Inserir uma partida simulada em ambos os modelos.
7. Confirmar deduplicação por `match_id`.
8. Só então iniciar o piloto fechado com usuários reais.

## 12. Conclusão

A plataforma já deixou de ser apenas um MVP local. Ela possui os blocos essenciais de uma ferramenta comunitária confiável:

- Telemetria normalizada.
- Score interpretável.
- Duplicação controlada.
- Integridade validada.
- Privacidade e RLS.
- Fila resiliente.
- Observabilidade.
- Pipeline automatizado.

O principal direcionamento agora não é adicionar mais funcionalidades ao dashboard. É estabilizar o sistema real, validar o Supabase, medir a qualidade com partidas reais e só então expandir benchmarks, API e frontend público.
