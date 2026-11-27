import unittest

from analytics.public_routes import resolve_public_route


class PublicRouteTests(unittest.TestCase):
    def test_resolves_match_deep_link(self):
        self.assertEqual(
            resolve_public_route({"match": " match-123 "}),
            {"type": "match", "match_id": "match-123"},
        )

    def test_resolves_player_and_server(self):
        self.assertEqual(
            resolve_public_route({"player": " Aria ", "server": " Ogrest "}),
            {"type": "player", "player": "Aria", "server": "Ogrest"},
        )

    def test_match_has_priority_and_empty_query_has_no_route(self):
        self.assertEqual(
            resolve_public_route({"match": "m1", "player": "Aria"}),
            {"type": "match", "match_id": "m1"},
        )
        self.assertIsNone(resolve_public_route({}))


if __name__ == "__main__":
    unittest.main()