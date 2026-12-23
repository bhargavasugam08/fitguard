create table if not exists public.fit_users (
    id uuid primary key default gen_random_uuid(),
    phone text not null unique,
    name text not null default 'User',
    calorie_goal integer not null default 2200
        check (calorie_goal between 1000 and 6000),
    protein_goal numeric(8, 1) not null default 120
        check (protein_goal between 20 and 400),
    water_goal_ml integer not null default 3000
        check (water_goal_ml between 500 and 8000),
    water_reminders_enabled boolean not null default true,
    food_reminders_enabled boolean not null default true,
    created_at timestamptz not null default now()
);

create table if not exists public.fit_logs (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.fit_users(id) on delete cascade,
    log_type text not null check (log_type in ('food', 'water')),
    raw_text text not null,
    estimated boolean not null default false,
    calories integer not null default 0 check (calories >= 0),
    protein numeric(8, 1) not null default 0 check (protein >= 0),
    carbs numeric(8, 1) not null default 0 check (carbs >= 0),
    fat numeric(8, 1) not null default 0 check (fat >= 0),
    water_ml integer not null default 0 check (water_ml >= 0),
    created_at timestamptz not null default now()
);

create table if not exists public.fit_workouts (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.fit_users(id) on delete cascade,
    raw_text text not null,
    exercise text not null,
    sets integer not null default 0 check (sets >= 0),
    reps integer not null default 0 check (reps >= 0),
    weight_kg numeric(8, 2) not null default 0 check (weight_kg >= 0),
    created_at timestamptz not null default now()
);

create index if not exists fit_logs_user_created_at_idx
    on public.fit_logs (user_id, created_at desc);
create index if not exists fit_workouts_user_created_at_idx
    on public.fit_workouts (user_id, created_at desc);

alter table public.fit_users enable row level security;
alter table public.fit_logs enable row level security;
alter table public.fit_workouts enable row level security;

grant usage on schema public to service_role;
grant all on public.fit_users, public.fit_logs, public.fit_workouts to service_role;

notify pgrst, 'reload schema';
