import unittest
from types import SimpleNamespace

from services.database import buscar_perfis_publicos


class _Query:
    def __init__(self, table_name, rows, calls):
        self.table_name = table_name
        self.rows = rows
        self.calls = calls
        self.column = None

    def select(self, _columns):
        return self

    def ilike(self, column, pattern):
        self.column = column
        self.calls.append((self.table_name, column, pattern))
        return self

    def eq(self, _column, _value):
        return self

    def limit(self, _limit):
        return self

    def execute(self):
        if self.table_name == "public_profiles" and self.column == "ankama_tag":
            return SimpleNamespace(data=self.rows)
        return SimpleNamespace(data=[])


class _Client:
    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def table(self, table_name):
        return _Query(table_name, self.rows, self.calls)


class PublicProfileSearchTests(unittest.TestCase):
    def test_searches_ankama_tag_through_masked_public_profiles_view(self):
        profile = {
            "id": "profile-1",
            "nickname_wakfu": "Aria",
            "ankama_tag": "Aria#1234",
            "personagens": [{"nome": "Aria", "classe": "Cra"}],
            "servidor": "Ogrest",
            "elo_pvp": 1000,
        }
        client = _Client([profile])

        results = _buscar_com_cliente(client, "Aria#1234")

        self.assertEqual([result["id"] for result in results], ["profile-1"])
        self.assertIn(("public_profiles", "ankama_tag", "%Aria#1234%"), client.calls)
        self.assertNotIn("profiles", [table for table, _, _ in client.calls])


def _buscar_com_cliente(client, termo):
    from unittest.mock import patch

    with patch("services.database.get_supabase_client", return_value=client):
        return buscar_perfis_publicos(termo)


if __name__ == "__main__":
    unittest.main()