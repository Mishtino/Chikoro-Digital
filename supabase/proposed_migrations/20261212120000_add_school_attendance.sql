-- School-scoped daily attendance register.
-- Apply through the reviewed staging migration process before enabling the API.
create table if not exists public.attendance_records (
  id bigserial primary key,
  school_id bigint not null references public.schools(id) on delete cascade,
  student_id bigint not null references public.students(id) on delete cascade,
  attendance_date date not null,
  status varchar(20) not null check (status in ('present','absent','late','excused')),
  note varchar(300),
  recorded_by_user_id bigint not null references public.users(id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint uq_attendance_school_student_date unique (school_id, student_id, attendance_date)
);
create index if not exists ix_attendance_school_date on public.attendance_records(school_id, attendance_date);
create index if not exists ix_attendance_school_form_date on public.attendance_records(school_id, attendance_date, student_id);
alter table public.attendance_records enable row level security;
revoke all on public.attendance_records from anon, authenticated;
