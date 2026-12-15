import copy

import pytest
from tmtool.model import load_model


@pytest.fixture(scope="session")
def _pristine():
    return load_model()


@pytest.fixture
def model(_pristine):
    """A fresh deep copy per test so negative tests can mutate it safely."""
    return copy.deepcopy(_pristine)
