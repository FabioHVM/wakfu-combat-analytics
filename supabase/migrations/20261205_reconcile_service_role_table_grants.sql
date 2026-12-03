-- Allow the service role to merge and update match records during reconciliation.
grant select, update, delete on table
    public.combates,
    public.combate_participantes,
    public.matches,
    public.match_participants
to service_role;
