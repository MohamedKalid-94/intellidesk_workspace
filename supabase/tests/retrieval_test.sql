-- Story 3.2: match_documents finds the right chunks, only in your own data.
-- Run in Supabase -> SQL Editor.
--   PASS = "Success. No rows returned."   FAIL = a red error that starts with "FAIL:"

do $$
declare
  uid_a   uuid := '00000000-0000-0000-0000-00000000000a';
  uid_b   uuid := '00000000-0000-0000-0000-00000000000b';
  a1      uuid := '00000000-0000-0000-0000-0000000000a1';
  a2      uuid := '00000000-0000-0000-0000-0000000000a2';
  b1      uuid := '00000000-0000-0000-0000-0000000000b1';
  axis1   vector := (select array_agg((case when g = 1 then 1.0 else 0.0 end)::real order by g) from generate_series(1, 768) g)::vector;
  axis2   vector := (select array_agg((case when g = 2 then 1.0 else 0.0 end)::real order by g) from generate_series(1, 768) g)::vector;
  mix     vector := (select array_agg((case when g in (1, 2) then 0.70710678 else 0.0 end)::real order by g) from generate_series(1, 768) g)::vector;
  got     text[];
  sims    float[];
  n       int;
begin
  -- Setup, as the admin: two users, three projects, five chunks.
  insert into auth.users (id, email) values (uid_a, 'a@test.local'), (uid_b, 'b@test.local');
  insert into public.projects (id, user_id, title) values (a1, uid_a, 'A one'), (a2, uid_a, 'A two'), (b1, uid_b, 'B one');
  insert into public.documents (user_id, project_id, file_name, chunk_index, content, embedding, embedding_model) values
    (uid_a, a1, 'spec.pdf',   0, 'exactly the question',  axis1, 'm'),
    (uid_a, a1, 'spec.pdf',   1, 'partly the question',   mix,   'm'),
    (uid_a, a1, 'notes.pdf',  0, 'unrelated',             axis2, 'm'),
    (uid_a, a2, 'other.pdf',  0, 'same words, other project', axis1, 'm'),
    (uid_b, b1, 'secret.pdf', 0, 'someone else''s',       axis1, 'm');

  -- The function must run with the caller's rights, so row level security still applies.
  if exists (select 1 from pg_proc where proname = 'match_documents' and prosecdef) then
    raise exception 'FAIL: match_documents is security definer and would bypass row level security';
  end if;

  -- ===== As user A =====
  set local role authenticated;
  perform set_config('request.jwt.claims', json_build_object('sub', uid_a, 'role', 'authenticated')::text, true);

  select array_agg(file_name || ':' || chunk_index order by similarity desc, file_name, chunk_index),
         array_agg(similarity order by similarity desc, file_name, chunk_index)
    into got, sims
    from public.match_documents(axis1, 5, a1);
  if got is distinct from array['spec.pdf:0', 'spec.pdf:1', 'notes.pdf:0'] then
    raise exception 'FAIL: wrong results or order for project a1: %', got;
  end if;
  if abs(sims[1] - 1.0) > 0.001 or abs(sims[2] - 0.7071) > 0.001 or abs(sims[3] - 0.0) > 0.001 then
    raise exception 'FAIL: similarities should be about 1.0, 0.707 and 0.0 but were %', sims;
  end if;

  select count(*) into n from public.match_documents(axis1, 5, a2);
  if n <> 1 then raise exception 'FAIL: the project filter returned % rows for a2', n; end if;

  select count(*) into n from public.match_documents(axis1, 10, null);
  if n <> 4 then raise exception 'FAIL: searching all of A''s projects should find 4 chunks, found %', n; end if;

  if exists (select 1 from public.match_documents(axis1, 10, null) where file_name = 'secret.pdf') then
    raise exception 'FAIL: A found B''s document, even though its vector is identical';
  end if;

  -- the limit must keep the CLOSEST chunks, so the order inside the function matters
  select array_agg(file_name || ':' || chunk_index order by similarity desc) into got
    from public.match_documents(axis1, 1, a1);
  if got is distinct from array['spec.pdf:0'] then
    raise exception 'FAIL: the single closest chunk should be spec.pdf:0 but got %', got;
  end if;

  select array_agg(file_name || ':' || chunk_index order by similarity desc) into got
    from public.match_documents(axis1, 2, a1);
  if got is distinct from array['spec.pdf:0', 'spec.pdf:1'] then
    raise exception 'FAIL: the two closest chunks should be spec.pdf:0 and spec.pdf:1 but got %', got;
  end if;

  select count(*) into n from public.match_documents(axis1, 0, a1);
  if n <> 1 then raise exception 'FAIL: match_count 0 should still return 1 row, returned %', n; end if;

  select count(*) into n from public.document_files;
  if n <> 3 then raise exception 'FAIL: the file list should show A''s 3 files, saw %', n; end if;

  -- ===== As user B =====
  perform set_config('request.jwt.claims', json_build_object('sub', uid_b, 'role', 'authenticated')::text, true);

  select count(*) into n from public.match_documents(axis1, 10, a1);
  if n <> 0 then raise exception 'FAIL: B searched A''s project and got % chunks', n; end if;

  select array_agg(file_name) into got from public.match_documents(axis1, 10, null);
  if got is distinct from array['secret.pdf'] then raise exception 'FAIL: B should only find their own file, found %', got; end if;

  -- ===== Not signed in =====
  set local role anon;
  begin
    perform * from public.match_documents(axis1, 5, a1);
    raise exception 'FAIL: a signed-out caller was allowed to run the search';
  exception when insufficient_privilege then null;
  end;

  reset role;
  delete from auth.users where id in (uid_a, uid_b);
end $$;