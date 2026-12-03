from io import StringIO
import unittest
from unittest.mock import Mock, patch

from scripts.reconcile_legacy_match_ids import (
    build_model_plan,
    calculate_saved_match_id,
    main,
    merge_participant_values,
    _remap_legacy_references,
)


class MatchIdReconciliationTests(unittest.TestCase):
    def test_hash_recalculation_includes_all_saved_event_details(self):
        events = [
            {"Turno": 1, "Atacante": "A", "Alvo": "B", "Magia": "Ataque", "Tipo": "Dano", "Valor": 10, "Detalhe": "Fogo"}
            for _ in range(16)
        ]
        changed = [dict(event) for event in events]
        changed[-1]["Detalhe"] = "Ar"

        first = calculate_saved_match_id(
            {"eventos_json": events, "classes_json": {"A": "Iop", "B": "Cra"}},
            [], "eventos_json", "nome_personagem",
        )
        second = calculate_saved_match_id(
            {"eventos_json": changed, "classes_json": {"A": "Iop", "B": "Cra"}},
            [], "eventos_json", "nome_personagem",
        )

        self.assertNotEqual(first, second)

    def test_groups_legacy_rows_with_same_full_hash_for_merge(self):
        events = [{"Turno": 1, "Atacante": "A", "Alvo": "B", "Tipo": "Dano", "Valor": 10}]
        rows = [
            {"id": "legacy-old", "match_id": "old", "hash_luta": "old", "eventos_json": events, "classes_json": {"A": "Iop", "B": "Cra"}},
            {"id": "legacy-current", "match_id": "current", "hash_luta": "current", "eventos_json": events, "classes_json": {"A": "Iop", "B": "Cra"}},
        ]
        participants = [
            {"combate_id": parent, "nome_personagem": name}
            for parent in ("legacy-old", "legacy-current")
            for name in ("A", "B")
        ]

        plan, skipped = build_model_plan(rows, participants, "legacy")

        self.assertEqual(skipped, 0)
        self.assertEqual(len(plan), 1)
        self.assertEqual(len(plan[0]["rows"]), 2)
        self.assertEqual(len(plan[0]["match_id"]), 64)

    def test_duplicate_merge_preserves_links_and_combines_metrics(self):
        merged = merge_participant_values(
            {"profile_id": None, "character_id": None, "damage": 50, "is_mvp": False},
            {"profile_id": "profile-a", "character_id": "char-a", "damage": 90, "is_mvp": True},
        )

        self.assertEqual(merged["profile_id"], "profile-a")
        self.assertEqual(merged["character_id"], "char-a")
        self.assertEqual(merged["damage"], 90)
        self.assertTrue(merged["is_mvp"])

    def test_apply_remaps_canonical_reference_to_surviving_legacy_row(self):
        client = Mock()
        _remap_legacy_references(client, {"legacy-deleted": "legacy-survivor"})

        client.table.assert_called_once_with("matches")
        client.table.return_value.update.assert_called_once_with(
            {"legacy_combate_id": "legacy-survivor"}
        )
        client.table.return_value.update.return_value.eq.assert_called_once_with(
            "legacy_combate_id", "legacy-deleted"
        )

    def test_apply_requires_explicit_staging_confirmation(self):
        error_output = StringIO()
        with patch("sys.argv", ["reconcile_legacy_match_ids.py", "--apply"]), patch(
            "sys.stderr", error_output
        ):
            with self.assertRaises(SystemExit) as error:
                main()

        self.assertEqual(error.exception.code, 2)
        self.assertIn("--apply requires --confirm-staging", error_output.getvalue())


if __name__ == "__main__":
    unittest.main()