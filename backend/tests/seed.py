"""The demo gyms and people that supabase/seed.sql creates."""

import hashlib
from uuid import UUID

GYM_A, GYM_B = "Iron House", "Lahore Fitness"
SLUG_A, SLUG_B = "iron-house", "lahore-fitness"

PEOPLE = {
    "superadmin": "superadmin@example.com",
    "owner": "owner1@example.com",
    "staff": "staff1@example.com",
    "coach": "coach1@example.com",
    "member": "+923000000001",
    "owner_b": "owner2@example.com",
    "staff_b": "staff2@example.com",
    "coach_b": "coach2@example.com",
    "member_b": "+923000000002",
}


def seed_id(name: str) -> UUID:
    return UUID(hashlib.md5(name.encode()).hexdigest())
