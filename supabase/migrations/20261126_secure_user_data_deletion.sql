create or replace function public.delete_own_user_data(p_expected_user_id uuid)
returns void
language plpgsql
security definer
set search_path = ''
as $function$
declare
    v_user_id uuid := auth.uid();
begin
    if v_user_id is null or p_expected_user_id is distinct from v_user_id then
        raise exception 'Authenticated user does not match the requested account'
            using errcode = '42501';
    end if;

    delete from public.logs_pendentes
    where user_id = v_user_id;

    delete from public.telemetry_events
    where user_id = v_user_id;

    update public.combate_participantes
    set user_id = null
    where user_id = v_user_id;

    update public.match_participants
    set profile_id = null,
        character_id = null
    where profile_id = v_user_id;

    delete from public.characters
    where profile_id = v_user_id;

    update public.matches
    set sent_by = null,
        is_public = false
    where sent_by = v_user_id;

    update public.combates
    set enviado_por = null,
        is_publico = false
    where enviado_por = v_user_id;

    delete from public.profiles
    where id = v_user_id;
end;
$function$;

revoke all on function public.delete_own_user_data(uuid) from public, anon, authenticated;
grant execute on function public.delete_own_user_data(uuid) to authenticated;
