"""Shared fixtures for the ``tools`` tests."""

import sys
from types import SimpleNamespace

import pytest
from oci.exceptions import ServiceError


# --- oci_bucket_diag ---
@pytest.fixture
def mock_oci(mocker: pytest.MonkeyPatch):
    """Provide a strict mock of the ``oci`` SDK module used by ``oci_bucket_diag``.

    Replaces: tools.oci_bucket_diag.oci.
    Kind: mock.
    Behaviour: the client answers namespace, list_objects, create_bucket and
        put_object calls with successful canned responses.
    Not exercised: real OCI requests and signers.
    Scope: function.
    """
    oci = mocker.patch("tools.oci_bucket_diag.oci", autospec=True)
    client = oci.object_storage.ObjectStorageClient.return_value
    client.base_client = SimpleNamespace(config={"region": "eu-paris-1"})
    client.get_namespace.return_value = SimpleNamespace(data="ns")
    client.list_objects.return_value = SimpleNamespace(
        data=SimpleNamespace(objects=[SimpleNamespace(name="a.txt")])
    )
    client.create_bucket.return_value = SimpleNamespace(
        data=SimpleNamespace(compartment_id="ocid1.compartment")
    )
    return oci


@pytest.fixture
def make_service_error():
    """Provide a factory of real OCI ``ServiceError`` exceptions.

    Replaces: nothing.
    Kind: data.
    Behaviour: returns ``ServiceError`` with status 404 and the given message.
    Not exercised: errors produced by the SDK itself.
    Scope: function.
    """

    def _make(message: str = "boom") -> ServiceError:
        return ServiceError(404, "NotFound", {}, message)

    return _make


@pytest.fixture
def stub_argv(monkeypatch: pytest.MonkeyPatch):
    """Provide a setter of ``sys.argv`` for the command line parser.

    Replaces: sys.argv.
    Kind: stub.
    Behaviour: ``stub_argv("--bucket-name", "b")`` makes the parser read those arguments.
    Not exercised: the real command line.
    Scope: function.
    """

    def _set(*args: str) -> None:
        monkeypatch.setattr(sys, "argv", ["oci_bucket_diag.py", *args])

    return _set
