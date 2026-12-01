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

    def test_uses_saved_mode_when_all_classes_are_unknown(self):
        history = [{
            "nome_personagem": "Belefone Azul",
            "combates": {
                "modo": "PvP",
                "classes_json": {
                    "Belefone Azul": "Desconhecida",
                    "Belefone Vermelho": "Desconhecida",
                },
            },
        }]

        result = filtrar_historico_perfil(history, ["Belefone Azul"], "PvP")

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["_modo_detectado"], "PvP")

    def test_deduplicates_identical_matches_with_different_timestamps_or_hashes(self):
        eventos = [
            {"Turno": 1, "Atacante": "Caius Vinius", "Alvo": "Jinn Kann", "Tipo": "Dano", "Valor": 5000},
            {"Turno": 2, "Atacante": "Jinn Kann", "Alvo": "Caius Vinius", "Tipo": "Dano", "Valor": 3200},
        ]
        participantes = [
            {"nome_personagem": "Caius Vinius", "classe": "Sram", "dano": 21073, "cura": 0, "armadura": 0},
            {"nome_personagem": "Jinn Kann", "classe": "Xelor", "dano": 11790, "cura": 11839, "armadura": 0},
        ]
        history = [
            {
                "id": 20,
                "nome_personagem": "Caius Vinius",
                "combates": {
                    "id": 200,
                    "match_id": "new-sha256",
                    "modo": "PvP",
                    "turnos": 6,
                    "criado_em": "2026-11-25T10:00:00Z",
                    "eventos_json": eventos,
                    "classes_json": {"Caius Vinius": "Sram", "Jinn Kann": "Xelor"},
                    "combate_participantes": participantes,
                },
            },
            {
                "id": 10,
                "nome_personagem": "Caius Vinius",
                "combates": {
                    "id": 100,
                    "hash_luta": "legacy-md5",
                    "modo": "PvP",
                    "turnos": 6,
                    "criado_em": "2026-11-24T10:00:00Z",
                    "eventos_json": eventos,
                    "classes_json": {"Caius Vinius": "Sram", "Jinn Kann": "Xelor"},
                    "combate_participantes": participantes,
                },
            },
        ]

        result = filtrar_historico_perfil(history, ["Caius Vinius"])

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["id"], 20)


if __name__ == "__main__":
    unittest.main()