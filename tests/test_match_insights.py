import unittest

from analytics.match_insights import generate_match_insights


class MatchInsightsTests(unittest.TestCase):
    def test_detects_burst_and_early_knockout(self):
        events = [
            {"Turno": 1, "Atacante": "A", "Alvo": "B", "Tipo": "Dano", "Valor": 1800},
            {"Turno": 2, "Atacante": "A", "Alvo": "B", "Tipo": "Dano", "Valor": 200},
        ]

        insights = generate_match_insights(events, ["A", "B"], {"A": "Azul", "B": "Vermelho"}, {"B": 2})

        self.assertIn("Burst Decisivo", [item["title"] for item in insights["A"]])
        self.assertIn("Queda Precoce", [item["title"] for item in insights["B"]])
        self.assertTrue(all(2 <= len(items) <= 4 for items in insights.values()))

    def test_supports_canonical_event_fields_and_tank_badge(self):
        events = [
            {"turn": 1, "actor_id": "X", "target_id": "Y", "event_type": "damage", "value": 1600},
            {"turn": 2, "actor_id": "Y", "target_id": "X", "event_type": "damage", "value": 2700},
        ]

        insights = generate_match_insights(events, ["X", "Y"], {"X": "Azul", "Y": "Vermelho"})

        self.assertIn("Muralha Tática", [item["title"] for item in insights["X"]])

    def test_empty_telemetry_still_returns_measured_minimum(self):
        insights = generate_match_insights([], ["Jogador"])

        self.assertEqual(len(insights["Jogador"]), 2)
        self.assertEqual(insights["Jogador"][0]["title"], "Baixo Impacto Registrado")


if __name__ == "__main__":
    unittest.main()