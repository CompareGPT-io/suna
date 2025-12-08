create table if not exists public.comparegpt_user (
    comparegpt_user_id text primary key,
    user_id uuid references auth.users (id) on delete cascade,
    created_at timestamptz default now()
);