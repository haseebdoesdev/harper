"""Pytest settings for the capstones."""

import sys

import pytest

# The coding agent's practice repositories contain failing tests on purpose.
collect_ignore_glob = ["*/tasks/*"]


@pytest.fixture(autouse=True, scope="module")
def fresh_packages():
    """Every capstone names its packages `starter_app` and `solution_app`.

    Forget them between capstones, or the second one would import the first one's code.
    """
    for name in list(sys.modules):
        if name.split(".")[0] in ("starter_app", "solution_app"):
            del sys.modules[name]
