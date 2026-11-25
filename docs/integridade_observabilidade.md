# Integridade e Observabilidade

## Validação antes da ingestão

Toda partida passa por `analisar_integridade()` antes do Supabase.

Erros bloqueiam a partida:

- `match_id` ausente ou inválido.
- Menos de dois participantes.
- DataFrame vazio ou sem colunas obrigatórias.
- Turno menor que 1.
- Valor negativo.
- Vencedor não pertencente às equipes.
- Nocaute associado a participante inexistente.

Avisos não bloqueiam:

- Tipo de evento não reconhecido.
- Equipes não informadas.
- Vencedor não informado.

## Score de confiança

`confidence_score` começa em 100 e é reduzido por:

- Tipos desconhecidos.
- Ausência de equipes.
- Ausência de vencedor.
- Erros de integridade.

O valor é persistido na partida junto de `quality_errors` e `quality_warnings`.

## Eventos operacionais

A tabela `telemetry_events` registra:

- sincronização;
- duplicação;
- falha;
- versão do parser;
- versão do schema;
- duração;
- detalhe do resultado.

## Log local do agent

O arquivo `%APPDATA%/WakfuCombatReport/telemetry_events.jsonl` registra a sincronização mesmo sem acesso ao Supabase.

## Consultas úteis

```sql
select outcome, count(*)
from public.telemetry_events
group by outcome
order by count(*) desc;
```

```sql
select avg(confidence_score), min(confidence_score), max(confidence_score)
from public.combates;
```

```sql
select match_id, confidence_score, quality_errors, quality_warnings
from public.combates
where confidence_score < 80
order by confidence_score asc;
```
