import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

from services import stasis_detector


def _df_combate(dano_boss: int, cura_boss: int = 0, boss: str = "Chefe Teste") -> pd.DataFrame:
    linhas = [
        {"Turno": 1, "Ator": "Jogador", "Alvo": boss, "Tipo": "Dano", "Valor": dano_boss, "Magia": "Golpe"},
    ]
    if cura_boss > 0:
        linhas.append(
            {"Turno": 2, "Ator": boss, "Alvo": boss, "Tipo": "Cura", "Valor": cura_boss, "Magia": "Regeneração"}
        )
    return pd.DataFrame(linhas)


class StasisDetectorTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.catalog_path = Path(self.tmpdir.name) / "dungeon_stasis_catalog.json"
        catalogo_fake = {
            "calabouco_low": {
                "dungeon": "Calabouço dos Papatudos",
                "boss": "Papatudo Real",
                "modulated_level": 20,
                "content_type": "3_room",
                "stasis_hp": {
                    "1": 800,
                    "2": 1000,
                    "4": 1500,
                    "5": 2000,
                    "10": 5000,
                },
            },
            "calabouco_endgame": {
                "dungeon": "Santuário de Ogrest",
                "boss": "Ogrest",
                "modulated_level": 215,
                "content_type": "ultimate_boss",
                "stasis_hp": {
                    "1": 80000,
                    "2": 100000,
                    "3": 130000,
                    "5": 200000,
                },
            },
        }
        self.catalog_path.write_text(json.dumps(catalogo_fake), encoding="utf-8")
        self.patcher = patch.object(stasis_detector, "CATALOG_PATH", self.catalog_path)
        self.patcher.start()
        stasis_detector.limpar_cache_catalogo()

    def tearDown(self):
        stasis_detector.limpar_cache_catalogo()
        self.patcher.stop()
        self.tmpdir.cleanup()

    def test_pvp_passa_sem_filtro_estase(self):
        res = stasis_detector.avaliar_combate_estase(
            modo="PVP",
            df_eventos=pd.DataFrame(),
            nocautes_json={},
        )
        self.assertTrue(res.accepted)
        self.assertIsNone(res.stasis_level)

    def test_sala_comum_ou_derrota_sem_boss_nocauteado_rejeitada(self):
        res = stasis_detector.avaliar_combate_estase(
            modo="PVM",
            df_eventos=_df_combate(500, boss="Papatudo Comum"),
            nocautes_json={"Papatudo Comum": 1},
        )
        self.assertFalse(res.accepted)
        self.assertIn("Nenhum chefe", res.reason)

    def test_calabouco_abaixo_nivel_200_aceita_estase_2_e_4_e_rejeita_estase_1(self):
        res_st1 = stasis_detector.avaliar_combate_estase(
            modo="PVM",
            df_eventos=_df_combate(800, boss="Papatudo Real"),
            nocautes_json={"Papatudo Real": 3},
            dungeon_name="Calabouço dos Papatudos",
        )
        self.assertFalse(res_st1.accepted)
        self.assertIn("inferior a 2", res_st1.reason)

        res_st2 = stasis_detector.avaliar_combate_estase(
            modo="PVM",
            df_eventos=_df_combate(1000, boss="Papatudo Real"),
            nocautes_json={"Papatudo Real": 3},
            dungeon_name="Calabouço dos Papatudos",
        )
        self.assertTrue(res_st2.accepted)
        self.assertEqual(res_st2.stasis_level, 2)

        res_st4 = stasis_detector.avaliar_combate_estase(
            modo="PVM",
            df_eventos=_df_combate(1500, boss="Papatudo Real"),
            nocautes_json={"Papatudo Real": 3},
            dungeon_name="Calabouço dos Papatudos",
        )
        self.assertTrue(res_st4.accepted)
        self.assertEqual(res_st4.stasis_level, 4)

    def test_calabouco_abaixo_nivel_200_aceita_estase_5_descontando_cura(self):
        # 2400 dano - 400 cura = 2000 PV líquidos (Estase 5)
        res = stasis_detector.avaliar_combate_estase(
            modo="PVM",
            df_eventos=_df_combate(2400, cura_boss=400, boss="Papatudo Real"),
            nocautes_json={"Papatudo Real": 4},
        )
        self.assertTrue(res.accepted)
        self.assertEqual(res.stasis_level, 5)
        self.assertEqual(res.boss_max_hp, 2000)
        self.assertEqual(res.content_type, "3_room")

    def test_calabouco_nivel_200_ou_mais_aceita_estase_2_com_tolerancia(self):
        # 101.200 PV está dentro da margem de 2,5% sobre 100.000 PV (Estase 2)
        res = stasis_detector.avaliar_combate_estase(
            modo="PVM",
            df_eventos=_df_combate(101200, boss="Ogrest"),
            nocautes_json={"Ogrest": 6},
        )
        self.assertTrue(res.accepted)
        self.assertEqual(res.stasis_level, 2)
        self.assertEqual(res.modulated_level, 215)
        self.assertEqual(res.content_type, "ultimate_boss")

    def test_calabouco_nivel_200_ou_mais_rejeita_estase_1(self):
        res = stasis_detector.avaliar_combate_estase(
            modo="PVM",
            df_eventos=_df_combate(80000, boss="Ogrest"),
            nocautes_json={"Ogrest": 2},
        )
        self.assertFalse(res.accepted)
        self.assertIn("inferior a 2", res.reason)


if __name__ == "__main__":
    unittest.main()