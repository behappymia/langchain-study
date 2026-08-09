"""Security helpers shared by later ingestion and API modules."""

from secrets import compare_digest


def secrets_match(left: str, right: str) -> bool:
    """Compare secret-like strings without a length-based early exit."""

    return compare_digest(left.encode(), right.encode())
