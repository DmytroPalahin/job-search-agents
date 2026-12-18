"""What holds for every test: none of them calls the network.

A test that reached a source would depend on the day it runs, would show the source a
program that asks for nothing, and could put the answer of a real company on a screen
or in a log. A test gives the client a script in place of the network (`tests/fakes.py`);
one that forgets fails here, before a byte leaves.
"""

import socket
from typing import Never

import pytest


class NetworkCalledError(AssertionError):
    """A test tried to reach the network."""


def refuse(*arguments: object, **named: object) -> Never:
    """Stand in for what opens a connection or looks up a name, and refuse."""
    raise NetworkCalledError(
        "a test tried to reach the network: give the client a script "
        "(tests/fakes.py) in place of it"
    )


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Refuse, for the time of each test, to connect a socket or to look up a name."""
    monkeypatch.setattr(target=socket.socket, name="connect", value=refuse)
    monkeypatch.setattr(target=socket.socket, name="connect_ex", value=refuse)
    monkeypatch.setattr(target=socket, name="getaddrinfo", value=refuse)
