import unittest
from datetime import datetime, timezone

from analytics.class_inference_community import inferir_classe_de_historico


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


if __name__ == "__main__":
    unittest.main()