"""Counts read as plain English."""

from cubica.domain.wording import count


def test_singular_and_plural():
    assert count(1, "plan") == "1 plan"
    assert count(0, "plan") == "0 plans"
    assert count(3, "entity", "entities") == "3 entities"
    assert count(1200, "line item") == "1,200 line items"
