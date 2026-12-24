"""Request limits, counted in the database so every API process shares them."""

import hashlib

from sqlalchemy import text

from app.core import db

# kind, who, most attempts, in how many seconds
Limit = tuple[str, str, int, int]


def bucket(kind: str, who: str) -> str:
    return f"{kind}:{hashlib.sha256(who.encode()).hexdigest()}"


def hit(*limits: Limit) -> bool:
    """Counts one attempt against each limit and says whether all allow it.

    Counted in its own transaction, so it is kept even if the request then fails.
    """
    calls = ", ".join(f"app.rate_hit(:b{n}, :m{n}, :s{n})" for n in range(len(limits)))
    params = {}
    for n, (kind, who, most, seconds) in enumerate(limits):
        params |= {f"b{n}": bucket(kind, who), f"m{n}": most, f"s{n}": seconds}
    with db.begin() as conn:
        return all(conn.execute(text(f"select {calls}"), params).one())
