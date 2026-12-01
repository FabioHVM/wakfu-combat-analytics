import unittest

import pandas as pd

from models.combat import Combat
from models.telemetry_contract import validate_telemetry_match
from services.telemetry import converter_combate


class TelemetryContractTest(unittest.TestCase):
    def test_converter_separa_eventos_e_agregados(self):
        df = pd.DataFrame([
            {
                "Turno": 1,
                "Atacante": "J1",
                "Alvo": "J2",
                "Magia": "Espada",
                "Tipo": "Dano",
                "Valor": 250,
                "Detalhe": "Fogo",
            },
            {
                "Turno": 1,
                "Atacante": "J1",
                "Alvo": "J1",
                "Magia": "Protecao",
                "Tipo": "Armadura",
                "Valor": 80,
                "Detalhe": "Escudo",
            },
        ])
        combate = Combat(
            titulo="Partida teste",
            df=df,
            classes={"J1": "Iop", "J2": "Cra"},
            nocauteados=set(),
            nocautes_turnos={},
            mode="pvp",
        )

        telemetry = converter_combate(
            combate,
            teams={"J1": "Azul", "J2": "Vermelho"},
            winner_team_id="Azul",
        )
        validate_telemetry_match(telemetry)

        self.assertEqual(len(telemetry.events), 2)
        self.assertEqual(telemetry.aggregate.total_turns, 1)
        self.assertEqual(telemetry.aggregate.participant_totals["J1"].damage_dealt, 250)
        self.assertEqual(telemetry.aggregate.participant_totals["J1"].armor_granted, 80)
        self.assertEqual(telemetry.outcome.winner_team_id, "Azul")
        self.assertEqual(telemetry.schema_version, "1.0")
        self.assertEqual(telemetry.parser_version, "1.0")

    def test_rejeita_evento_com_turno_invalido(self):
        df = pd.DataFrame([
            {"Turno": 0, "Atacante": "J1", "Alvo": "J2", "Magia": "X", "Tipo": "Dano", "Valor": 10, "Detalhe": ""}
        ])
        combate = Combat("x", df, {"J1": "Iop", "J2": "Cra"}, set(), {})

        with self.assertRaises(ValueError):
            converter_combate(combate)

    def test_match_id_e_deterministico(self):
        from services.telemetry import gerar_match_id

        df = pd.DataFrame([
            {"Turno": 1, "Atacante": "J1", "Alvo": "J2", "Tipo": "Dano", "Valor": 100}
        ])
        primeiro = gerar_match_id(df, ["J2", "J1"])
        segundo = gerar_match_id(df, ["J1", "J2"])

        self.assertEqual(primeiro, segundo)
        self.assertEqual(len(primeiro), 64)

        ids = [primeiro, segundo]
        self.assertEqual(len(set(ids)), 1)

    def test_partidas_diferentes_geram_match_ids_diferentes(self):
        from services.telemetry import gerar_match_id

        df_a = pd.DataFrame([
            {"Turno": 1, "Atacante": "J1", "Alvo": "J2", "Tipo": "Dano", "Valor": 100}
        ])
        df_b = pd.DataFrame([
            {"Turno": 1, "Atacante": "J1", "Alvo": "J2", "Tipo": "Dano", "Valor": 999}
        ])

        id_a = gerar_match_id(df_a, ["J1", "J2"])
        id_b = gerar_match_id(df_b, ["J1", "J2"])
        self.assertNotEqual(id_a, id_b)

    def test_match_id_considera_todos_os_eventos_e_magias(self):
        from services.telemetry import gerar_match_id

        eventos_base = [
            {"Turno": 1, "Atacante": "J1", "Alvo": "J2", "Magia": "Ataque", "Tipo": "Dano", "Valor": 10, "Detalhe": "Fogo"}
            for _ in range(16)
        ]
        eventos_alterados = [dict(evento) for evento in eventos_base]
        eventos_alterados[-1]["Magia"] = "Outro Ataque"

        id_base = gerar_match_id(pd.DataFrame(eventos_base), ["J1", "J2"])
        id_alterado = gerar_match_id(pd.DataFrame(eventos_alterados), ["J1", "J2"])

        self.assertNotEqual(id_base, id_alterado)

    def test_quality_report_rejeita_equipe_vencedora_invalida(self):
        from services.data_quality import analisar_integridade

        df = pd.DataFrame([
            {"Turno": 1, "Atacante": "J1", "Alvo": "J2", "Tipo": "Dano", "Valor": 100}
        ])
        combate = Combat(
            "x", df, {"J1": "Iop", "J2": "Cra"}, set(), {},
            match_id="a" * 64,
        )

        report = analisar_integridade(
            combate,
            teams={"J1": "Azul", "J2": "Vermelho"},
            winner_team_id="Verde",
        )

        self.assertFalse(report.valid)
        self.assertIn("equipe vencedora", report.errors[0])

    def test_quality_report_detecta_alvo_desconecido(self):
        from services.data_quality import analisar_integridade

        df = pd.DataFrame([
            {"Turno": 1, "Atacante": "J1", "Alvo": "Monstro", "Tipo": "Dano", "Valor": 100}
        ])
        combate = Combat(
            "x", df, {"J1": "Iop", "J2": "Cra"}, set(), {},
            match_id="a" * 64,
        )

        report = analisar_integridade(combate)
        self.assertTrue(report.valid)
        self.assertTrue(any("alvos fora dos participantes" in warning for warning in report.warnings))

    def test_quality_report_rejeita_turno_invalido(self):
        from services.data_quality import analisar_integridade

        df = pd.DataFrame([
            {"Turno": 0, "Atacante": "J1", "Alvo": "J2", "Tipo": "Dano", "Valor": 100}
        ])
        combate = Combat(
            "x", df, {"J1": "Iop", "J2": "Cra"}, set(), {},
            match_id="a" * 64,
        )

        report = analisar_integridade(combate)
        self.assertFalse(report.valid)
        self.assertTrue(any("turno menor" in error for error in report.errors))


if __name__ == "__main__":
    unittest.main()
