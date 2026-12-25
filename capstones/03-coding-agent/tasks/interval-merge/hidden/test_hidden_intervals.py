from intervals import free_slots


def test_nothing_busy():
    assert free_slots([], 540, 720) == [(540, 720)]


def test_fully_busy():
    assert free_slots([(500, 800)], 540, 720) == []


def test_busy_outside_the_day():
    assert free_slots([(100, 200), (900, 950)], 540, 720) == [(540, 720)]


def test_busy_across_the_edges():
    assert free_slots([(500, 560), (700, 900)], 540, 720) == [(560, 700)]


def test_contained_and_touching():
    assert free_slots([(550, 650), (560, 570), (650, 660)], 540, 720) == [(540, 550), (660, 720)]
