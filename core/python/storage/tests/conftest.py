"""Shared fixtures for storage unit tests."""

import io
import subprocess
import tarfile
from collections.abc import Callable
from contextlib import nullcontext
from pathlib import Path
from typing import IO
from unittest.mock import NonCallableMagicMock, create_autospec

import pytest
from azure.storage.blob import (
    BlobClient,
    BlobServiceClient,
    ContainerClient,
    StorageStreamDownloader,
)
from oci.object_storage import ObjectStorageClient
from pytest_mock import MockerFixture

from backend.base import BackendBase
from backend.oci_storage_backend import OciStorageBackend
from storage.azure_storage import AzureStorage
from storage.config import (
    AzureStorageSettings,
    NexusStorageSettings,
    OciStorageSettings,
    S3StorageSettings,
    StorageSectionConfig,
)
from storage.nexus_storage import NexusStorage
from storage.oci_storage import OciStorage
from storage.s3_storage import S3Storage


# --- azure_storage ---
@pytest.fixture
def azure_mock_container_client() -> ContainerClient:
    """Provide a strict mock of the Azure container client.

    Replaces: nothing (injected through the mocked backend).
    Kind: mock.
    Behaviour: every method returns an autospec default; tests configure what they need.
    Not exercised: real Azure Blob Storage calls.
    Scope: function (mutable call records).
    """
    return create_autospec(ContainerClient, spec_set=True, instance=True)


@pytest.fixture
def azure_mock_blob_client(azure_mock_container_client: ContainerClient) -> BlobClient:
    """Provide a strict mock of an Azure blob client served by the container client.

    Replaces: nothing (returned by ``ContainerClient.get_blob_client``).
    Kind: mock.
    Behaviour: ``azure_mock_container_client.get_blob_client`` returns this mock.
    Not exercised: real Azure Blob Storage calls.
    Scope: function (mutable call records).
    """
    blob_client = create_autospec(BlobClient, spec_set=True, instance=True)
    azure_mock_container_client.get_blob_client.return_value = blob_client
    return blob_client


@pytest.fixture
def azure_mock_downloader(azure_mock_blob_client: BlobClient) -> StorageStreamDownloader:
    """Provide a strict mock of the downloader returned by ``BlobClient.download_blob``.

    Replaces: nothing (returned by ``azure_mock_blob_client.download_blob``).
    Kind: mock.
    Behaviour: ``azure_mock_blob_client.download_blob()`` returns this mock.
    Not exercised: real streaming from Azure Blob Storage.
    Scope: function (mutable call records).
    """
    downloader = create_autospec(StorageStreamDownloader, spec_set=True, instance=True)
    azure_mock_blob_client.download_blob.return_value = downloader
    return downloader


@pytest.fixture
def azure_mock_backend(azure_mock_container_client: ContainerClient) -> BackendBase:
    """Provide a mocked backend whose client hands out the mocked container client.

    Replaces: nothing (injected into ``AzureStorage``).
    Kind: stub.
    Behaviour: ``get_client()`` returns a blob service client mock whose ``get_container_client`` returns the container client mock.
    Not exercised: credential handling of the real Azure backend.
    Scope: function (mutable call records).
    """
    service_client = create_autospec(BlobServiceClient, spec_set=True, instance=True)
    service_client.get_container_client.return_value = azure_mock_container_client
    backend = create_autospec(BackendBase, spec_set=True, instance=True)
    backend.get_client.return_value = service_client
    return backend


@pytest.fixture
def azure_storage(azure_mock_backend: BackendBase) -> AzureStorage:
    """Provide an ``AzureStorage`` wired to the mocked backend.

    Replaces: nothing (collaborators injected).
    Kind: data.
    Behaviour: container name is ``test-container``.
    Not exercised: real Azure Blob Storage.
    Scope: function (mutable container name).
    """
    return AzureStorage(backend=azure_mock_backend, container_name="test-container")


@pytest.fixture
def azure_storage_no_client(azure_mock_backend: BackendBase) -> AzureStorage:
    """Provide an ``AzureStorage`` whose backend has no client.

    Replaces: nothing (collaborators injected).
    Kind: stub.
    Behaviour: ``backend.get_client()`` returns ``None``.
    Not exercised: real Azure Blob Storage.
    Scope: function (mutable backend stub).
    """
    azure_mock_backend.get_client.return_value = None
    return AzureStorage(backend=azure_mock_backend, container_name="test-container")


# --- oci_storage ---
@pytest.fixture
def oci_mock_client() -> ObjectStorageClient:
    """Provide a strict mock of the OCI Object Storage client.

    Replaces: nothing (injected through the mocked backend).
    Kind: mock.
    Behaviour: every method returns an autospec default; tests configure what they need.
    Not exercised: real OCI Object Storage calls.
    Scope: function (mutable call records).
    """
    return create_autospec(ObjectStorageClient, spec_set=True, instance=True)


@pytest.fixture
def oci_mock_backend(oci_mock_client: ObjectStorageClient) -> OciStorageBackend:
    """Provide a mocked OCI backend returning the mocked client.

    Replaces: nothing (injected into ``OciStorage``).
    Kind: stub.
    Behaviour: ``get_client()`` returns ``oci_mock_client``.
    Not exercised: credential handling of the real OCI backend.
    Scope: function (mutable call records).
    """
    backend = create_autospec(OciStorageBackend, spec_set=True, instance=True)
    backend.get_client.return_value = oci_mock_client
    return backend


@pytest.fixture
def oci_storage(oci_mock_backend: OciStorageBackend) -> OciStorage:
    """Provide an ``OciStorage`` wired to the mocked backend.

    Replaces: nothing (collaborators injected).
    Kind: data.
    Behaviour: bucket ``test-bucket`` in namespace ``test-namespace``.
    Not exercised: real OCI Object Storage.
    Scope: function (mutable bucket name).
    """
    return OciStorage(
        backend=oci_mock_backend,
        bucket_name="test-bucket",
        namespace_name="test-namespace",
    )


@pytest.fixture
def oci_storage_no_client(oci_mock_backend: OciStorageBackend) -> OciStorage:
    """Provide an ``OciStorage`` whose backend has no client.

    Replaces: nothing (collaborators injected).
    Kind: stub.
    Behaviour: ``backend.get_client()`` returns ``None``.
    Not exercised: real OCI Object Storage.
    Scope: function (mutable backend stub).
    """
    oci_mock_backend.get_client.return_value = None
    return OciStorage(
        backend=oci_mock_backend,
        bucket_name="test-bucket",
        namespace_name="test-namespace",
    )


# --- s3_storage ---
@pytest.fixture
def mock_s3_client() -> NonCallableMagicMock:
    """Provide a strict S3 client double.

    Replaces: nothing (handed to the backend double).
    Kind: mock.
    Behaviour: every S3 operation returns a MagicMock; tests set return values and side effects.
    Not exercised: real boto3 requests and AWS responses.
    Scope: function (call history must not leak between tests).
    """
    return NonCallableMagicMock(
        spec_set=[
            "put_object",
            "get_object",
            "delete_object",
            "delete_objects",
            "get_paginator",
            "download_fileobj",
        ]
    )


@pytest.fixture
def mock_s3_backend(mock_s3_client: NonCallableMagicMock) -> NonCallableMagicMock:
    """Provide a strict BackendBase double returning the S3 client double.

    Replaces: nothing (injected into S3Storage).
    Kind: mock.
    Behaviour: get_client() returns the mock_s3_client fixture.
    Not exercised: real boto3 session and credentials handling.
    Scope: function (return value is reconfigured by tests).
    """
    backend = create_autospec(BackendBase, instance=True, spec_set=True)
    backend.get_client.return_value = mock_s3_client
    return backend


@pytest.fixture
def s3_storage(mock_s3_backend: NonCallableMagicMock) -> S3Storage:
    """Provide an S3Storage on bucket "test-bucket" without cluster prefix.

    Replaces: nothing (its backend is the mock_s3_backend fixture).
    Kind: data.
    Behaviour: real S3Storage wired to the S3 backend double.
    Not exercised: nothing hidden beyond the backend double.
    Scope: function (bucket and cluster are mutable).
    """
    return S3Storage(backend=mock_s3_backend, bucket_name="test-bucket")


@pytest.fixture
def s3_storage_no_client(mock_s3_backend: NonCallableMagicMock) -> S3Storage:
    """Provide an S3Storage whose backend has no client.

    Replaces: nothing (its backend is the mock_s3_backend fixture).
    Kind: stub.
    Behaviour: backend.get_client() returns None.
    Not exercised: client creation failures inside the real backend.
    Scope: function (backend double is per-test).
    """
    mock_s3_backend.get_client.return_value = None
    return S3Storage(backend=mock_s3_backend, bucket_name="test-bucket")


@pytest.fixture
def mock_s3_paginator(mock_s3_client: NonCallableMagicMock) -> NonCallableMagicMock:
    """Provide a paginator double returned by the S3 client.

    Replaces: nothing (returned by mock_s3_client.get_paginator).
    Kind: mock.
    Behaviour: paginate() returns a MagicMock; tests set the pages.
    Not exercised: real S3 pagination tokens.
    Scope: function (pages are set per test).
    """
    paginator = NonCallableMagicMock(spec_set=["paginate"])
    mock_s3_client.get_paginator.return_value = paginator
    return paginator


@pytest.fixture
def stub_s3_time(mocker: MockerFixture) -> NonCallableMagicMock:
    """Freeze the clock used by S3Storage.check_authorization.

    Replaces: storage.s3_storage.time.
    Kind: stub.
    Behaviour: time.time() always returns 1.0.
    Not exercised: real elapsed-time measurement.
    Scope: function (patch undone at teardown).
    """
    stub = mocker.patch("storage.s3_storage.time", autospec=True)
    stub.time.return_value = 1.0
    return stub


# --- nexus_storage ---
@pytest.fixture
def mock_nexus_service_class(mocker: MockerFixture) -> NonCallableMagicMock:
    """Provide the patched NexusService class used by NexusStorage.

    Replaces: storage.nexus_storage.NexusService.
    Kind: mock.
    Behaviour: autospec class; its instance has async methods returning mocks.
    Not exercised: real HTTP calls to Nexus.
    Scope: function (patch undone at teardown).
    """
    return mocker.patch("storage.nexus_storage.NexusService", autospec=True)


@pytest.fixture
def mock_nexus_service(mock_nexus_service_class: NonCallableMagicMock) -> NonCallableMagicMock:
    """Provide the NexusService instance built by NexusStorage.

    Replaces: storage.nexus_storage.NexusService (instance).
    Kind: mock.
    Behaviour: autospec async methods; tests set return values and side effects.
    Not exercised: real HTTP calls to Nexus.
    Scope: function (call history must not leak between tests).
    """
    return mock_nexus_service_class.return_value


@pytest.fixture
def nexus_storage(mock_nexus_service: NonCallableMagicMock) -> NexusStorage:  # noqa: ARG001
    """Provide a NexusStorage on domain "konverso.ai" and repository "kbot_raw".

    Replaces: nothing (its service is the mock_nexus_service fixture).
    Kind: data.
    Behaviour: real NexusStorage without authentication.
    Not exercised: nothing hidden beyond the service double.
    Scope: function (service double is per-test).
    """
    return NexusStorage(domain="konverso.ai", repository="kbot_raw", auth=None)


# --- download_utils ---


@pytest.fixture
def make_tar_gz(tmp_path: Path) -> Callable[..., Path]:
    """Build a real ``.tar.gz`` archive under ``tmp_path``.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_tar_gz(members=None)`` writes ``archive.tar.gz`` holding the given
        ``{name: bytes}`` members (default ``{"hello.txt": b"payload"}``) and returns its path.
    Not exercised: archives with links or special members.
    Scope: function (writes under the per-test ``tmp_path``).
    """

    def factory(members: dict[str, bytes] | None = None) -> Path:
        path = tmp_path / "archive.tar.gz"
        with tarfile.open(path, mode="w:gz") as tar:
            for name, content in (members or {"hello.txt": b"payload"}).items():
                info = tarfile.TarInfo(name=name)
                info.size = len(content)
                tar.addfile(info, io.BytesIO(content))
        return path

    return factory


@pytest.fixture
def isolated_tempdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Redirect ``tempfile`` to an empty directory under ``tmp_path``.

    Replaces: tempfile.tempdir.
    Kind: data.
    Behaviour: temporary files created by the code under test land in the returned directory.
    Not exercised: the real system temporary directory.
    Scope: function (restored by monkeypatch).
    """
    directory = tmp_path / "tmp"
    directory.mkdir()
    monkeypatch.setattr("tempfile.tempdir", str(directory))
    return directory


@pytest.fixture
def mock_download_to() -> NonCallableMagicMock:
    """Provide a ``download_to(key, stream)`` callable that writes nothing.

    Replaces: nothing.
    Kind: mock.
    Behaviour: autospecced function returning ``None``; calls can be asserted.
    Not exercised: real object download.
    Scope: function.
    """

    def download_to(key: str, stream: IO[bytes]) -> None: ...

    return create_autospec(download_to)


@pytest.fixture
def mock_popen(mocker) -> NonCallableMagicMock:
    """Replace ``subprocess.Popen`` used by the tar extractor with a running-tar double.

    Replaces: storage.download_utils.subprocess.Popen.
    Kind: mock.
    Behaviour: returns a process whose stdin is a writable mock, ``poll()`` is ``None``,
        ``wait()`` and ``returncode`` are ``0``. The patched class is returned.
    Not exercised: the real ``tar`` process and its stderr.
    Scope: function.
    """
    process = create_autospec(subprocess.Popen, instance=True)
    process.stdin = NonCallableMagicMock(spec_set=["close", "write"])
    process.returncode = 0
    process.poll.return_value = None
    process.wait.return_value = 0
    return mocker.patch("storage.download_utils.subprocess.Popen", autospec=True, return_value=process)


@pytest.fixture
def mock_tar_process(mock_popen) -> NonCallableMagicMock:
    """Expose the process created by ``mock_popen``.

    Replaces: nothing (see ``mock_popen``).
    Kind: mock.
    Behaviour: the running-tar double returned by the patched ``Popen``.
    Not exercised: the real ``tar`` process.
    Scope: function.
    """
    return mock_popen.return_value


@pytest.fixture
def stub_extractor_stream(mocker) -> NonCallableMagicMock:
    """Replace ``system_tar_gz_extractor`` with a context manager yielding a stream.

    Replaces: storage.download_utils.system_tar_gz_extractor.
    Kind: stub.
    Behaviour: yields a writable stream stub without starting any process.
    Not exercised: the real tar pipe.
    Scope: function.
    """
    stream = NonCallableMagicMock(spec_set=["write"])
    mocker.patch(
        "storage.download_utils.system_tar_gz_extractor",
        autospec=True,
        return_value=nullcontext(stream),
    )
    return stream


@pytest.fixture
def mock_which(mocker) -> NonCallableMagicMock:
    """Replace ``shutil.which`` used by download_utils.

    Replaces: storage.download_utils.shutil.which.
    Kind: stub.
    Behaviour: returns ``None`` (no system tar); tests override ``return_value``.
    Not exercised: the real executable lookup.
    Scope: function.
    """
    return mocker.patch("storage.download_utils.shutil.which", autospec=True, return_value=None)


@pytest.fixture
def mock_python_extract(mocker) -> NonCallableMagicMock:
    """Replace the Python tar fallback extractor.

    Replaces: storage.download_utils._extract_tar_gz_with_python.
    Kind: mock.
    Behaviour: does nothing.
    Not exercised: the Python extraction.
    Scope: function.
    """
    return mocker.patch("storage.download_utils._extract_tar_gz_with_python", autospec=True)


@pytest.fixture
def mock_run(mocker) -> NonCallableMagicMock:
    """Replace ``subprocess.run`` used by download_utils.

    Replaces: storage.download_utils.subprocess.run.
    Kind: mock.
    Behaviour: returns a successful completed process (exit 0).
    Not exercised: the real tar command.
    Scope: function.
    """
    return mocker.patch(
        "storage.download_utils.subprocess.run",
        autospec=True,
        return_value=subprocess.CompletedProcess([], 0, stdout="", stderr=""),
    )


# --- factory ---


@pytest.fixture
def mock_factory_method(mocker) -> NonCallableMagicMock:
    """Replace ``factory_method`` used by ``add_storage``.

    Replaces: storage.factory.factory_method.
    Kind: mock.
    Behaviour: returns a fixed storage stub (``return_value``).
    Not exercised: the dynamic loading of storage classes.
    Scope: function.
    """
    return mocker.patch("storage.factory.factory_method", autospec=True)


@pytest.fixture
def mock_add_builtin_backend(mocker) -> NonCallableMagicMock:
    """Replace ``add_builtin_backend`` used by the ``add_*_storage`` helpers.

    Replaces: storage.factory.add_builtin_backend.
    Kind: mock.
    Behaviour: returns a fixed backend stub (``return_value``).
    Not exercised: the real backend construction.
    Scope: function.
    """
    return mocker.patch("storage.factory.add_builtin_backend", autospec=True)


@pytest.fixture
def mock_add_storage(mocker) -> NonCallableMagicMock:
    """Replace ``add_storage`` used by the ``add_*_storage`` helpers.

    Replaces: storage.factory.add_storage.
    Kind: mock.
    Behaviour: returns a fixed storage stub (``return_value``).
    Not exercised: the storage factory lookup.
    Scope: function.
    """
    return mocker.patch("storage.factory.add_storage", autospec=True)


@pytest.fixture
def mock_add_builtin_storage(mocker) -> NonCallableMagicMock:
    """Replace ``add_builtin_storage`` used by ``add_storage_from_config``.

    Replaces: storage.factory.add_builtin_storage.
    Kind: mock.
    Behaviour: returns a fixed storage stub (``return_value``).
    Not exercised: the default-credentials helpers.
    Scope: function.
    """
    return mocker.patch("storage.factory.add_builtin_storage", autospec=True)


@pytest.fixture
def make_storage_config() -> Callable[..., StorageSectionConfig]:
    """Build a ``StorageSectionConfig`` with valid values for every backend.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_storage_config(cluster_name="prefix")`` returns the config; the S3
        ``cluster_name`` can be overridden.
    Not exercised: nothing (pure pydantic data).
    Scope: function.
    """

    def factory(cluster_name: str = "prefix") -> StorageSectionConfig:
        return StorageSectionConfig(
            nexus=NexusStorageSettings(domain="nexus.example.com", repository="raw"),
            s3=S3StorageSettings(bucket_name="configured", cluster_name=cluster_name),
            azure=AzureStorageSettings(account_url="https://acct.blob.core.windows.net", container_name="configured"),
            oci=OciStorageSettings(bucket_name="configured", namespace_name="ns"),
        )

    return factory


@pytest.fixture
def mock_add_azure_storage(mocker) -> NonCallableMagicMock:
    """Replace ``add_azure_storage`` used by ``add_storage_from_settings``.

    Replaces: storage.factory.add_azure_storage.
    Kind: mock.
    Behaviour: returns a fixed storage stub (``return_value``).
    Not exercised: the Azure backend wiring.
    Scope: function.
    """
    return mocker.patch("storage.factory.add_azure_storage", autospec=True)


@pytest.fixture
def mock_add_s3_storage(mocker) -> NonCallableMagicMock:
    """Replace ``add_s3_storage`` used by ``add_storage_from_settings``.

    Replaces: storage.factory.add_s3_storage.
    Kind: mock.
    Behaviour: returns a fixed storage stub (``return_value``).
    Not exercised: the S3 backend wiring.
    Scope: function.
    """
    return mocker.patch("storage.factory.add_s3_storage", autospec=True)


@pytest.fixture
def mock_add_oci_storage(mocker) -> NonCallableMagicMock:
    """Replace ``add_oci_storage`` used by ``add_storage_from_settings``.

    Replaces: storage.factory.add_oci_storage.
    Kind: mock.
    Behaviour: returns a fixed storage stub (``return_value``).
    Not exercised: the OCI backend wiring.
    Scope: function.
    """
    return mocker.patch("storage.factory.add_oci_storage", autospec=True)


@pytest.fixture
def mock_factory_function(mocker) -> NonCallableMagicMock:
    """Replace ``factory_function`` used by ``add_builtin_storage``.

    Replaces: storage.factory.factory_function.
    Kind: mock.
    Behaviour: returns a builder mock (``return_value``) that returns a storage stub.
    Not exercised: the dynamic attribute lookup.
    Scope: function.
    """
    return mocker.patch("storage.factory.factory_function", autospec=True)
