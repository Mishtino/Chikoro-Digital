-- Proposed school class register. Validate against the deployed schema before applying.
create table if not exists public.school_classes (
 id bigserial primary key,
 school_id bigint not null references public.schools(id) on delete cascade,
 name varchar(80) not null,
 academic_year varchar(9) not null check (academic_year ~ '^\d{4}(-\d{4})?$'),
 class_teacher_user_id bigint references public.users(id) on delete set null,
 is_active boolean not null default true,
 created_at timestamptz not null default now(),
 updated_at timestamptz not null default now(),
 constraint uq_school_class_year unique(school_id,name,academic_year)
);
create index if not exists ix_school_classes_school_year on public.school_classes(school_id,academic_year);
alter table public.school_classes enable row level security;
revoke all on public.school_classes from anon, authenticated;
