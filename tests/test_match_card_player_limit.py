import unittest
from unittest.mock import MagicMock, patch

from ui import profile_view, public_view


def _team(prefix, team_key):
    return [
        {
            "character_name": f"{prefix} {index}",
            "class_name": "Iop",
            team_key: "Azul" if prefix == "Azul" else "Vermelho",
        }
        for index in range(1, 8)
    ]


class MatchCardPlayerLimitTests(unittest.TestCase):
    def test_public_match_card_shows_six_players_and_truncates_extras(self):
        participants = _team("Azul", "team") + _team("Vermelho", "team")
        rendered_html = []
        card_column, button_column = MagicMock(), MagicMock()

        with (
            patch.object(public_view, "_normalizar_partida_para_exibicao", side_effect=lambda match: match),
            patch.object(public_view, "_html_publico", side_effect=rendered_html.append),
            patch.object(public_view, "carregar_icone_local", return_value=None),
            patch.object(public_view.st, "columns", return_value=(card_column, button_column)),
            patch.object(public_view.st, "button", return_value=False),
        ):
            public_view._renderizar_cartao_partida(
                {"participants": participants, "winner_team": "Azul", "match_id": "test"},
                0,
            )

        card_html = rendered_html[0]
        for team in ("Azul", "Vermelho"):
            for index in range(1, 7):
                self.assertIn(f"{team} {index}", card_html)
            self.assertNotIn(f"{team} 7", card_html)

    def test_profile_history_card_shows_six_players_and_truncates_extras(self):
        team_azul = _team("Azul", "team")
        team_vermelho = _team("Vermelho", "team")
        team_azul = [
            {"nome_personagem": player["character_name"], "classe": player["class_name"]}
            for player in team_azul
        ]
        team_vermelho = [
            {"nome_personagem": player["character_name"], "classe": player["class_name"]}
            for player in team_vermelho
        ]

        with patch.object(profile_view, "carregar_icone_local", return_value=None):
            card_html = profile_view._gerar_html_card_fechado(
                {"nome_personagem": "Azul 1"},
                {"modo": "PvP"},
                True,
                team_azul,
                team_vermelho,
                "Azul 1",
            )

        for team in ("Azul", "Vermelho"):
            for index in range(1, 7):
                self.assertIn(f"{team} {index}", card_html)
            self.assertNotIn(f"{team} 7", card_html)


if __name__ == "__main__":
    unittest.main()
