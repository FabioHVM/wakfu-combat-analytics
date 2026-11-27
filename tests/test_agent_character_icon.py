import os
from pathlib import Path
import sys
import unittest


AGENT_DIRECTORY = str(Path(__file__).resolve().parents[1] / "companion_agent")
if AGENT_DIRECTORY not in sys.path:
    sys.path.insert(0, AGENT_DIRECTORY)

from agent_main import _caminho_icone_personagem, _personagem_ativo


class AgentCharacterIconTest(unittest.TestCase):
    def test_usa_personagem_que_corresponde_ao_nickname(self):
        sessao = {
            "nickname_wakfu": "Sram Principal",
            "personagens": [
                {"nome": "Cra Alternativo", "classe": "Cra"},
                {"nome": "Sram Principal", "classe": "Sram"},
            ],
        }

        personagem = _personagem_ativo(sessao)
        caminho_icone = _caminho_icone_personagem(sessao)

        self.assertEqual(personagem["classe"], "Sram")
        self.assertTrue(caminho_icone.endswith("sram.png"))
        self.assertTrue(os.path.isfile(caminho_icone))

    def test_prioriza_personagem_marcado_como_ativo(self):
        sessao = {
            "nickname_wakfu": "Sram Principal",
            "personagens": [
                {"nome": "Cra Ativo", "classe": "Cra", "ativo": True},
                {"nome": "Sram Principal", "classe": "Sram"},
            ],
        }

        self.assertEqual(_personagem_ativo(sessao)["nome"], "Cra Ativo")
        self.assertTrue(_caminho_icone_personagem(sessao).endswith("cra.png"))

    def test_sem_personagem_ou_classe_conhecida_nao_mostra_icone(self):
        self.assertIsNone(_personagem_ativo({"personagens": []}))
        self.assertIsNone(_caminho_icone_personagem({
            "personagens": [{"nome": "Sem classe", "classe": "Desconhecida"}]
        }))


if __name__ == "__main__":
    unittest.main()