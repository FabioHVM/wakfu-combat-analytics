import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

from analytics.class_inference_community import inferir_classe_de_historico
from services.database import _carregar_historico_classe_comunitaria


class CommunityClassInferenceTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 1, tzinfo=timezone.utc)

    def test_infers_only_when_recent_validated_history_agrees(self):
        history = [
            {
                "class_name": "Belefone",
                "is_public": True,
                "confidence_score": 95,
                "match_timestamp": "2026-11-20T12:00:00Z",
            },
            {
                "class_name": "Belefone",
                "is_public": True,
                "confidence_score": 88,
                "match_timestamp": "2026-11-25T12:00:00Z",
            },
        ]

        self.assertEqual(inferir_classe_de_historico(history, self.now), "Belefone")

    def test_keeps_unknown_when_classes_conflict_within_history_window(self):
        history = [
            {
                "class_name": "Iop",
                "is_public": True,
                "confidence_score": 95,
                "match_timestamp": "2026-11-20T12:00:00Z",
            },
            {
                "class_name": "Cra",
                "is_public": True,
                "confidence_score": 95,
                "match_timestamp": "2026-11-25T12:00:00Z",
            },
        ]

        self.assertEqual(inferir_classe_de_historico(history, self.now), "Desconhecida")

    def test_ignores_private_low_confidence_and_stale_history(self):
        history = [
            {
                "class_name": "Iop",
                "is_public": False,
                "confidence_score": 100,
                "match_timestamp": "2026-11-20T12:00:00Z",
            },
            {
                "class_name": "Cra",
                "is_public": True,
                "confidence_score": 79,
                "match_timestamp": "2026-11-20T12:00:00Z",
            },
            {
                "class_name": "Sram",
                "is_public": True,
                "confidence_score": 90,
                "match_timestamp": "2026-07-01T12:00:00Z",
            },
        ]

        self.assertEqual(inferir_classe_de_historico(history, self.now), "Desconhecida")

    def test_infers_from_preloaded_history_iterable(self):
        history = iter([
            {
                "class_name": "Belefone",
                "is_public": True,
                "confidence_score": 95,
                "match_timestamp": "2026-11-20T12:00:00Z",
            }
        ])

        self.assertEqual(inferir_classe_de_historico(history, self.now), "Belefone")

    def test_repository_loads_only_the_required_match_fields_and_filters(self):
        characters_query = _query([{"id": "character-1"}])
        participants_query = _query([{
            "match_id": "match-1",
            "class_name": "Iop",
            "character_id": "character-1",
        }])
        matches_query = _query([{
            "match_id": "match-1",
            "is_public": True,
            "confidence_score": 95,
            "match_timestamp": "2026-11-20T12:00:00Z",
        }])
        client = Mock()
        client.table.side_effect = {
            "characters": characters_query,
            "match_participants": participants_query,
            "matches": matches_query,
        }.__getitem__

        history = _carregar_historico_classe_comunitaria(
            client, "Aria", "Ogrest", self.now
        )

        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["class_name"], "Iop")
        characters_query.eq.assert_any_call("name", "Aria")
        characters_query.eq.assert_any_call("server", "Ogrest")
        matches_query.eq.assert_called_once_with("is_public", True)
        matches_query.gte.assert_any_call("confidence_score", 80)


def _query(data):
    query = Mock()
    query.select.return_value = query
    query.eq.return_value = query
    query.in_.return_value = query
    query.gte.return_value = query
    query.execute.return_value = SimpleNamespace(data=data)
    return query


if __name__ == "__main__":
    unittest.main()