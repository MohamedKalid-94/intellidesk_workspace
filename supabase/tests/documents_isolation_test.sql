-- Story 3.1.8: documents are private, correctly shaped, and uploadable by a signed-in user.
-- Run in Supabase -> SQL Editor.
--   PASS = "Success. No rows returned."   FAIL = a red error that starts with "FAIL:"

do $$
declare
  uid_a  uuid := '00000000-0000-0000-0000-00000000000a';
  uid_b  uuid := '00000000-0000-0000-0000-00000000000b';
  proj_a uuid;
  axis1  vector := (select array_agg((case when g = 1 then 1.0 else 0.0 end)::real order by g) from generate_series(1, 768) g)::vector;
  n      int;
begin
  insert into auth.users (id, email) values (uid_a, 'a@test.local'), (uid_b, 'b@test.local');

  -- ===== User A uploads, exactly as the app does: no user_id, no id =====
  set local role authenticated;
  perform set_config('request.jwt.claims', json_build_object('sub', uid_a, 'role', 'authenticated')::text, true);

  insert into public.projects (title) values ('A project') returning id into proj_a;
  insert into public.documents (project_id, file_name, chunk_index, content, embedding, embedding_model)
    values (proj_a, 'spec.pdf', 0, 'first chunk',  axis1, 'gemini-embedding-001'),
           (proj_a, 'spec.pdf', 1, 'second chunk', axis1, 'gemini-embedding-001');

  select count(*) into n from public.documents where user_id = uid_a;
  if n <> 2 then raise exception 'FAIL: the owner column was not filled in automatically (% rows)', n; end if;

  select chunks into n from public.document_files where file_name = 'spec.pdf';
  if n is distinct from 2 then raise exception 'FAIL: the file list should show 2 chunks for spec.pdf, saw %', n; end if;

  -- the database refuses malformed data
  begin
    insert into public.documents (project_id, file_name, chunk_index, content, embedding, embedding_model)
      values (proj_a, 'bad.pdf', 0, 'x', '[1,2,3]'::vector, 'm');
    raise exception 'FAIL: a 3-number vector was stored in a 768-number column';
  exception when data_exception then null;
  end;

  begin
    insert into public.documents (project_id, file_name, chunk_index, content, embedding, embedding_model)
      values (proj_a, 'spec.pdf', 0, 'duplicate', axis1, 'm');
    raise exception 'FAIL: the same chunk was stored twice';
  exception when unique_violation then null;
  end;

  -- ===== User B tries everything =====
  perform set_config('request.jwt.claims', json_build_object('sub', uid_b, 'role', 'authenticated')::text, true);

  select count(*) into n from public.documents;
  if n <> 0 then raise exception 'FAIL: user B can read % of A''s chunks', n; end if;

  select count(*) into n from public.document_files;
  if n <> 0 then raise exception 'FAIL: user B can see % of A''s files in the file list', n; end if;

  delete from public.documents where project_id = proj_a;
  get diagnostics n = row_count;
  if n <> 0 then raise exception 'FAIL: user B deleted % of A''s chunks', n; end if;

  begin
    insert into public.documents (project_id, file_name, chunk_index, content, embedding, embedding_model)
      values (proj_a, 'forged.pdf', 0, 'forged', axis1, 'm');
    raise exception 'FAIL: user B stored a document inside A''s project';
  exception when insufficient_privilege then null;
  end;

  begin
    insert into public.documents (user_id, project_id, file_name, chunk_index, content, embedding, embedding_model)
      values (uid_a, proj_a, 'forged2.pdf', 0, 'forged', axis1, 'm');
    raise exception 'FAIL: user B stored a document that claims to belong to A';
  exception when insufficient_privilege then null;
  end;

  -- ===== Back to A: replacing a file works (delete, then store again) =====
  perform set_config('request.jwt.claims', json_build_object('sub', uid_a, 'role', 'authenticated')::text, true);
  delete from public.documents where project_id = proj_a and file_name = 'spec.pdf';
  get diagnostics n = row_count;
  if n <> 2 then raise exception 'FAIL: the owner could not remove their own file (% rows)', n; end if;

  -- ===== The index exists, as the story requires =====
  reset role;
  select count(*) into n from pg_indexes
   where tablename = 'documents' and indexdef ilike '%hnsw%' and indexdef ilike '%vector_cosine_ops%';
  if n <> 1 then raise exception 'FAIL: the HNSW cosine index is missing'; end if;

  delete from auth.users where id in (uid_a, uid_b);
end $$;

select file_name, count(*) as chunks, min(vector_dims(embedding)) as dims, max(embedding_model) as model
from public.documents group by file_name;

select chunk_index,
       round((1 - (embedding <=> (select embedding from public.documents where file_name = 'YOUR.pdf' and chunk_index = 0)))::numeric, 3) as similarity
from public.documents where file_name = 'YOUR.pdf' order by similarity desc limit 5;