-- Story 3.1.1: document chunks with embeddings. Run in Supabase -> SQL Editor.

create extension if not exists vector;

create table if not exists public.documents (
  id              bigint generated always as identity primary key,
  user_id         uuid not null default auth.uid() references auth.users (id) on delete cascade,
  project_id      uuid not null references public.projects (id) on delete cascade,
  file_name       text not null,
  chunk_index     int  not null,
  content         text not null,
  embedding       vector(768) not null,
  embedding_model text not null,
  created_at      timestamptz not null default now(),
  unique (project_id, file_name, chunk_index)
);

create index if not exists documents_user_project_idx on public.documents (user_id, project_id);
create index if not exists documents_embedding_idx
  on public.documents using hnsw (embedding vector_cosine_ops);

alter table public.documents enable row level security;
grant select, insert, delete on public.documents to authenticated;

drop policy if exists "documents: read own" on public.documents;
create policy "documents: read own" on public.documents
  for select to authenticated
  using (user_id = (select auth.uid()));

drop policy if exists "documents: create in own project" on public.documents;
create policy "documents: create in own project" on public.documents
  for insert to authenticated
  with check (
    user_id = (select auth.uid())
    and exists (
      select 1 from public.projects p
      where p.id = documents.project_id and p.user_id = (select auth.uid())
    )
  );

drop policy if exists "documents: delete own" on public.documents;
create policy "documents: delete own" on public.documents
  for delete to authenticated
  using (user_id = (select auth.uid()));

-- One row per uploaded file, for the project page. security_invoker makes the view obey RLS.
create or replace view public.document_files with (security_invoker = true) as
  select project_id, file_name, count(*)::int as chunks, min(created_at) as uploaded_at
  from public.documents
  group by project_id, file_name;

grant select on public.document_files to authenticated;

select extversion from pg_extension where extname = 'vector';
select tablename, rowsecurity from pg_tables where tablename = 'documents';