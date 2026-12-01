import unittest
from types import SimpleNamespace

from services.database import _filtrar_partidas_com_visibilidade_publica


class _PublicProfileQuery:
    def __init__(self, public_ids):
        self.public_ids = public_ids

    def select(self, _columns):
        return self

    def in_(self, _column, ids):
        self.ids = ids
        return self

    def execute(self):
        return SimpleNamespace(data=[{"id": value} for value in self.ids if value in self.public_ids])


class _SupabaseStub:
    def __init__(self, public_ids):
        self.public_ids = public_ids

    def table(self, name):
        if name != "public_profiles":
            raise AssertionError(f"Unexpected table: {name}")
        return _PublicProfileQuery(self.public_ids)


class PublicDatabaseVisibilityTests(unittest.TestCase):
    def test_excludes_only_private_matches(self):
        partidas = [
            {"match_id": "anonymous", "is_public": True, "sent_by": None},
            {"match_id": "consented", "is_public": True, "sent_by": "public-user"},
            {"match_id": "private", "is_public": False, "sent_by": "public-user"},
            {"match_id": "other-user", "is_public": True, "sent_by": "private-user"},
        ]

        visibles = _filtrar_partidas_com_visibilidade_publica(
            _SupabaseStub({"public-user"}), partidas
        )

        self.assertEqual(
            [item["match_id"] for item in visibles],
            ["anonymous", "consented", "other-user"],
        )


if __name__ == "__main__":
    unittest.main()