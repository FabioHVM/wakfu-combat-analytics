import json
import os
import tempfile
import unittest
from unittest.mock import patch

from scripts.sincronizar_bosses_ankama import (
    classificar_chefe,
    parse_monster_details,
    parse_monsters_page,
)


class BossCatalogTests(unittest.TestCase):
    def test_detecta_ficha_no_drop_do_piu_real(self):
        html = """
        <div>Família : Pius</div>
        <div>Nível : 38 a 43</div>
        <div class="ak-list-element">
          <a href="/pt/mmorpg/enciclopedia//20672-ficha-rudimentar">
            <span>Ficha Rudimentar</span>
          </a>
        </div>
        <div class="ak-list-element">
          <a href="/pt/mmorpg/enciclopedia//123-pena-real">
            <span>Pena Real</span>
          </a>
        </div>
        """

        familia, fichas = parse_monster_details(html)

        self.assertEqual(familia, "Pius")
        self.assertEqual(fichas, ["Ficha Rudimentar"])
        self.assertEqual(classificar_chefe(familia, fichas), "dungeon_boss")

    def test_inclui_chefes_supremos_pela_familia(self):
        self.assertEqual(classificar_chefe("Chefes Supremos", []), "ultimate_boss")

    def test_parseia_monstros_e_paginacao_atual_da_enciclopedia(self):
        html = """
        <div>862 elementos correspondem com seus critérios</div>
        <table class="ak-table">
          <tbody>
            <tr>
              <td><a href="/pt/mmorpg/enciclopedia/monstros/1187-piu-real">Piu Real</a></td>
              <td>Pius</td><td></td><td>Nív. 38 - 43</td>
            </tr>
          </tbody>
        </table>
        <ul class="ak-pagination">
          <li><a href="?page=2">2</a></li>
          <li><a href="?page=36">36</a></li>
        </ul>
        """

        monsters, next_page, total = parse_monsters_page(html, 1)

        self.assertEqual(monsters[0]["id"], 1187)
        self.assertEqual(monsters[0]["name"], "Piu Real")
        self.assertEqual(monsters[0]["level"], "Nív. 38 - 43")
        self.assertEqual(next_page, 2)
        self.assertEqual(total, 862)

    def test_detector_carrega_nomes_do_catalogo_sincronizado(self):
        from services import class_detector

        with tempfile.TemporaryDirectory() as temp_dir:
            caminho = os.path.join(temp_dir, "wakfu_bosses_pt.json")
            with open(caminho, "w", encoding="utf-8") as arquivo:
                json.dump([{"name": "Guardião do Exemplo"}], arquivo)

            with patch.object(class_detector, "BOSSES_JSON_PATH", caminho):
                class_detector.carregar_nomes_chefes_catalogo.cache_clear()
                try:
                    self.assertTrue(class_detector.eh_chefe_pvm("GUARDIÃO DO EXEMPLO"))
                finally:
                    class_detector.carregar_nomes_chefes_catalogo.cache_clear()


if __name__ == "__main__":
    unittest.main()
