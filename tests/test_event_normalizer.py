import unittest

from analytics.event_normalizer import normalizar_eventos, normalizar_nome_personagem


class EventNormalizerTests(unittest.TestCase):
    def test_equivalent_legacy_and_canonical_payloads_normalize_identically(self):
        legacy_types = [
            "Dano", "Cura", "Armadura", "Armadura_Quebrada",
            "PA_PM_Perdido", "RES_Removida",
        ]
        canonical_types = [
            "damage", "healing", "armor", "armor_absorbed", "ap_pm_lost",
            "resistance_removed",
        ]
        legacy = [
            {
                "Turno": index,
                "Atacante": "Aria",
                "Alvo": "Borin",
                "Tipo": event_type,
                "Valor": 420,
                "Magia": "Impacto",
                "Detalhe": "golpe crítico",
            }
            for index, event_type in enumerate(legacy_types, start=1)
        ]
        canonical = {
            "participants": [
                {"entity_id": "player-1", "display_name": "Aria"},
                {"entity_id": "player-2", "display_name": "Borin"},
            ],
            "events": [
                {
                    "turn": index,
                    "actor_id": "player-1",
                    "target_id": "player-2",
                    "event_type": event_type,
                    "value": 420,
                    "action": "Impacto",
                    "detail": "golpe crítico",
                }
                for index, event_type in enumerate(canonical_types, start=1)
            ],
        }

        self.assertEqual(normalizar_eventos(legacy), normalizar_eventos(canonical))

    def test_normalizes_character_names_with_strip_and_casefold(self):
        self.assertEqual(normalizar_nome_personagem("  ArIÁ  "), "ariá")


if __name__ == "__main__":
    unittest.main()