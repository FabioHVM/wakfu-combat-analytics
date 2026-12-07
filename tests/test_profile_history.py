import unittest

from services.profile_history import (
    calcular_aliados_frequentes,
    calcular_maestria_classes,
    filtrar_historico_perfil,
    resultado_partida_perfil,
)


class ProfileHistoryTests(unittest.TestCase):
    def test_profile_match_result_is_contextual_to_the_players_team(self):
        self.assertEqual(resultado_partida_perfil("Azul", "Azul"), "VITÓRIA")
        self.assertEqual(resultado_partida_perfil("Vermelho", "Azul"), "DERROTA")
        self.assertEqual(resultado_partida_perfil("Azul", None), "INDEFINIDO")

    def test_calculates_class_mastery_including_belefone(self):
        history = [
            {
                "character_name": "Aria", "class_name": "Belefone", "team": "Azul",
                "score_mvp": 24, "damage": 1200, "healing": 300,
                "match": {"turn_count": 4, "winner_team": "Azul"},
            },
            {
                "character_name": "Aria", "class_name": "Belefone", "team": "Vermelho",
                "score_mvp": 16, "damage": 800, "healing": 100,
                "match": {"turn_count": 2, "winner_team": "Azul"},
            },
            {
                "character_name": "Aria", "class_name": "Iop", "team": "Azul",
                "score_mvp": 20, "damage": 900, "healing": 0,
                "match": {"turn_count": 3, "winner_team": "Azul"},
            },
        ]

        result = calcular_maestria_classes(history)

        self.assertEqual(result[0], {
            "classe": "Belefone", "partidas": 2, "vitorias": 1, "derrotas": 1,
            "win_rate": 50.0, "score_tt_medio": 20.0,
            "dano_por_turno_medio": 333.33, "cura_por_turno_media": 66.67,
        })
        self.assertEqual(result[1]["classe"], "Iop")

    def test_calculates_class_mastery_with_highest_character_level(self):
        history = [
            {
                "character_name": "Aria", "class_name": "Belefone", "team": "Azul",
                "score_mvp": 24, "damage": 1200,
                "match": {"turn_count": 4, "winner_team": "Azul"},
            },
            {
                "character_name": "Aria", "class_name": "Iop", "team": "Azul",
                "score_mvp": 20, "damage": 900,
                "match": {"turn_count": 3, "winner_team": "Azul"},
            },
        ]
        personagens = [
            {"nome": "Luna", "classe": "Belefone", "nivel": 198},
            {"nome": "Aria", "classe": "Belefone", "level": 200},
            {"nome": "Marlon", "classe": "Iop", "nivel": 175},
        ]

        result = calcular_maestria_classes(history, personagens)

        belefone = next(item for item in result if item["classe"] == "Belefone")
        iop = next(item for item in result if item["classe"] == "Iop")
        self.assertEqual(belefone["nivel"], 200)
        self.assertEqual(belefone["level"], 200)
        self.assertEqual(iop["nivel"], 175)

    def test_calculates_frequent_allies_and_orders_ties_by_name(self):
        history = [
            {
                "character_name": "Aria", "team": "Azul", "match_id": "m1",
                "match": {
                    "winner_team": "Azul",
                    "participants": [
                        {"character_name": "Aria", "team": "Azul"},
                        {"character_name": "Zed", "team": "Azul"},
                        {"character_name": "Bea", "team": "Azul"},
                        {"character_name": "Rival", "team": "Vermelho"},
                    ],
                },
            },
            {
                "character_name": "Aria", "team": "Azul", "match_id": "m2",
                "match": {
                    "winner_team": "Vermelho",
                    "participants": [
                        {"character_name": "Aria", "team": "Azul"},
                        {"character_name": "Bea", "team": "Azul"},
                        {"character_name": "Rival", "team": "Vermelho"},
                    ],
                },
            },
        ]

        result = calcular_aliados_frequentes(history, limite=5)

        self.assertEqual(result[0], {
            "nome": "Bea", "partidas_juntos": 2, "vitorias": 1,
            "derrotas": 1, "win_rate": 50.0,
        })
        self.assertEqual(result[1]["nome"], "Zed")
        self.assertEqual(len(result), 2)

    def test_frequent_allies_include_server_when_available(self):
        history = [{
            "character_name": "Aria", "team": "Azul", "match_id": "m1",
            "match": {
                "winner_team": "Azul",
                "participants": [
                    {"character_name": "Aria", "team": "Azul"},
                    {"character_name": "Bea", "team": "Azul", "servidor": "Ogrest"},
                ],
            },
        }]

        result = calcular_aliados_frequentes(history, limite=5)

        self.assertEqual(result[0]["servidor"], "Ogrest")

    def test_unresolved_matches_are_not_counted_as_losses(self):
        history = [{
            "character_name": "Aria", "class_name": "Sram", "team": None,
            "match": {
                "turn_count": 3,
                "participants": [
                    {"character_name": "Aria", "team": "Azul"},
                    {"character_name": "Bea", "team": "Azul"},
                ],
            },
        }]

        mastery = calcular_maestria_classes(history)[0]
        allies = calcular_aliados_frequentes(history)[0]

        self.assertEqual((mastery["partidas"], mastery["vitorias"], mastery["derrotas"], mastery["win_rate"]), (1, 0, 0, 0))
        self.assertEqual((allies["partidas_juntos"], allies["vitorias"], allies["derrotas"], allies["win_rate"]), (1, 0, 0, 0))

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