-- Pakistan's calendar day, in one place. The app runs only in Pakistan.
create function app.local_day(p_at timestamptz) returns date
language sql immutable set search_path = '' as $$
  select (p_at at time zone 'Asia/Karachi')::date
$$;

create function app.today() returns date
language sql stable set search_path = '' as $$
  select app.local_day(now())
$$;

revoke execute on function app.local_day(timestamptz), app.today() from public;
grant execute on function app.local_day(timestamptz), app.today() to repdesk_api, repdesk_worker;
