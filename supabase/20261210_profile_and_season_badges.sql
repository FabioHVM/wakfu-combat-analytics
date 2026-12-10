-- 1. Badges permanentes da conta (ex.: Fundador da Era Zero)
create table if not exists public.user_badges (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  badge_slug text not null,
  destaque boolean not null default true,
  concedida_em timestamptz not null default now(),
  unique (user_id, badge_slug)
);

create index if not exists idx_user_badges_user_id on public.user_badges(user_id);

-- 2. Histórico e progresso de elo PvM por temporada
create table if not exists public.season_ranks (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  season_id text not null,
  elo_atual text not null default 'Sem Elo',
  elo_maximo text not null default 'Sem Elo',
  vitorias_calabouco integer not null default 0,
  vitorias_supremo integer not null default 0,
  pontos_temporada integer not null default 0,
  atualizado_em timestamptz not null default now(),
  unique (user_id, season_id)
);

create index if not exists idx_season_ranks_user_id on public.season_ranks(user_id);

-- 3. RLS: leitura pública e escrita restrita ao próprio usuário / service_role
alter table public.user_badges enable row level security;
alter table public.season_ranks enable row level security;

drop policy if exists "Leitura publica de user_badges" on public.user_badges;
create policy "Leitura publica de user_badges"
  on public.user_badges for select
  to anon, authenticated
  using (true);

drop policy if exists "Leitura publica de season_ranks" on public.season_ranks;
create policy "Leitura publica de season_ranks"
  on public.season_ranks for select
  to anon, authenticated
  using (true);

drop policy if exists "Usuario atualiza proprio season_rank" on public.season_ranks;
create policy "Usuario atualiza proprio season_rank"
  on public.season_ranks for all
  to authenticated
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

-- 4. Concede "Fundador da Era Zero" a todos os testadores atuais e novos cadastros durante o Beta (T0)
insert into public.user_badges (user_id, badge_slug, destaque)
select id, 'fundador_era_zero', true
from public.profiles
on conflict (user_id, badge_slug) do nothing;

create or replace function public.conceder_badge_fundador_t0()
returns trigger
language plpgsql
security definer
as $$
begin
  -- Desative/remova este trigger ao encerrar a Temporada 0 (testes fechados)
  insert into public.user_badges (user_id, badge_slug, destaque)
  values (new.id, 'fundador_era_zero', true)
  on conflict (user_id, badge_slug) do nothing;
  return new;
end;
$$;

drop trigger if exists trg_conceder_badge_fundador_t0 on public.profiles;
create trigger trg_conceder_badge_fundador_t0
after insert on public.profiles
for each row
execute function public.conceder_badge_fundador_t0();