import unittest
from io import BytesIO

from PIL import Image

from analytics.share_card import gerar_card_compartilhavel


class ShareCardTests(unittest.TestCase):
    def test_generates_an_800_by_420_png_in_memory_without_external_assets(self):
        icon = BytesIO()
        Image.new("RGBA", (24, 24), (45, 115, 180, 255)).save(icon, format="PNG")

        card = gerar_card_compartilhavel(
            modo="PvP",
            turnos=5,
            equipes={
                "Azul": [{"name": "Aria", "class_name": "Desconhecida", "is_mvp": True}],
                "Vermelho": [{"name": "Rival", "class_name": "Sram", "is_svp": True}],
            },
            vencedor="Azul",
            mvp={"name": "Aria"},
            svp={"name": "Rival"},
            score_tt=54.2,
            destaques={
                "Top Dano": {"name": "Aria", "value": 12000},
                "Top Cura": {"name": "Rival", "value": 3000},
                "Top Mitigação": {"name": "Aria", "value": 1500},
            },
            icones={"Sram": icon.getvalue()},
        )

        self.assertTrue(card.startswith(b"\x89PNG\r\n\x1a\n"))
        with Image.open(BytesIO(card)) as image:
            self.assertEqual(image.format, "PNG")
            self.assertEqual(image.size, (800, 420))


if __name__ == "__main__":
    unittest.main()
