# AGENTS.md

This file provides guidance to GitHub Copilot (and other AI coding agents) when working with code in
this repository.

> **Source of truth:** the authoritative project instructions live in [`CLAUDE.md`](./CLAUDE.md)
> (originally written for Claude Code). This file mirrors the same content for tools that read
> `AGENTS.md` instead. If the two files ever diverge, treat `CLAUDE.md` as canonical and update this
> file to match.

## Project overview

`kbot-installer` is a CLI tool (`kbot-installer` entry point, see `pyproject.toml`) for installing,
updating, and managing "kbot" products inside a local **workarea**. It fetches product sources from
git providers (GitHub, Bitbucket, Nexus) or object storage (S3, Azure Blob), tracks product
dependencies, and lays out/updates the resulting workspace on disk.

All actual Python source lives under `core/python/` (this is the package root — see
`pythonpath = core/python` in `pytest.ini` and `PYTHONPATH` in `tox.ini`). Top-level packages
(`auth`, `backend`, `cli`, `credentials`, `database`, `errors`, `git`, `installable`,
`installer_support`, `interactivity`, `publisher`, `security`, `service`, `setup`, `storage`, `updatable`, `utils`,
`workarea`, `writer`) are imported as absolute imports, e.g. `from installable.base import InstallableBase`, not
`from core.python.installable...`.

`errors` is a namespace package shared with kbot (no `errors/__init__.py`, in either repo).
`errors/base.py` holds `ErrorCode`, and each code has its own lowercase module (`errors/kb0002.py` → `KB0002`,
imported as `from errors.kb0002 import KB0002`); kbot adds `errors/factory.py` and its own codes.

`service` is a namespace package shared with kbot (no `service/__init__.py`, in either repo). Import its modules
directly (`from service.nexus_service import NexusService`). kbot adds `service/base.py`, `service/factory.py` and one
`<name>_service.py` per Konverso microservice, so never add a module with one of these names here.

`security` is likewise a namespace package shared with kbot (no `security/__init__.py`, in either repo).
`security/vault/` holds the secret vaults: implementations (`{name}_vault.py`), `factory.py`, and
`registry.py`, kbot's `VaultRegistry` (a singleton): `get(name, **kwargs)` builds the vault of a kbot vault name used in
`<VAULT>::<key>` setting values (`VARIABLE`, `VALUE`, `ALIAS`, `SECRET`, `AZUREKEYVAULT`, `AWSSECRETMANAGER`,
`OCIVAULT`, `HASHICORPVAULT`) with the `factory.py` builder on first request, then returns the registered one. Vaults only look
a key up: the settings reader (kbot's `Settings`) expands `%(name)v` references before passing the key.

## Common commands

Package management and running use `uv`; a `Makefile` wraps the common workflows (also exposed as
Claude commands in `.claude/commands/`, which run in French):

```bash
make install-dev        # uv sync --all-packages --all-groups --all-extras
make format              # ruff format .
make lint                # ruff check . (no fixes)
make lint-fix            # ruff check --fix .
make check                # format then lint
make test                # unit tests: pytest -n logical, random order, strict checks (no coverage)
make coverage            # the same with coverage, then the 90% per-module gate (Coverage workflow, on demand)
make test PYTEST_ARGS="core/python/auth --randomly-seed=1"   # scope or replay an order
make test UV_RUN="uv run --no-sync"   # keep a venv you overlaid locally (no re-sync on uv.lock)
make test-integration    # tests under tests/integration/ (marker integration), serially
make clean                # remove __pycache__, .pytest_cache, .coverage, htmlcov, .ruff_cache
```

Run a single test directly with pytest (pythonpath is already configured via `pytest.ini`):

```bash
uv run python -m pytest core/python/database/tests/test_factory.py::test_add_db_internal -v
```

`tox` runs the full matrix (py314, with `deps`/`lint`/`typecheck`/`test` envs) using
locked `uv` environments:

```bash
uvx tox                       # everything
uvx tox -e py314-test         # just the test env
uvx tox -e py314-typecheck    # ty check core/python
uvx tox -e py314-lint         # ruff check + pylint --errors-only core/python
uvx tox -e py314-deps         # deptry . (unused/missing dependency check)
```

Type checking uses `ty` (see `[tool.ty]` in `pyproject.toml`); linting is `ruff check` (rules:
`select = ["ALL"]` with specific ignores in `ruff.toml`) plus `pylint --errors-only`. Tests, examples,
and a handful of legacy scripts (`kbot.py`, `nexus.py`, `setup_workarea.py`, `gitpassword.py`,
`deps.py`) are excluded from lint/typecheck — check `ruff.toml` and `pyproject.toml`
(`[tool.ty.src].exclude`, `[tool.deptry]`) before assuming a file should be clean.

## Architecture

### General overviw

#### Storage implementations
```mermaid
classDiagram
   Storage <|.. AzureBlobStorage
   Storage <|.. NexusStorage
   Storage <|.. OCIStorage
   Storage <|.. S3Storage
```

#### Code Provider implementations
```mermaid
classDiagram
   Provider <|.. GitHubProvider
   Provider <|.. BitbucketProvider
   Provider <|.. StorageProvider
```

#### Provider/Storage relationships
```mermaid
classDiagram
   Provider --> Storage : uses
   Provider --> Versioner : uses
```

#### Versioner implementations
```mermaid
classDiagram
   Versioner <|.. DulwichVersioner
   Versioner <|.. Pygit2Versioner
```

#### Database implementations
```mermaid
classDiagram
   Database <|.. InternalDatabase
   Database <|.. ExternalDatabase
```

#### Installable implementations
```mermaid
classDiagram
   Installable <|.. Workarea
   Installable <|.. Database
```

#### Downloadable implementations
```mermaid
classDiagram
   Downloadable <|.. Product
   Downloadable <|.. Bundle
```

```mermaid
classDiagram
   cli --> Downloadable
   cli --> Installable
   cli --> Updatable
   cli --> Upgrable
```


### Factory + naming-convention pattern (used pervasively)

Nearly every extensible subsystem (`auth`, `backend`, `credentials`, `database`, `git/provider`,
`git/versioner`, `installable`, `updatable`, `publisher`, `storage`, `writer`) follows the
same shape:

- `base.py` — an ABC defining the interface (e.g. `AuthBase`, `StorageBackend`, `DatabaseBackend`,
  `InstallableBase`, `UpdaterBase`).
- One module per concrete implementation, named `{name}_{package}.py` containing class `{Name}{Package}`
  — e.g. `s3_backend.py:S3Backend`, `github_provider.py:GithubProvider`, `strict_updatable.py:StrictUpdatable`.
- `factory.py` — a small `create_x(name, **kwargs)` / `add_x(name, **kwargs)` function that resolves
  the implementation dynamically by name using `utils/factory/factory.py`'s `factory_class` /
  `factory_object` / `factory_method`. These use `importlib` + the naming convention above to import
  `{package}.{name}_{package}` and instantiate `{Name}{Package}`, so **new implementations don't require
  registration** — just add the file following the naming convention.

When adding a new backend/provider/updatable/etc., follow this convention exactly (module name and class
name are derived programmatically, not looked up in a registry) and add a corresponding `tests/`
package alongside it.

### Core domains

- **`git/provider`** — clone-only interface (`ProviderBase.clone`) for fetching product sources from
  GitHub, Bitbucket, Nexus, or storage-backed sources. `selector_provider.py` picks a provider based on
  config; `credential_manager.py` and `git/provider/config.py` resolve auth from env vars (see
  `core/python/env.example`) or the `credentials` package.
- **`git/versioner`** — full git operations (clone/add/pull/commit/push) via `dulwich`
  (`dulwich_versioner.py`), used where the installer needs to write back to a repo, not just fetch it.
- **`credentials`** — per-provider credential models (GitHub token, Bitbucket app password, S3, Azure
  storage, SSH, Nexus) resolved via `factory.py`.
- **`auth`** — HTTP auth strategies (API key, basic, bearer, login-refresh, SSH) shared by storage/service
  clients, combined via `auth_mixin.py`.
- **`backend`** / **`storage`** — object storage abstraction (S3, Azure Blob, Nexus) for storing/fetching
  bundled product archives; `storage/download_utils.py` and `service/nexus_*` implement the actual
  transfer logic.
- **`database`** — internal vs. external DB backend selection (`internal_database.py`, `external_database.py`) for
  wherever the installer needs persistent state.
- **`installable`** — the core domain model. `InstallableBase` defines the lifecycle
  (`load_from_installer_folder`, `to_xml`/`to_json`, `download`, `get_dependencies`, `install`,
  `update`, `upgrade`, `downgrade`, `repair`, `backup`/`restore`, `uninstall`/`delete`); most of these
  default to `raise NotImplementedError` and are opted into per-installable-type.
  - `ProductInstallable` — a single product, described by `description.xml` (+ optional JSON), with BFS
    dependency resolution (`dependency_graph.py`, `product_collection.py`).
  - `BundleInstallable` — a group/bundle of products (see root `bundle.py`).
  - `WorkareaInstallable` — installs/updates the whole `Workarea` (see `workarea/workarea.py`, a pydantic
    model of `installer_root`/`work_root`/`products`/`rules`) and delegates *how* an update is applied to
    the **updatable strategy** (`updatable/`: `strict`, `smooth`, `repair`, `interactive`),
    selected via `updatable/factory.py:add_updatable`.
- **`workarea`** — filesystem layout rules for the installed workspace; `workarea_rule.py` /
  `rule_action.py` apply rules from `conf/rules.json` (copy/symlink/etc. between namespaced products and
  the aggregated workarea).
- **`cli`** — Click-based CLI (`cli/commands.py`, entry point `cli/__main__.py:main`). Commands call into
  `installable.factory.create_installable(...)` and `installer_support.installer_service.InstallerService`
  rather than reimplementing logic; new subcommands should follow this pattern.
- **`installer_support`** — glue used by both the CLI and the installer runtime: env loading
  (`env_loader.py`, reads vars like those in `core/python/env.example`), logging setup
  (`logging_config.py`, configured from `logging.conf`), and `installer_service.py`/`installation_table.py`
  for tracking installed product state.

### Tests

Same rules as kbot `AGENTS.md` -> Testing & QA (one module per unit test file, one assertion per
test, `test_<target>_<valid|invalid>_<behavior>` names, documented fixtures, no real I/O in unit
tests, 90% line coverage per module credited by its own test file). This repository keeps
`pytest-mock` (`mocker`) for mocks.

The rules are enforced by `kbot_testing` (shipped in this wheel and loaded by the root `conftest.py`
of every Konverso repository): `kbot_testing.plugin` (collection errors for rule violations,
`ForbiddenSideEffect` on network/database/sub-process use in unit tests, `os.environ` restored after
each test, parent-product guard, `import_isolated` fixture), `python -m kbot_testing.coverage_gate`
(run by `make coverage`, on demand in the Coverage workflow) and `python -m kbot_testing.ratchet --base origin/<base>` (CI). Modules and
test files listed in `.pending-tests.txt` are not yet compliant and are exempt; the list may only
shrink, and `fail_under` in `[tool.coverage.report]` of `pyproject.toml` may only rise.

A unit test of `<D>/<stem>.py` lives in `<D>/tests/test_<stem>.py`; integration tests live in
`<D>/tests/integration/`.
Coverage config lives in `pyproject.toml` (`[tool.coverage.*]`, C tracer: the `sysmon` core
breaks per-test contexts). `core/python/conftest.py` applies session-wide to every test:
`os.fsync` is a no-op and `GIT_CONFIG_GLOBAL`/`GIT_CONFIG_NOSYSTEM` hide the user/system gitconfig
(speed + isolation for dulwich-backed tests); tests must not rely on `~/.gitconfig` or on real
fsync calls.

## Docstrings

See "Google docstrings for generated code" below — this policy is enforced for all Python code
written or generated in this repo.

## Google docstrings for generated code

When writing or generating Python code, add docstrings in **Google format** (English).

### What to document

- **Modules**: one-line summary; add a short paragraph if the module role is not obvious.
- **Public classes and functions**: always document.
- **Private helpers** (`_name`): only when behavior is non-obvious.

Do not restate the signature in prose; use `Args`, `Returns`, and `Raises` instead.

### Format

```python
def clone_and_checkout(
    self,
    target_path: str | Path,
    branch: str | None = None,
) -> None:
    """Clone a repository and optionally checkout a branch.

    Args:
        target_path: Local path where the repository should be cloned.
        branch: Branch to checkout after cloning. If None, no checkout is performed.

    Raises:
        ProviderError: If the clone operation fails.

    """
```

```python
class Version:
    """Semantic version with major, minor, and patch components.

    Attributes:
        major: Major version number.
        minor: Minor version number.
        patch: Patch version number.

    """
```

### Rules

- Summary line: imperative mood, ends with a period.
- Blank line between summary and sections.
- Section order: `Args` → `Returns` → `Raises` → `Yields` (when applicable).
- Type hints live in the signature; docstrings describe meaning, not types (unless clarifying).
- Blank line after last section.
