import os
import unittest

from parser.combat_parser import extrair_combates_do_log
from services.data_quality import analisar_integridade
from services.score_tt import SCORE_TT_VERSION, calcular_score_tt


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE = os.path.join(BASE_DIR, "tests", "fixtures", "combat_anonimizado.txt")


class EndToEndTelemetryTTTest(unittest.TestCase):
    def test_pipeline_fixture_anonimizado(self):
        with open(FIXTURE, "r", encoding="utf-8") as f:
            linhas = f.readlines()

        combates = extrair_combates_do_log(linhas)

        self.assertEqual(len(combates), 1)
        combate = combates[0]
        self.assertGreaterEqual(len(combate.participantes), 2)
        self.assertIsNotNone(combate.match_id)
        self.assertEqual(combate.parser_version, "1.0")

        quality = analisar_integridade(combate)
        self.assertTrue(quality.valid)
        self.assertGreaterEqual(quality.confidence, 0.0)

        notas, papeis, breakdown = calcular_score_tt(
            combate.df,
            combate.participantes,
            combate.nocauteados,
        )

        self.assertEqual(SCORE_TT_VERSION, "1.0")
        self.assertEqual(set(notas), set(combate.participantes))
        self.assertEqual(set(papeis), set(combate.participantes))
        self.assertEqual(set(breakdown), set(combate.participantes))
        self.assertAlmostEqual(sum(notas.values()), 100.0, places=2)

    def test_score_tt_soma_100_em_partida_simples(self):
        import pandas as pd

        df = pd.DataFrame([
            {"Turno": 1, "Atacante": "Azul 1", "Alvo": "Vermelho 1", "Tipo": "Dano", "Valor": 100, "Magia": "Ataque", "Detalhe": "Neutro"},
            {"Turno": 1, "Atacante": "Azul 2", "Alvo": "Azul 2", "Tipo": "Cura", "Valor": 50, "Magia": "Cura", "Detalhe": "PV"},
        ])
        notas, _, _ = calcular_score_tt(df, ["Azul 1", "Azul 2", "Vermelho 1"], set())

        self.assertAlmostEqual(sum(notas.values()), 100.0, places=2)
        self.assertTrue(all(0.0 <= nota <= 100.0 for nota in notas.values()))

    def test_curacao_propria_nao_conta_como_cura_aliada(self):
        import pandas as pd
        from services.score_tt import calcular_score_tt

        df = pd.DataFrame([
            {"Turno": 1, "Atacante": "Azul 1", "Alvo": "Azul 1", "Tipo": "Cura", "Valor": 1000, "Magia": "Cura", "Detalhe": "PV"}
        ])
        _, _, breakdown = calcular_score_tt(
            df,
            ["Azul 1", "Vermelho 1"],
            set(),
            config_times={"Azul 1": "Azul", "Vermelho 1": "Vermelho"},
        )

        self.assertGreater(breakdown["Azul 1"].cura_propria_sobrevivencia, 0.0)
        self.assertEqual(breakdown["Azul 1"].cura_aliada, 0.0)

    def test_pa_pm_concedido_nao_inflaciona_score_tt(self):
        import pandas as pd
        from services.score_tt import calcular_score_tt

        df = pd.DataFrame([
            {"Turno": 1, "Atacante": "Azul 1", "Alvo": "Azul 2", "Tipo": "PA_PM_Concedido", "Valor": 1000, "Magia": "Recurso", "Detalhe": "PA"}
        ])
        notas, _, breakdown = calcular_score_tt(
            df,
            ["Azul 1", "Azul 2", "Vermelho 1"],
            set(),
            config_times={"Azul 1": "Azul", "Azul 2": "Azul", "Vermelho 1": "Vermelho"},
        )

        self.assertEqual(breakdown["Azul 1"].total_bruto, 0.0)
        self.assertEqual(sum(notas.values()), 0.0)

    def test_dano_somente_em_inimigo(self):
        import pandas as pd
        from services.score_tt import calcular_score_tt

        df = pd.DataFrame([
            {"Turno": 1, "Atacante": "Azul 1", "Alvo": "Azul 2", "Tipo": "Dano", "Valor": 500, "Magia": "Ataque", "Detalhe": "Neutro"},
            {"Turno": 1, "Atacante": "Azul 1", "Alvo": "Vermelho 1", "Tipo": "Dano", "Valor": 500, "Magia": "Ataque", "Detalhe": "Neutro"},
        ])
        _, _, breakdown = calcular_score_tt(
            df,
            ["Azul 1", "Azul 2", "Vermelho 1"],
            set(),
            config_times={"Azul 1": "Azul", "Azul 2": "Azul", "Vermelho 1": "Vermelho"},
        )

        self.assertGreater(breakdown["Azul 1"].dano, 0.0)
        self.assertEqual(round(breakdown["Azul 1"].dano, 2), 4.0)

    def test_duelo_com_classe_conhecida_e_outra_desconhecida_e_pvp(self):
        from services.class_detector import classificar_tipo_combate

        tipo = classificar_tipo_combate({
            "Jogador Azul": "Iop",
            "Jogador Vermelho": "Desconhecida",
        })
        self.assertEqual(tipo, "PvP")

    def test_modo_explicito_do_log_prevalece_sobre_classes_desconhecidas(self):
        from services.class_detector import classificar_tipo_combate
        from config.constants import CLASSES_WAKFU
        from services.class_detector import normalizar_classe

        jogadores = {
            "Belefone Azul": "Desconhecida",
            "Belefone Vermelho": "Desconhecida",
        }

        self.assertEqual(classificar_tipo_combate(jogadores, "pvp"), "PvP")
        self.assertEqual(classificar_tipo_combate(jogadores, "pvm"), "PvM")
        self.assertEqual(normalizar_classe("belefone"), "Belefone")
        self.assertIn("Belefone", CLASSES_WAKFU)

    def test_sem_vencedor_confirmado_nao_define_mvp_ou_svp(self):
        from services.mvp import identificar_mvp_e_svp

        mvp, svp = identificar_mvp_e_svp(
            participantes=["Azul 1", "Vermelho 1"],
            config_times={"Azul 1": "Azul", "Vermelho 1": "Vermelho"},
            scores_mvp={"Azul 1": 60.0, "Vermelho 1": 40.0},
            time_vencedor=None,
            nocauteados={"Vermelho 1"},
        )

        self.assertIsNone(mvp)
        self.assertIsNone(svp)

    def test_mvp_exclui_jogador_nocauteado_do_time_vencedor(self):
        from services.mvp import identificar_mvp_e_svp

        mvp, svp = identificar_mvp_e_svp(
            participantes=["Azul 1", "Azul 2", "Vermelho 1"],
            config_times={"Azul 1": "Azul", "Azul 2": "Azul", "Vermelho 1": "Vermelho"},
            scores_mvp={"Azul 1": 30.0, "Azul 2": 50.0, "Vermelho 1": 20.0},
            time_vencedor="Azul",
            nocauteados={"Azul 2"},
        )

        self.assertEqual(mvp, "Azul 1")
        self.assertEqual(svp, "Vermelho 1")

    def test_rolha_de_poco_e_mob_comum_sao_ignorados(self):
        from services.class_detector import classificar_tipo_combate

        self.assertEqual(classificar_tipo_combate({
            "Caius Vinius": "Sram",
            "Rolha de Poço": "Desconhecida",
        }), "Ignorado")

        self.assertEqual(classificar_tipo_combate({
            "Caius Vinius": "Sram",
            "Tofu Bebê": "Desconhecida",
        }), "Ignorado")

    def test_chefe_com_alcunha_e_pvm(self):
        from services.class_detector import classificar_tipo_combate

        self.assertEqual(classificar_tipo_combate({
            "Cephora": "Iop",
            "Spectrex, o Atormentador": "Desconhecida",
        }), "PvM")

    def test_piu_real_sem_alcunha_e_reconhecido_como_chefe(self):
        from services.class_detector import classificar_tipo_combate, eh_chefe_pvm

        self.assertTrue(eh_chefe_pvm("Piu Real"))
        self.assertFalse(eh_chefe_pvm("Piu"))
        self.assertEqual(classificar_tipo_combate({
            "Cephora": "Iop",
            "Piu Real": "Desconhecida",
        }), "PvM")

    def test_luta_contra_piu_real_e_preservada_pelo_parser(self):
        linhas = [
            "[12:00:01][Registro de Lutas] Jogador entrou automaticamente em um combate",
            "[12:00:02][Registro de Lutas] Jogador lança Ataque.",
            "[12:00:03][Registro de Lutas] Piu Real: -100 PV (Fogo)",
            "[12:00:04][Registro de Lutas] O combate terminou",
        ]

        combates = extrair_combates_do_log(linhas)

        self.assertEqual(len(combates), 1)
        self.assertIn("Piu Real", combates[0].participantes)
        self.assertEqual(combates[0].mode, "pvm")

    def test_missiz_frizz_com_nome_de_personagem_e_pvm_mesmo_com_modo_pvp_salvo(self):
        from services.class_detector import classificar_tipo_combate

        self.assertEqual(classificar_tipo_combate({
            "Vetisto": "Belefone",
            "Kya, Missiz Frizz": "Desconhecida",
            "Arqueiro do Norte": "Desconhecida",
        }, "pvp"), "PvM")

    def test_pvp_real_sem_mob_permanece_pvp(self):
        from services.class_detector import classificar_tipo_combate

        self.assertEqual(classificar_tipo_combate({
            "Curing": "Eniripsa",
            "Reficul": "Eniripsa",
        }), "PvP")

    def test_classes_reais_por_feiticos(self):
        from services.class_detector import descobrir_classe_magia

        casos = {
            "Espada de Iop": "Iop",
            "Uppercut": "Iop",
            "Dado Seis": "Ecaflip",
            "Wakmeha": "Eliotrope",
            "Cataclismo": "Eliotrope",
            "Coração de Luz": "Huppermago",
            "Aguaceiro": "Huppermago",
            "Ampulheta": "Xelor",
            "Corvo Incendiário": "Osamodas",
        }
        for feitico, classe in casos.items():
            self.assertEqual(descobrir_classe_magia(feitico), classe)

    def test_feiticos_ativos_de_belefone_identificam_a_classe(self):
        from services.class_detector import descobrir_classe_magia

        feiticos = [
            "Candela", "Furola", "Pirólise", "Aquilão", "Anima", "Zéfiro",
            "Chuvarada", "Laguna", "Hidrólise", "Istmo", "Canga", "Xilema",
            "Aurora", "Lúmen", "Nascens", "Drosera", "Domoko", "Gãodra",
        ]
        for feitico in feiticos:
            with self.subTest(feitico=feitico):
                self.assertEqual(descobrir_classe_magia(feitico), "Belefone")

    def test_infere_classe_desconhecida_dos_eventos_salvos(self):
        from services.class_detector import inferir_classes_por_eventos

        classes = inferir_classes_por_eventos(
            {"Bo Liade": "Desconhecida", "Kya, Missiz Frizz": "Desconhecida"},
            [
                {"Atacante": "Bo Liade", "Magia": "Aurora"},
                {"Atacante": "Kya, Missiz Frizz", "Magia": "Ataque"},
            ],
        )

        self.assertEqual(classes["Bo Liade"], "Belefone")
        self.assertEqual(classes["Kya, Missiz Frizz"], "Desconhecida")

    def test_inferes_sadida_e_nao_atribui_belefone_a_mob(self):
        from services.class_detector import inferir_classes_por_eventos

        classes = inferir_classes_por_eventos(
            {
                "Allicaris": "Desconhecida",
                "Guarda do Norte": "Belefone",
            },
            [
                {"Atacante": "Allicaris", "Magia": "Ervas Daninhas"},
                {"Atacante": "Guarda do Norte", "Magia": "Lúmen"},
            ],
        )

        self.assertEqual(classes["Allicaris"], "Sadida")
        self.assertEqual(classes["Guarda do Norte"], "Desconhecida")

    def test_times_pvm_nao_tratam_todo_desconhecido_como_inimigo(self):
        from services.class_detector import times_padrao_pvm

        self.assertEqual(times_padrao_pvm([
            "Bo Liade", "Kya, Missiz Frizz", "Guarda do Norte",
            "Rastreador do Norte", "Arqueiro do Norte",
        ]), {
            "Bo Liade": "Azul",
            "Kya, Missiz Frizz": "Vermelho",
            "Guarda do Norte": "Vermelho",
            "Rastreador do Norte": "Vermelho",
            "Arqueiro do Norte": "Vermelho",
        })

    def test_normalizacao_de_aliases_de_classe(self):
        from services.class_detector import normalizar_classe

        self.assertEqual(normalizar_classe("eliotrop"), "Eliotrope")
        self.assertEqual(normalizar_classe("kilorf"), "Ouginak")
        self.assertEqual(normalizar_classe("sacrieur"), "Sacrier")


if __name__ == "__main__":
    unittest.main()
