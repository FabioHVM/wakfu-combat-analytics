# Score TT — tiktatics.gg

## Versão

Metodologia atual: `1.0`.

O campo persistido permanece `score_mvp` durante a migração por compatibilidade. O significado público é **Score TT**.

## Objetivo

O Score TT estima o impacto relativo de cada participante dentro de uma partida.

É uma métrica comparativa normalizada entre zero e cem por partida. A soma dos participantes é 100 quando todos possuem dados válidos.

## Componentes

| Componente | Fonte |
|---|---|
| Dano | eventos `Dano` causados |
| Cura | eventos `Cura` realizados |
| Suporte por escudo | `Armadura` concedida a aliados |
| Armadura própria | `Armadura` recebida pelo próprio jogador |
| Tanque | dano recebido e escudo absorvido |
| Recursos concedidos | `PA_PM_Concedido` |
| Controle | `PA_PM_Perdido` causado |
| Resistência removida | `RES_Removida` |
| Sobrevivência | bônus para participantes não nocauteados |

## Normalização

1. Pontos brutos são calculados para cada componente.
2. Pesos configurados são aplicados.
3. Pontos brutos são somados por participante.
4. Cada participante recebe sua parcela percentual da soma total.

## Pesos padrão

```text
dano = 0.8 — somente dano aplicado a adversários
cura = 0.8 — somente cura aplicada a aliados diferentes do próprio jogador
armadura_aliado = 0.6 — armadura concedida a aliados
armadura_sobrevivencia = 0.4 — armadura própria
cura_sobrevivencia = 0.4 — cura própria
tanque = 0.5
papm = 15 — somente PA/PM removido de adversários
res = 0.5 — somente resistência removida de adversários

PA/PM concedido não pertence ao Score TT e não gera pontos.
```

## MVP e SVP

- MVP: melhor Score TT entre participantes do time vencedor.
- SVP: melhor Score TT entre participantes do time derrotado.
- Sem vencedor conhecido, o participante com maior Score TT é selecionado como destaque geral.

## Compatibilidade

- `calcular_pontuacao_mvp()` continua disponível como alias legado.
- `calcular_pontuacao_score_tt()` é a API pública recomendada.
- `score_mvp` permanece no banco até uma migração futura para `score_tt`.
