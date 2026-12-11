import unittest

from analytics.competitive_meta import (
    calcular_meta_classes,
    calcular_ranking_pvm,
    calcular_ranking_pvp,
)
from services.profile_badges import determinar_tier_pvm


def _criar_partida_pvp(
    idx: int,
    vencedor: str = "Azul",
    is_public: bool = True,
    timestamp: str = "2026-12-05T18:00:00+00:00",
    ankama_tag_publica: bool = True,
    vincular_contas: bool = True,
) -> dict:
    return {
        "match_id": f"pvp-{idx}",
        "match_type": "PvP",
        "winner_team": vencedor,
        "is_public": is_public,
        "match_timestamp": timestamp,
        "server": "Ogrest",
        "participants": [
            {
                "character_name": "Caius Vinius",
                "class_name": "Sram",
                "team": "Azul",
                "score_mvp": 62.0,
                "is_mvp": vencedor == "Azul",
                "user_id": "user-caius" if vincular_contas else None,
                "ankama_tag": "Daarc#7516",
                "ankama_tag_publica": ankama_tag_publica,
            },
            {
                "character_name": "NovatoDuel",
                "class_name": "Iop",
                "team": "Vermelho",
                "score_mvp": 38.0,
                "is_mvp": vencedor == "Vermelho",
                "user_id": "user-novato" if vincular_contas else None,
                "ankama_tag": "Rival#1111",
                "ankama_tag_publica": False,
            },
        ],
    }


def _criar_partida_pvm(
    idx: int,
    dungeon_name: str,
    adjusted_level: int,
    stasis_level: int,
    chefe: str = "Piu Real",
    vincular_contas: bool = True,
) -> dict:
    return {
        "match_id": f"pvm-{idx}",
        "match_type": "PvM",
        "winner_team": "Azul",
        "is_public": True,
        "is_ranked_pvm": True,
        "dungeon_name": dungeon_name,
        "adjusted_level": adjusted_level,
        "stasis_level": stasis_level,
        "match_timestamp": "2026-12-06T20:00:00+00:00",
        "server": "Ogrest",
        "participants": [
            {
                "character_name": "Caius Vinius",
                "class_name": "Sram",
                "team": "Azul",
                "score_mvp": 58.0,
                "is_mvp": True,
                "user_id": "user-caius" if vincular_contas else None,
            },
            {
                "character_name": "Cephora",
                "class_name": "Eniripsa",
                "team": "Azul",
                "score_mvp": 42.0,
                "is_mvp": False,
                "user_id": "user-cephora" if vincular_contas else None,
            },
            {
                "character_name": chefe,
                "class_name": "Desconhecida",
                "team": "Vermelho",
                "score_mvp": 0.0,
                "is_mvp": False,
                "user_id": None,
            },
        ],
    }


class CompetitiveMetaTests(unittest.TestCase):
    def test_corte_amostra_minima_tres_partidas_e_mascaramento_tag(self):
        partidas = [
            _criar_partida_pvp(1, vencedor="Azul", ankama_tag_publica=True),
            _criar_partida_pvp(2, vencedor="Azul", ankama_tag_publica=True),
            _criar_partida_pvp(3, vencedor="Vermelho", ankama_tag_publica=True),
            # Partida privada não deve entrar na contagem
            _criar_partida_pvp(4, vencedor="Vermelho", is_public=False),
        ]

        resultado = calcular_ranking_pvp(partidas, season_id="season_0", min_partidas=3)
        leaderboard = resultado["leaderboard"]
        calibracao = resultado["em_calibracao"]

        self.assertEqual(len(leaderboard), 2)
        self.assertEqual(len(calibracao), 0)

        caius = next(j for j in leaderboard if j["character_name"] == "Caius Vinius")
        novato = next(j for j in leaderboard if j["character_name"] == "NovatoDuel")

        self.assertEqual(caius["partidas"], 3)
        self.assertEqual(caius["ankama_tag"], "Daarc#7516")
        self.assertEqual(novato["partidas"], 3)
        self.assertIsNone(novato["ankama_tag"])

    def test_jogador_com_duas_partidas_fica_em_calibracao_e_tag_oculta_permanece_none(self):
        partidas = [
            _criar_partida_pvp(1, vencedor="Azul", ankama_tag_publica=False),
            _criar_partida_pvp(2, vencedor="Azul", ankama_tag_publica=False),
        ]
        resultado = calcular_ranking_pvp(partidas, season_id="season_0", min_partidas=3)

        self.assertEqual(len(resultado["leaderboard"]), 0)
        self.assertEqual(len(resultado["em_calibracao"]), 2)
        for item in resultado["em_calibracao"]:
            self.assertIsNone(item["ankama_tag"])
            self.assertEqual(item["partidas_restantes"], 1)

    def test_agrupamento_pvm_por_faixa_modulada_inteira_e_regra_estase(self):
        partidas = [
            # 3 runs válidas na faixa 80 a partir do Estase 2+
            _criar_partida_pvm(1, "Calabouço A", adjusted_level=80, stasis_level=2),
            _criar_partida_pvm(2, "Calabouço B", adjusted_level=80, stasis_level=4),
            _criar_partida_pvm(3, "Calabouço C", adjusted_level=80, stasis_level=5),
            # Run inválida na faixa 80 (Estase 1 < 2) -> ignorada
            _criar_partida_pvm(4, "Calabouço D", adjusted_level=80, stasis_level=1),
            # 3 runs válidas na faixa 200 com Estase 2+
            _criar_partida_pvm(5, "Calabouço 200 A", adjusted_level=200, stasis_level=2, chefe="Agonia Coração-Cristal"),
            _criar_partida_pvm(6, "Calabouço 200 B", adjusted_level=200, stasis_level=2, chefe="Agonia Coração-Cristal"),
            _criar_partida_pvm(7, "Calabouço 200 C", adjusted_level=200, stasis_level=3, chefe="Agonia Coração-Cristal"),
        ]

        res_80 = calcular_ranking_pvm(partidas, season_id="season_0", faixa_modulada=80)
        self.assertEqual(res_80["total_partidas"], 3)
        self.assertEqual(len(res_80["leaderboard"]), 2)
        nomes_80 = {p["character_name"] for p in res_80["leaderboard"]}
        self.assertNotIn("Piu Real", nomes_80)

        res_200 = calcular_ranking_pvm(partidas, season_id="season_0", faixa_modulada=200)
        self.assertEqual(res_200["total_partidas"], 3)
        self.assertEqual(len(res_200["leaderboard"]), 2)

    def test_progressao_elos_madeira_de_freixo_e_requisitos_estase(self):
        # 1 vitória em Estase 2 -> Madeira de Freixo (próximo: Ferro)
        freixo = determinar_tier_pvm(1, 0, pontos=1, vitorias_estase_3=0, vitorias_estase_4=0, vitorias_estase_5=0)
        self.assertEqual(freixo["elo"], "Madeira de Freixo")
        self.assertEqual(freixo["proximo_tier"]["nome"], "Ferro de Incarnam")

        # 10 pts apenas em Estase 2 -> trava em Madeira de Freixo até vencer Estase 3+
        travado_freixo = determinar_tier_pvm(10, 0, pontos=10, vitorias_estase_3=0, vitorias_estase_4=0, vitorias_estase_5=0)
        self.assertEqual(travado_freixo["elo"], "Madeira de Freixo")

        # 10 pts + 1 vitória Estase 3 -> Ferro de Incarnam
        ferro = determinar_tier_pvm(8, 0, pontos=10, vitorias_estase_3=1, vitorias_estase_4=0, vitorias_estase_5=0)
        self.assertEqual(ferro["elo"], "Ferro de Incarnam")

        # 22 pts + 1 vitória Estase 4 -> Bronze Rúnico
        bronze = determinar_tier_pvm(12, 0, pontos=22, vitorias_estase_3=1, vitorias_estase_4=1, vitorias_estase_5=0)
        self.assertEqual(bronze["elo"], "Bronze Rúnico")

        # 36 pts + 1 vitória Estase 5 -> Prata Astral
        prata = determinar_tier_pvm(15, 0, pontos=36, vitorias_estase_3=1, vitorias_estase_4=1, vitorias_estase_5=1)
        self.assertEqual(prata["elo"], "Prata Astral")

        # 65 pts + 2 vitórias Estase 5 + 1 Supremo -> Ouro de Kama
        ouro = determinar_tier_pvm(20, 1, pontos=65, vitorias_estase_3=2, vitorias_estase_4=2, vitorias_estase_5=2)
        self.assertEqual(ouro["elo"], "Ouro de Kama")

    def test_jogador_sem_conta_vinculada_fica_fora_do_ranking_mas_entra_no_meta(self):
        partidas = [
            _criar_partida_pvm(1, "Calabouço A", adjusted_level=80, stasis_level=5, vincular_contas=False),
            _criar_partida_pvm(2, "Calabouço B", adjusted_level=80, stasis_level=5, vincular_contas=False),
            _criar_partida_pvm(3, "Calabouço C", adjusted_level=80, stasis_level=5, vincular_contas=False),
        ]

        res = calcular_ranking_pvm(partidas, season_id="season_0", faixa_modulada=80)
        self.assertEqual(len(res["leaderboard"]), 0)
        self.assertEqual(len(res["em_calibracao"]), 0)

        meta = calcular_meta_classes(partidas, modo="PvM", season_id="season_0", faixa_modulada=80)
        sram = next(c for c in meta if c["classe"] == "Sram")
        self.assertEqual(sram["participacoes"], 3)

    def test_filtro_temporada_0_e_meta_classes(self):
        partidas = [
            _criar_partida_pvp(1, vencedor="Azul", timestamp="2026-12-05T18:00:00+00:00"),
            # Partida antiga anterior à Temporada 0 (Nov/2026)
            _criar_partida_pvp(2, vencedor="Vermelho", timestamp="2026-09-10T18:00:00+00:00"),
        ]

        meta_s0 = calcular_meta_classes(partidas, modo="PvP", season_id="season_0")
        sram_s0 = next(c for c in meta_s0 if c["classe"] == "Sram")
        self.assertEqual(sram_s0["participacoes"], 1)
        self.assertEqual(sram_s0["winrate_pct"], 100.0)

        meta_all = calcular_meta_classes(partidas, modo="PvP", season_id="all_time")
        sram_all = next(c for c in meta_all if c["classe"] == "Sram")
        self.assertEqual(sram_all["participacoes"], 2)
        self.assertEqual(sram_all["winrate_pct"], 50.0)


if __name__ == "__main__":
    unittest.main()