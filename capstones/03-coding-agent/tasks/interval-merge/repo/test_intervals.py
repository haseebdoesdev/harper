import intervals


def test_merge_overlapping():
    assert intervals.merge([(5, 8), (1, 6)]) == [(1, 8)]


def test_merge_contained():
    assert intervals.merge([(1, 10), (2, 3)]) == [(1, 10)]


def test_free_slots():
    busy = [(600, 660), (540, 570)]
    assert intervals.free_slots(busy, 540, 720) == [(570, 600), (660, 720)]
