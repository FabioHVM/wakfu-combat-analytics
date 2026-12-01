-- A view publica precisa apenas de SELECT para visitantes e usuarios autenticados.
revoke references on table public.public_profiles from anon, authenticated;