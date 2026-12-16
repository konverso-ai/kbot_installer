"""Shared fixtures for the service tests."""

from unittest.mock import create_autospec

import pytest
from pytest_mock import MockerFixture
from service.nexus_files import NexusFiles
from service.nexus_service import NexusService
from utils.async_api_client import AsyncAPIClient


# --- nexus_file / nexus_files ---
@pytest.fixture
def mock_service() -> NexusService:
    """Provide a strict NexusService instance to bind files to.

    Replaces: nothing (passed explicitly to ``from_json`` / ``empty``).
    Kind: mock.
    Behaviour: autospec of NexusService; async methods are AsyncMock returning mocks.
    Not exercised: every real Nexus HTTP call.
    Scope: function (call records are per test).

    Returns:
        The autospec NexusService instance.

    """
    return create_autospec(NexusService, instance=True, spec_set=True)


# --- nexus_files ---
@pytest.fixture
def stub_files(mock_service: NexusService) -> NexusFiles:
    """Provide a NexusFiles collection with four known assets.

    Replaces: nothing.
    Kind: data.
    Behaviour: paths ``/a/b/x.txt``, ``/a/b/y.zip``, ``/a/c/z.txt`` and ``w.txt``,
        with increasing ``lastModified`` values (``w.txt`` has none).
    Not exercised: pagination.
    Scope: function (the collection is mutable).

    Returns:
        The populated collection bound to ``mock_service``.

    """
    items = [
        {"path": "/a/b/x.txt", "lastModified": "2024-01-01"},
        {"path": "/a/b/y.zip", "lastModified": "2024-03-01"},
        {"path": "/a/c/z.txt", "lastModified": "2024-02-01"},
        {"path": "w.txt"},
    ]
    return NexusFiles.from_json({"items": items}, service=mock_service)


# --- nexus_service ---
@pytest.fixture
def mock_client(mocker: MockerFixture) -> AsyncAPIClient:
    """Provide the AsyncAPIClient used by ``service.nexus_service``.

    Replaces: service.nexus_service.AsyncAPIClient.
    Kind: mock.
    Behaviour: the class returns one autospec instance, which is also what
        ``async with`` yields; its async methods are AsyncMock.
    Not exercised: real HTTP transport and file streaming.
    Scope: function (call records are per test).

    Returns:
        The autospec client instance.

    """
    client = create_autospec(AsyncAPIClient, instance=True, spec_set=True)
    client.__aenter__.return_value = client
    mocker.patch("service.nexus_service.AsyncAPIClient", autospec=True, return_value=client)
    return client


# --- nexus_service ---
@pytest.fixture
def mock_nexus_files(mocker: MockerFixture) -> type[NexusFiles]:
    """Provide the NexusFiles class used by ``service.nexus_service``.

    Replaces: service.nexus_service.NexusFiles.
    Kind: mock.
    Behaviour: autospec class; ``empty`` and ``from_json`` return one shared autospec
        instance whose ``continuation_token`` is None.
    Not exercised: real payload parsing.
    Scope: function (call records are per test).

    Returns:
        The patched class.

    """
    cls = mocker.patch("service.nexus_service.NexusFiles", autospec=True)
    instance = create_autospec(NexusFiles, instance=True)
    instance.continuation_token = None
    cls.empty.return_value = instance
    cls.from_json.return_value = instance
    return cls
