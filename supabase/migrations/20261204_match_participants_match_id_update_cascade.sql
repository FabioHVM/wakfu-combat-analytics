-- Keep canonical participant references aligned when a match ID is reconciled.
alter table public.match_participants
    drop constraint if exists match_participants_match_id_fkey,
    add constraint match_participants_match_id_fkey
        foreign key (match_id)
        references public.matches (match_id)
        on update cascade
        on delete cascade;
