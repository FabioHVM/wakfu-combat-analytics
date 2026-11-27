import unittest

from services.profile_history import filtrar_historico_perfil


class ProfileHistoryTests(unittest.TestCase):
    def test_removes_spectator_rows_not_owned_by_the_profile(self):
        history = [
            {"nome_personagem": "My Character", "created_at": "2026-11-25", "combates": {"modo": "PvP", "classes_json": {"My Character": "Iop", "Opponent": "Sram"}}},
            {"nome_personagem": "Opponent", "created_at": "2026-11-26", "combates": {"modo": "PvP", "classes_json": {"My Character": "Iop", "Opponent": "Sram"}}},
        ]

        result = filtrar_historico_perfil(history, ["My Character"])

        self.assertEqual([row["nome_personagem"] for row in result], ["My Character"])

    def test_excludes_rolha_even_when_stored_as_pvm_and_sorts_newest_first(self):
        history = [
            {"id": 1, "nome_personagem": "My Character", "combates": {
                "modo": "PvM", "created_at": "2026-11-20",
                "classes_json": {"My Character": "Sram", "Rolha de Poço": "Desconhecida"},
            }},
            {"id": 2, "nome_personagem": "My Character", "combates": {
                "modo": "PvP", "created_at": "2026-11-25",
                "classes_json": {"My Character": "Iop", "Opponent": "Sram"},
            }},
            {"id": 3, "nome_personagem": "My Character", "combates": {
                "modo": "PvP", "created_at": "2026-11-24",
                "classes_json": {"My Character": "Iop", "Opponent": "Sram"},
            }},
        ]

        result = filtrar_historico_perfil(history, ["My Character"])

        self.assertEqual([row["id"] for row in result], [2, 3])

    def test_filters_using_detected_mode_not_legacy_mode(self):
        history = [{
            "nome_personagem": "My Character",
            "combates": {
                "modo": "PvM",
                "classes_json": {"My Character": "Iop", "Opponent": "Sram"},
            },
        }]

        self.assertEqual(filtrar_historico_perfil(history, ["My Character"], "PvP")[0]["_modo_detectado"], "PvP")
        self.assertEqual(filtrar_historico_perfil(history, ["My Character"], "PvM"), [])


if __name__ == "__main__":
    unittest.main()