from datetime import date, timedelta

import pytest

from app.core.values import check_joined, today


def test_join_dates_have_limits():
    for fine in (date(1950, 1, 1), today(), today() + timedelta(days=366)):
        assert check_joined(fine) == fine
    for wrong in (date(1949, 12, 31), date(202, 6, 1), today() + timedelta(days=367)):
        with pytest.raises(ValueError, match="after 1950"):
            check_joined(wrong)
