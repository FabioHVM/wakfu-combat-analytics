# Contrato Canonico da Telemetria

Versao atual do contrato: `1.0`.

## Separacao de responsabilidades

### Dados brutos normalizados

Os dados brutos sao uma sequencia ordenada de eventos normalizados:

- `sequence`: ordem dentro da partida.
- `turn`: turno onde o evento ocorreu.
- `actor_id`: entidade que executou ou gerou a acao.
- `target_id`: entidade afetada.
- `action`: magia, estado ou fonte da acao.
- `event_type`: tipo tecnico normalizado.
- `value`: quantidade inteira.
- `detail`: elemento, recurso ou detalhe complementar.

O `Combat.df` continua funcionando como representacao legada. Os eventos canonicos sao produzidos pela conversao em `services/telemetry.py`.

### Contexto da partida

A estrutura `TelemetryMatch` registra:

- `match_id` e versao do schema.
- origem e modo da partida.
- horarios de inicio e fim.
- participantes e respectivos personagens/classes.
- equipes e membros.
- vencedor e nocautes.

### Metricas agregadas

`MatchAggregate` armazena apenas valores derivados:

- dano causado e recebido;
- cura;
- armadura concedida e absorvida;
- PA/PM removidos e concedidos;
- resistencia removida;
- nocautes;
- score OP e papel.

Agregados nao devem substituir os eventos brutos: eles existem para consulta rapida e nunca sao usados como unica fonte da timeline.

## Tipos canonicos de evento

Os tipos atuais de parser sao:

- `Dano`
- `Cura`
- `Armadura`
- `Armadura_Quebrada`
- `PA_PM_Perdido`
- `PA_PM_Gerado`
- `PA_PM_Concedido`
- `RES_Removida`

Novos tipos devem ser adicionados com uma versao de schema revisada.

## Regras de integridade

1. `match_id` e obrigatorio.
2. A versao precisa ser conhecida pelo consumidor.
3. Uma partida precisa possuir participantes e eventos.
4. `sequence` deve ser unica e ordenada dentro da partida.
5. `turn` precisa ser maior ou igual a um.
6. `value` nao pode ser negativo.
7. Actor, alvo e nocaute devem referenciar participantes existentes.
8. O vencedor, quando informado, deve referenciar uma equipe existente.

## Conversao

Use:

```python
from services.telemetry import converter_combate

telemetria = converter_combate(combate, teams=config_times, winner_team_id=vencedor)
telemetria.to_dict()
```

A conversao valida o objeto antes de retorná-lo.
