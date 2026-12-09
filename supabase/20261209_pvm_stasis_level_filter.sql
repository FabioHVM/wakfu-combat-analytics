-- 1. Tabela legada (combates)
ALTER TABLE public.combates
  ADD COLUMN IF NOT EXISTS stasis_level SMALLINT,
  ADD COLUMN IF NOT EXISTS boss_max_hp INTEGER,
  ADD COLUMN IF NOT EXISTS content_type TEXT;

ALTER TABLE public.combates
  DROP CONSTRAINT IF EXISTS combates_pvm_stasis_min_check;

ALTER TABLE public.combates
  ADD CONSTRAINT combates_pvm_stasis_min_check
  CHECK (
    modo <> 'PvM'
    OR (
      stasis_level IS NOT NULL
      AND (
        stasis_level >= 5
        OR (adjusted_level IS NOT NULL AND adjusted_level >= 200 AND stasis_level >= 2)
      )
    )
  )
  NOT VALID;

DROP INDEX IF EXISTS idx_combates_dungeon_stasis_ranking;
CREATE INDEX idx_combates_dungeon_stasis_ranking
  ON public.combates (dungeon_name, stasis_level)
  WHERE modo = 'PvM' AND (stasis_level >= 5 OR (adjusted_level >= 200 AND stasis_level >= 2));

-- 2. Tabela canônica (matches)
ALTER TABLE public.matches
  ADD COLUMN IF NOT EXISTS stasis_level SMALLINT,
  ADD COLUMN IF NOT EXISTS boss_max_hp INTEGER,
  ADD COLUMN IF NOT EXISTS content_type TEXT;

ALTER TABLE public.matches
  DROP CONSTRAINT IF EXISTS matches_pvm_stasis_min_check;

ALTER TABLE public.matches
  ADD CONSTRAINT matches_pvm_stasis_min_check
  CHECK (
    match_type <> 'PvM'
    OR (
      stasis_level IS NOT NULL
      AND (
        stasis_level >= 5
        OR (adjusted_level IS NOT NULL AND adjusted_level >= 200 AND stasis_level >= 2)
      )
    )
  )
  NOT VALID;

DROP INDEX IF EXISTS idx_matches_dungeon_stasis_ranking;
CREATE INDEX idx_matches_dungeon_stasis_ranking
  ON public.matches (dungeon_name, stasis_level)
  WHERE match_type = 'PvM' AND (stasis_level >= 5 OR (adjusted_level >= 200 AND stasis_level >= 2));