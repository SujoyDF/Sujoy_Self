from disposition_stats import average, count_by_status, percentage


def test_average_basic():
    assert average([1, 2, 3]) == 2


def test_average_empty():
    assert average([]) == 0


def test_percentage_basic():
    assert percentage(1, 4) == 25


def test_percentage_zero_whole():
    assert percentage(5, 0) == 0


def test_count_by_status():
    records = [
        {"status": "won"},
        {"status": "lost"},
        {"status": "won"},
    ]
    assert count_by_status(records) == {"won": 2, "lost": 1}
