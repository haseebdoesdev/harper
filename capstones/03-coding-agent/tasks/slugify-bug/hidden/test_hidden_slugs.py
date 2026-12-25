import pytest
from slugs import slugify


@pytest.mark.parametrize(
    ("title", "slug"),
    [
        ("  Trim me  ", "trim-me"),
        ("already-a-slug", "already-a-slug"),
        ("a -- b", "a-b"),
        ("C++ & Rust?", "c-rust"),
        ("tabs\tand\nnewlines", "tabs-and-newlines"),
        ("???", ""),
    ],
)
def test_any_title(title, slug):
    assert slugify(title) == slug
