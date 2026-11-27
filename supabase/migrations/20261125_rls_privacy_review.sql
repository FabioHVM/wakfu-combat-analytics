-- RLS e privacidade: menor privilégio para perfis, partidas e fila.

alter table public.profiles
    add column if not exists is_publico boolean not null default false,
    add column if not exists consentimento_compartilhamento boolean not null default false;

alter table public.combates
    add column if not exists is_publico boolean not null default true;

alter table public.logs_pendentes enable row level security;
alter table public.profiles enable row level security;
alter table public.combates enable row level security;
alter table public.combate_participantes enable row level security;

-- Remove policies antigas que permanecem permissivas por combinacao OR com as novas.
drop policy if exists "Atualizar vinculo participantes autenticado" on public.combate_participantes;
drop policy if exists "Participantes visíveis para todos" on public.combate_participantes;
drop policy if exists "Combates visíveis para todos" on public.combates;
drop policy if exists "Leitura publica de perfis" on public.profiles;
drop policy if exists "Perfis visíveis para todos" on public.profiles;

-- PERFIS

drop policy if exists "profiles_select_public_or_owner" on public.profiles;
create policy "profiles_select_public_or_owner"
on public.profiles for select
using (
    auth.uid() = id
    or (
        is_publico = true
        and consentimento_compartilhamento = true
    )
);

drop policy if exists "profiles_insert_owner" on public.profiles;
create policy "profiles_insert_owner"
on public.profiles for insert
to authenticated
with check (auth.uid() = id);

drop policy if exists "profiles_update_owner" on public.profiles;
create policy "profiles_update_owner"
on public.profiles for update
to authenticated
using (auth.uid() = id)
with check (auth.uid() = id);

drop policy if exists "profiles_delete_owner" on public.profiles;
create policy "profiles_delete_owner"
on public.profiles for delete
to authenticated
using (auth.uid() = id);

-- PARTIDAS

drop policy if exists "combates_select_public" on public.combates;
create policy "combates_select_public"
on public.combates for select
using (
    (
        is_publico = true
        and (
            enviado_por is null
            or exists (
                select 1
                from public.profiles p
                where p.id = combates.enviado_por
                  and p.is_publico = true
                  and p.consentimento_compartilhamento = true
            )
        )
    )
    or enviado_por = auth.uid()
);

drop policy if exists "combates_insert_sender" on public.combates;
create policy "combates_insert_sender"
on public.combates for insert
to authenticated
with check (enviado_por = auth.uid());

drop policy if exists "combates_update_sender" on public.combates;
create policy "combates_update_sender"
on public.combates for update
to authenticated
using (enviado_por = auth.uid())
with check (
    enviado_por = auth.uid()
    or (enviado_por is null and is_publico = false)
);

drop policy if exists "combates_delete_sender" on public.combates;
create policy "combates_delete_sender"
on public.combates for delete
to authenticated
using (enviado_por = auth.uid());

-- Permite ao remetente anonimizar a partida sem torna-la publica.
drop policy if exists "matches_update_sender" on public.matches;
create policy "matches_update_sender"
on public.matches for update
to authenticated
using (sent_by = auth.uid())
with check (
    sent_by = auth.uid()
    or (sent_by is null and is_public = false)
);

-- PARTICIPANTES DA PARTIDA

drop policy if exists "combate_participantes_select_public" on public.combate_participantes;
create policy "combate_participantes_select_public"
on public.combate_participantes for select
using (
    exists (
        select 1
        from public.combates c
        where c.id = combate_participantes.combate_id
          and (
              (
                  c.is_publico = true
                  and (
                      c.enviado_por is null
                      or exists (
                          select 1
                          from public.profiles p
                          where p.id = c.enviado_por
                            and p.is_publico = true
                            and p.consentimento_compartilhamento = true
                      )
                  )
              )
              or c.enviado_por = auth.uid()
          )
    )
);

drop policy if exists "combate_participantes_insert_sender" on public.combate_participantes;
create policy "combate_participantes_insert_sender"
on public.combate_participantes for insert
to authenticated
with check (
    exists (
        select 1
        from public.combates c
        where c.id = combate_participantes.combate_id
          and c.enviado_por = auth.uid()
    )
);

drop policy if exists "combate_participantes_update_sender" on public.combate_participantes;
create policy "combate_participantes_update_sender"
on public.combate_participantes for update
to authenticated
using (
    exists (
        select 1
        from public.combates c
        where c.id = combate_participantes.combate_id
          and c.enviado_por = auth.uid()
    )
)
with check (
    exists (
        select 1
        from public.combates c
        where c.id = combate_participantes.combate_id
          and c.enviado_por = auth.uid()
    )
);

drop policy if exists "combate_participantes_delete_sender" on public.combate_participantes;
create policy "combate_participantes_delete_sender"
on public.combate_participantes for delete
to authenticated
using (
    exists (
        select 1
        from public.combates c
        where c.id = combate_participantes.combate_id
          and c.enviado_por = auth.uid()
    )
);

-- FILA OFFLINE NA NUVEM

drop policy if exists "logs_pendentes_select_owner" on public.logs_pendentes;
create policy "logs_pendentes_select_owner"
on public.logs_pendentes for select
to authenticated
using (user_id = auth.uid());

drop policy if exists "logs_pendentes_insert_owner" on public.logs_pendentes;
create policy "logs_pendentes_insert_owner"
on public.logs_pendentes for insert
to authenticated
with check (user_id = auth.uid());

drop policy if exists "logs_pendentes_update_owner" on public.logs_pendentes;
create policy "logs_pendentes_update_owner"
on public.logs_pendentes for update
to authenticated
using (user_id = auth.uid())
with check (user_id = auth.uid());

drop policy if exists "logs_pendentes_delete_owner" on public.logs_pendentes;
create policy "logs_pendentes_delete_owner"
on public.logs_pendentes for delete
to authenticated
using (user_id = auth.uid());

-- Vista comunitária sem campos sensíveis de perfil.
create or replace view public.public_profiles
with (security_invoker = true) as
select
    id,
    nickname_wakfu,
    personagens,
    servidor,
    elo_pvp
from public.profiles
where is_publico = true
  and consentimento_compartilhamento = true;

grant select on public.public_profiles to anon, authenticated;

revoke all on table
    public.profiles,
    public.combates,
    public.combate_participantes,
    public.logs_pendentes,
    public.characters,
    public.matches,
    public.match_participants,
    public.telemetry_events,
    public.public_profiles
from anon, authenticated;

grant select on table
    public.profiles,
    public.combates,
    public.combate_participantes,
    public.characters,
    public.matches,
    public.match_participants
to anon;
grant select on table public.public_profiles to anon;

grant select, insert, update, delete on table
    public.profiles,
    public.combates,
    public.combate_participantes,
    public.logs_pendentes,
    public.characters,
    public.matches,
    public.match_participants
to authenticated;
grant select, insert, delete on table public.telemetry_events to authenticated;
grant select on table public.public_profiles to authenticated;

grant usage on schema public to service_role;
grant select on table
    public.profiles,
    public.combates,
    public.combate_participantes,
    public.logs_pendentes,
    public.characters,
    public.matches,
    public.match_participants,
    public.telemetry_events,
    public.public_profiles
to service_role;
