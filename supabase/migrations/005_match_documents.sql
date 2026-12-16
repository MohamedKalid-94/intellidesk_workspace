-- Story 3.2.1: find the chunks closest to a question. Run in Supabase -> SQL Editor.

create or replace function public.match_documents(
  query_embedding vector(768),
  match_count     int  default 5,
  filter_project  uuid default null
)
returns table (id bigint, file_name text, chunk_index int, content text, similarity float)
language sql
stable
security invoker
as $$
  select d.id, d.file_name, d.chunk_index, d.content,
         1 - (d.embedding <=> query_embedding) as similarity
  from public.documents d
  where filter_project is null or d.project_id = filter_project
  order by d.embedding <=> query_embedding
  limit greatest(1, least(match_count, 20));
$$;

revoke all on function public.match_documents(vector, int, uuid) from public;
grant execute on function public.match_documents(vector, int, uuid) to authenticated;