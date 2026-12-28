create table if not exists emails (
  id uuid primary key default gen_random_uuid(),
  external_id text not null unique,
  from_addr text not null,
  subject text not null,
  body text not null,
  received_at timestamptz not null default now()
);

create table if not exists extractions (
  id uuid primary key default gen_random_uuid(),
  email_id uuid not null unique references emails(id),
  extractor text not null,
  intent text,
  order_id text,
  urgency text,
  requested_action text,
  customer_name text,
  abstained_fields text[] not null default '{}',
  created_at timestamptz not null default now()
);

create table if not exists routing_decisions (
  id uuid primary key default gen_random_uuid(),
  email_id uuid not null unique references emails(id),
  queue text not null check (queue in ('auto_draft','human_triage','escalate')),
  reason text not null,
  created_at timestamptz not null default now()
);

create table if not exists reply_drafts (
  id uuid primary key default gen_random_uuid(),
  email_id uuid not null references emails(id),
  version int not null,
  body text not null,
  status text not null default 'DRAFT'
    check (status in ('DRAFT','APPROVED','REJECTED')),
  created_by text not null default 'template',
  decided_by text,
  decided_at timestamptz,
  created_at timestamptz not null default now(),
  unique (email_id, version)
);

create table if not exists outbox (
  id uuid primary key default gen_random_uuid(),
  draft_id uuid not null unique references reply_drafts(id),
  idempotency_key text not null unique,
  body text not null,
  created_at timestamptz not null default now()
);
