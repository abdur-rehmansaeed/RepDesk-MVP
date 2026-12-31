import json
from uuid import uuid4

import pytest

from tests.seed import GYM_A, GYM_B, seed_id

PEOPLE = ["owner", "staff", "coach_user", "member_user"]

GYM_TABLES = """
    select c.relname from pg_class c
    join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relkind = 'r' and (c.relname = 'gyms' or exists (
        select 1 from pg_attribute a where a.attrelid = c.oid and a.attname = 'gym_id'))
    order by 1
"""

# Tries to read, add, edit and delete another gym's rows in every table, inside the database
# because that needs one round trip instead of hundreds. Anything that works is reported.
ATTACK = """
do $$
declare
  target uuid := '{target}';
  t text; k text; col text; n bigint; problems jsonb := '[]';
begin
  for t in {tables} loop
    k := case when t = 'gyms' then 'id' else 'gym_id' end;
    begin
      execute format('select count(*) from public.%I where %I = $1', t, k) into n using target;
      if n > 0 then problems := problems || to_jsonb('read ' || t); end if;
    exception when insufficient_privilege then null;
    end;
    select coalesce(min(attname), k) into col from pg_attribute
      where attrelid = format('public.%I', t)::regclass and attnum > 0 and not attisdropped
        and has_column_privilege(attrelid, attnum, 'update');
    begin
      execute format('update public.%1$I set %2$I = %2$I where %3$I = $1', t, col, k)
        using target;
      get diagnostics n = row_count;
      if n > 0 then problems := problems || to_jsonb('edit ' || t); end if;
    exception when insufficient_privilege then null;
    end;
    begin
      execute format('delete from public.%I where %I = $1', t, k) using target;
      get diagnostics n = row_count;
      if n > 0 then problems := problems || to_jsonb('delete ' || t); end if;
    exception when insufficient_privilege then null;
    end;
    begin
      execute format('insert into public.%I (%I) values ($1)', t, k) using target;
      problems := problems || to_jsonb('add ' || t);
    exception
      when insufficient_privilege then null;
      when foreign_key_violation then
        -- The allocation check runs first and finds no such payment.
        if t <> 'payment_allocations' then
          problems := problems || to_jsonb('add reached ' || t);
        end if;
      when others then problems := problems || to_jsonb('add reached ' || t || ': ' || sqlerrm);
    end;
  end loop;
  perform set_config('test.problems', problems::text, true);
end $$
"""


def attack(db, target_gym: str) -> list[str]:
    target = str(seed_id(f"{target_gym}:gym"))
    db.run(ATTACK.replace("{target}", target).replace("{tables}", GYM_TABLES))
    return json.loads(db.value("select current_setting('test.problems')"))


def visible_tables(db, gym: str) -> set[str]:
    """Gym tables where the current user can see at least one row of this gym."""
    readable = db.run(
        f"select relname from ({GYM_TABLES}) t"
        " where has_table_privilege(format('public.%I', relname), 'select')"
    ).scalars()
    parts = [
        f"select '{t}' where exists (select 1 from public.{t} "
        f"where {'id' if t == 'gyms' else 'gym_id'} = '{seed_id(gym + ':gym')}')"
        for t in readable
    ]
    return {name for (name,) in db.run(" union all ".join(parts))}


def test_connected_as_the_restricted_role(db):
    row = db.run(
        "select rolname, rolsuper, rolbypassrls from pg_roles where rolname = current_user"
    )
    assert tuple(row.one()) == ("repdesk_api", False, False)


def test_every_table_has_rls(db):
    rows = db.run(
        "select c.relname, c.relrowsecurity from pg_class c join pg_namespace n "
        "on n.oid = c.relnamespace where n.nspname = 'public' and c.relkind in ('r', 'p')"
    ).all()
    assert len(rows) >= 36
    assert [name for name, enabled in rows if not enabled] == []


def add_recent_rows(db, gym: str) -> None:
    """Audit entries go after a day, and the demo data is older than check-ins."""
    db.act_as("owner", gym)
    ids = {"gym": seed_id(f"{gym}:gym"), "member": seed_id(f"{gym}:member")}
    db.run(
        "insert into check_ins (gym_id, branch_id, member_id)"
        " select gym_id, branch_id, id from members where gym_id = :gym and id = :member",
        **ids,
    )
    db.run(
        "insert into audit_log (gym_id, action, entity_type) values (:gym, 'test', 'gym')",
        gym=ids["gym"],
    )


def test_demo_data_covers_every_gym_table(db):
    # Without rows to find, the isolation tests would prove nothing.
    everything = {name for (name,) in db.run(GYM_TABLES)}
    for gym in (GYM_A, GYM_B):
        add_recent_rows(db, gym)
        seen = visible_tables(db, gym)
        db.act_as("superadmin", gym)
        seen |= visible_tables(db, gym)
        # Nobody reads these directly: the last two only through their functions.
        hidden = {"inbound_messages", "training_requests", "session_changes"}
        assert everything - seen == hidden


@pytest.mark.parametrize("person", PEOPLE)
@pytest.mark.parametrize(("own", "other"), [(GYM_A, GYM_B), (GYM_B, GYM_A)])
def test_cannot_touch_another_gym(db, person, own, other):
    add_recent_rows(db, other)
    db.act_as(person, own)
    assert attack(db, other) == []


@pytest.mark.parametrize("person", PEOPLE)
def test_claiming_another_gym_gives_nothing(db, person):
    db.act_as(person, GYM_A)
    db.run("select set_config('app.gym_id', :gym, true)", gym=str(seed_id(f"{GYM_B}:gym")))
    assert attack(db, GYM_B) == []


def test_no_identity_sees_nothing(db):
    assert attack(db, GYM_A) == []
    assert db.value("select count(*) from users") == 0


def test_suspended_gym_sees_nothing(db):
    db.act_as("superadmin")
    db.run("update gyms set status = 'suspended' where id = :gym", gym=seed_id(f"{GYM_A}:gym"))
    db.act_as("owner")
    assert visible_tables(db, GYM_A) == set()


def test_users_of_another_gym_are_hidden(db):
    people = {}
    for gym in (GYM_A, GYM_B):
        db.act_as("owner", gym)
        new = uuid4()
        db.run(
            "insert into users (id, full_name, email) values (:id, 'Test Person', :email)",
            id=new,
            email=f"{new}@example.com",
        )
        db.run(
            "insert into gym_users (gym_id, user_id, role) values (:gym, :id, 'staff')",
            gym=seed_id(f"{gym}:gym"),
            id=new,
        )
        people[gym] = {new} | {seed_id(f"{gym}:{person}") for person in PEOPLE}
    db.act_as("owner")
    seen = {user for (user,) in db.run("select id from users")}
    own = "select user_id from gym_users where gym_id = :gym"
    assert seen == {user for (user,) in db.run(own, gym=seed_id(f"{GYM_A}:gym"))}
    assert people[GYM_A] <= seen
    assert not seen & (people[GYM_B] | {seed_id("superadmin")})
    db.refused(
        "insert into gym_users (gym_id, user_id, role) values (:gym, :user, 'member')",
        "row-level security",
        gym=seed_id(f"{GYM_A}:gym"),
        user=seed_id(f"{GYM_B}:member_user"),
    )


def test_record_cannot_point_to_another_gym(db):
    db.act_as("owner")
    db.refused(
        "insert into memberships (gym_id, member_id, plan_id, starts_on, expires_on, agreed_fee) "
        "values (:gym, :member, :plan, '2030-01-01', '2030-01-31', 1)",
        "violates foreign key constraint",
        gym=seed_id(f"{GYM_A}:gym"),
        member=seed_id(f"{GYM_A}:member"),
        plan=seed_id(f"{GYM_B}:plan"),
    )
