"""Metodologia oficial do Score TT da tiktatics.gg."""

from dataclasses import dataclass
from typing import Dict, Set, Tuple

import pandas as pd


SCORE_TT_VERSION = "1.0"

DEFAULT_SCORE_TT_WEIGHTS = {
    "dano": 0.8,
    "cura": 0.8,
    "armadura_aliado": 0.6,
    "armadura_sobrevivencia": 0.4,
    "cura_sobrevivencia": 0.4,
    "tanque": 0.5,
    "papm": 15.0,
    "res": 0.5,
}


@dataclass(frozen=True)
class ScoreTTBreakdown:
    dano: float
    cura_aliada: float
    suporte_armadura: float
    cura_propria_sobrevivencia: float
    armadura_propria_sobrevivencia: float
    tanque: float
    controle: float
    resistencia: float

    @property
    def total_bruto(self) -> float:
        return sum((
            self.dano,
            self.cura_aliada,
            self.suporte_armadura,
            self.cura_propria_sobrevivencia,
            self.armadura_propria_sobrevivencia,
            self.tanque,
            self.controle,
            self.resistencia,
        ))


def calcular_score_tt(
    df: pd.DataFrame,
    participantes: list,
    nocauteados: Set[str],
    pesos: Dict[str, float] = None,
    config_times: Dict[str, str] = None,
) -> Tuple[Dict[str, float], Dict[str, str], Dict[str, ScoreTTBreakdown]]:
    """
    Calcula o Score TT como porcentagem relativa dentro da partida.

    Componentes: dano, cura, escudos concedidos, armadura própria,
    dano recebido/escudo absorvido, recursos concedidos, controle,
    remoção de resistência e sobrevivência.
    """
    pesos = dict(DEFAULT_SCORE_TT_WEIGHTS if pesos is None else pesos)
    config_times = config_times or {}

    pontos_brutos: Dict[str, float] = {}
    detalhes_papel: Dict[str, str] = {}
    breakdown: Dict[str, ScoreTTBreakdown] = {}

    def alvo_do_mesmo_time(ator: str, alvo: str) -> bool:
        time_ator = config_times.get(ator)
        time_alvo = config_times.get(alvo)
        return bool(time_ator and time_alvo and time_ator == time_alvo)

    def alvo_inimigo(ator: str, alvo: str) -> bool:
        time_ator = config_times.get(ator)
        time_alvo = config_times.get(alvo)
        return bool(time_ator and time_alvo and time_ator != time_alvo)

    for participante in participantes:
        df_dano = df[(df["Tipo"] == "Dano") & (df["Atacante"] == participante)]
        dano_inimigo = int(sum(
            int(row["Valor"])
            for _, row in df_dano.iterrows()
            if alvo_inimigo(participante, str(row["Alvo"]))
        ))

        df_cura = df[(df["Tipo"] == "Cura") & (df["Atacante"] == participante)]
        cura_aliada = int(sum(
            int(row["Valor"])
            for _, row in df_cura.iterrows()
            if str(row["Alvo"]) != participante
            and alvo_do_mesmo_time(participante, str(row["Alvo"]))
        ))
        cura_propria = int(sum(
            int(row["Valor"])
            for _, row in df_cura.iterrows()
            if str(row["Alvo"]) == participante
        ))

        df_armadura = df[(df["Tipo"] == "Armadura") & (df["Atacante"] == participante)]
        armadura_propria = int(sum(
            int(row["Valor"])
            for _, row in df_armadura.iterrows()
            if str(row["Alvo"]) == participante
        ))
        armadura_aliados = int(sum(
            int(row["Valor"])
            for _, row in df_armadura.iterrows()
            if str(row["Alvo"]) != participante
            and alvo_do_mesmo_time(participante, str(row["Alvo"]))
        ))

        df_dano_recebido = df[(df["Tipo"] == "Dano") & (df["Alvo"] == participante)]
        dano_recebido = int(sum(
            int(row["Valor"])
            for _, row in df_dano_recebido.iterrows()
            if alvo_inimigo(str(row["Atacante"]), participante)
        ))

        df_escudo_quebrado = df[(df["Tipo"] == "Armadura_Quebrada") & (df["Alvo"] == participante)]
        escudo_absorvido = int(sum(
            int(row["Valor"])
            for _, row in df_escudo_quebrado.iterrows()
            if alvo_inimigo(str(row["Atacante"]), participante)
        ))

        df_papm = df[(df["Tipo"] == "PA_PM_Perdido") & (df["Atacante"] == participante)]
        papm_removido = int(sum(
            int(row["Valor"])
            for _, row in df_papm.iterrows()
            if alvo_inimigo(participante, str(row["Alvo"]))
        ))

        df_res = df[(df["Tipo"] == "RES_Removida") & (df["Atacante"] == participante)]
        resistencia_removida = int(sum(
            int(row["Valor"])
            for _, row in df_res.iterrows()
            if alvo_inimigo(participante, str(row["Alvo"]))
        ))

        componentes = ScoreTTBreakdown(
            dano=float(dano_inimigo / 100.0 * pesos["dano"]),
            cura_aliada=float(cura_aliada / 100.0 * pesos["cura"]),
            suporte_armadura=float(armadura_aliados / 100.0 * pesos["armadura_aliado"]),
            cura_propria_sobrevivencia=float(cura_propria / 100.0 * pesos["cura_sobrevivencia"]),
            armadura_propria_sobrevivencia=float(armadura_propria / 100.0 * pesos["armadura_sobrevivencia"]),
            tanque=float((dano_recebido + escudo_absorvido) / 100.0 * pesos["tanque"]),
            controle=float(papm_removido * pesos["papm"]),
            resistencia=float(resistencia_removida * pesos["res"]),
        )

        breakdown[participante] = componentes
        pontos_brutos[participante] = componentes.total_bruto

        categorias = {
            "DPT": componentes.dano,
            "Suporte": componentes.cura_aliada + componentes.suporte_armadura,
            "Sobrevivencia": componentes.cura_propria_sobrevivencia + componentes.armadura_propria_sobrevivencia,
            "Tanque": componentes.tanque,
            "Controle / Debuff": componentes.controle + componentes.resistencia,
        }
        detalhes_papel[participante] = max(categorias, key=categorias.get)

    soma = sum(pontos_brutos.values())
    if soma <= 0:
        notas_tt = {participante: 0.0 for participante in participantes}
    else:
        valores_centecimos = {
            participante: int(round(pontos / soma * 100.0 * 100.0))
            for participante, pontos in pontos_brutos.items()
        }
        diferenca = 10000 - sum(valores_centecimos.values())
        if participantes and diferenca:
            participante_maior = max(participantes, key=lambda p: valores_centecimos.get(p, 0))
            valores_centecimos[participante_maior] += diferenca

        notas_tt = {
            participante: valores_centecimos[participante] / 100.0
            for participante in participantes
        }
    return notas_tt, detalhes_papel, breakdown
