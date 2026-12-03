#!/usr/bin/env python
"""Reconcile legacy and canonical match IDs using saved normalized events.

Dry-run is the default. Applying changes requires the update-cascade migration
and explicit confirmation that the Supabase project is staging.
"""

import argparse
import os
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Tuple

import pandas as pd
from supabase import Client, create_client


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.telemetry import gerar_match_id


PAGE_SIZE = 500
LINK_FIELDS = {"profile_id", "character_id", "user_id"}
METRIC_FIELDS = {
    "damage", "healing", "armor", "dano", "cura", "armadura", "score_mvp",
}
FLAG_FIELDS = {"is_mvp", "is_svp"}


def _saved_events(row: Mapping, event_field: str) -> List[dict]:
    events = row.get(event_field)
    if isinstance(events, list):
        return [event for event in events if isinstance(event, Mapping)]
    if isinstance(events, Mapping) and isinstance(events.get("events"), list):
        return [event for event in events["events"] if isinstance(event, Mapping)]
    return []


def calculate_saved_match_id(
    row: Mapping,
    participant_rows: Iterable[Mapping],
    event_field: str,
    participant_name_field: str,
    classes_field: str = "classes_json",
) -> Optional[str]:
    events = _saved_events(row, event_field)
    if not events:
        return None

    names = sorted({
        str(participant.get(participant_name_field) or "").strip()
        for participant in participant_rows
        if participant.get(participant_name_field)
    })
    if not names:
        classes = row.get(classes_field)
        if isinstance(classes, Mapping):
            names = sorted(str(name).strip() for name in classes if str(name).strip())
    if not names:
        return None

    return gerar_match_id(pd.DataFrame(events), names)


def build_model_plan(
    rows: Iterable[Mapping],
    participant_rows: Iterable[Mapping],
    model: str,
) -> Tuple[List[dict], int]:
    if model == "legacy":
        parent_field, participant_field = "id", "combate_id"
        name_field, event_field = "nome_personagem", "eventos_json"
        id_fields = ("match_id", "hash_luta")
    elif model == "canonical":
        parent_field, participant_field = "match_id", "match_id"
        name_field, event_field = "character_name", "telemetry_json"
        id_fields = ("match_id",)
    else:
        raise ValueError(f"Modelo desconhecido: {model}")

    children_by_parent = defaultdict(list)
    for participant in participant_rows:
        children_by_parent[str(participant.get(participant_field))].append(participant)

    grouped = defaultdict(list)
    skipped = 0
    for row in rows:
        parent_id = str(row.get(parent_field) or "")
        if not parent_id:
            skipped += 1
            continue
        children = children_by_parent.get(parent_id, [])
        new_id = calculate_saved_match_id(row, children, event_field, name_field)
        if not new_id:
            skipped += 1
            continue
        grouped[new_id].append(dict(row))

    plan = []
    for new_id, matches in grouped.items():
        divergent = any(
            str(match.get(field) or "") != new_id
            for match in matches
            for field in id_fields
        )
        if len(matches) > 1 or divergent:
            plan.append({"match_id": new_id, "rows": matches})
    return sorted(plan, key=lambda group: group["match_id"]), skipped


def merge_participant_values(target: Mapping, source: Mapping) -> dict:
    """Merge duplicate participant rows without dropping identity links."""
    merged = dict(target)
    for field in LINK_FIELDS:
        if not merged.get(field) and source.get(field):
            merged[field] = source[field]
    for field in METRIC_FIELDS:
        if field in source and source[field] is not None:
            current = merged.get(field)
            if current is None or source[field] > current:
                merged[field] = source[field]
    for field in FLAG_FIELDS:
        merged[field] = bool(merged.get(field) or source.get(field))
    for field, value in source.items():
        if field in {"id", "match_id", "combate_id"} or field in LINK_FIELDS | METRIC_FIELDS | FLAG_FIELDS:
            continue
        if not merged.get(field) and value:
            merged[field] = value
    return merged


def _fetch_all(client: Client, table: str) -> List[dict]:
    rows = []
    offset = 0
    while True:
        page = client.table(table).select("*").range(offset, offset + PAGE_SIZE - 1).execute().data or []
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            return rows
        offset += PAGE_SIZE


def _merge_children(
    client: Client,
    table: str,
    parent_field: str,
    parent_ids: Iterable[str],
    target_parent_id: str,
    name_field: str,
) -> None:
    source_ids = [str(value) for value in parent_ids if str(value) != target_parent_id]
    rows = []
    for parent_id in [target_parent_id, *source_ids]:
        rows.extend(
            client.table(table).select("*").eq(parent_field, parent_id).execute().data or []
        )

    target_by_name = {
        str(row.get(name_field) or ""): row
        for row in rows
        if str(row.get(parent_field)) == target_parent_id
    }
    for source in rows:
        source_parent = str(source.get(parent_field) or "")
        if source_parent == target_parent_id:
            continue
        name = str(source.get(name_field) or "")
        target = target_by_name.get(name)
        if target:
            merged = merge_participant_values(target, source)
            patch = {key: value for key, value in merged.items() if key != "id"}
            client.table(table).update(patch).eq("id", target["id"]).execute()
            client.table(table).delete().eq("id", source["id"]).execute()
            target_by_name[name] = {**target, **patch}
        else:
            client.table(table).update({parent_field: target_parent_id}).eq("id", source["id"]).execute()
            target_by_name[name] = {**source, parent_field: target_parent_id}


def _apply_groups(
    client: Client,
    model: str,
    plan: List[dict],
    legacy_id_mapping: Optional[Dict[str, str]] = None,
) -> Dict[str, str]:
    if model == "legacy":
        table, child_table = "combates", "combate_participantes"
        parent_field, child_parent_field = "id", "combate_id"
        name_field = "nome_personagem"
        id_fields = ("match_id", "hash_luta")
    else:
        table, child_table = "matches", "match_participants"
        parent_field, child_parent_field = "match_id", "match_id"
        name_field = "character_name"
        id_fields = ("match_id",)

    legacy_id_mapping = legacy_id_mapping or {}
    for group in plan:
        desired_id = group["match_id"]
        rows = group["rows"]
        target = next(
            (row for row in rows if all(str(row.get(field) or "") == desired_id for field in id_fields)),
            rows[0],
        )
        target_parent_id = str(target[parent_field])
        source_parent_ids = [str(row[parent_field]) for row in rows if row is not target]

        if model == "legacy":
            group_mapping = {str(row["id"]): target_parent_id for row in rows}
            legacy_id_mapping.update(group_mapping)
            _remap_legacy_references(client, group_mapping)

        _merge_children(
            client, child_table, child_parent_field,
            [target_parent_id, *source_parent_ids], target_parent_id, name_field,
        )
        for source in rows:
            if source is not target:
                client.table(table).delete().eq(parent_field, source[parent_field]).execute()

        patch = {field: desired_id for field in id_fields}
        if model == "canonical":
            legacy_ref = target.get("legacy_combate_id")
            if legacy_ref:
                patch["legacy_combate_id"] = legacy_id_mapping.get(str(legacy_ref), str(legacy_ref))
        client.table(table).update(patch).eq(parent_field, target_parent_id).execute()

    return legacy_id_mapping


def _remap_legacy_references(client: Client, mapping: Mapping[str, str]) -> None:
    for old_id, new_id in mapping.items():
        if old_id != new_id:
            (
                client.table("matches")
                .update({"legacy_combate_id": new_id})
                .eq("legacy_combate_id", old_id)
                .execute()
            )


def reconcile(client: Client, apply: bool = False) -> dict:
    legacy_rows = _fetch_all(client, "combates")
    legacy_participants = _fetch_all(client, "combate_participantes")
    canonical_rows = _fetch_all(client, "matches")
    canonical_participants = _fetch_all(client, "match_participants")

    legacy_plan, skipped_legacy = build_model_plan(legacy_rows, legacy_participants, "legacy")
    canonical_plan, skipped_canonical = build_model_plan(
        canonical_rows, canonical_participants, "canonical"
    )
    summary = {
        "legacy": legacy_plan,
        "canonical": canonical_plan,
        "skipped": {"legacy": skipped_legacy, "canonical": skipped_canonical},
    }

    for model in ("legacy", "canonical"):
        for group in summary[model]:
            old_ids = [
                str(row["id"] if model == "legacy" else row["match_id"])
                for row in group["rows"]
            ]
            print(f"{model}: {old_ids} -> {group['match_id']}")
    print(
        "Skipped without complete saved events/participants: "
        f"legacy={skipped_legacy}, canonical={skipped_canonical}"
    )

    if apply:
        legacy_id_mapping = _apply_groups(client, "legacy", legacy_plan)
        _apply_groups(client, "canonical", canonical_plan, legacy_id_mapping)
        _remap_legacy_references(client, legacy_id_mapping)
        print(f"Applied. Legacy ID mappings updated: {len(legacy_id_mapping)}")
    else:
        print("Dry-run only. No database rows were changed; pass --apply to write changes.")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Report planned changes (default).")
    mode.add_argument("--apply", action="store_true", help="Apply ID updates and duplicate merges.")
    parser.add_argument(
        "--confirm-staging",
        action="store_true",
        help="Confirms that --apply targets a dedicated staging project.",
    )
    args = parser.parse_args()

    if args.apply and not args.confirm_staging:
        parser.error("--apply requires --confirm-staging.")

    url = os.environ.get("SUPABASE_URL", "").strip()
    service_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not url or not service_key:
        parser.error("Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY.")
    client = create_client(url, service_key)
    reconcile(client, apply=args.apply)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())