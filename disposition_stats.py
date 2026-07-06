"""Small helper functions for summarizing lead disposition data."""


def average(numbers):
    """Return the arithmetic mean of a list of numbers."""
    if not numbers:
        return 0
    return sum(numbers) / len(numbers)


def percentage(part, whole):
    """Return what percent `part` is of `whole`."""
    if whole == 0:
        return 0
    return (part / whole) * 100


def count_by_status(records):
    """Count how many records fall under each disposition status.

    `records` is a list of dicts, each with a "status" key.
    """
    counts = {}
    for record in records:
        status = record.get("status", "unknown")
        counts[status] = counts.get(status, 0) + 1
    return counts
