"""Fixtures shared by the Dulwich versioner integration tests."""

from collections.abc import Callable
from pathlib import Path

import pytest
from dulwich import porcelain
from dulwich.repo import Repo

from auth.ssh.factory import add_ssh_auth
from git.versioner.dulwich_versioner import DulwichVersioner
from git.versioner.pull_result import PullResult

AUTHOR = b"Tester <tester@example.com>"


def _commit_all(repo: Repo, message: bytes = b"msg") -> bytes:
    """Stage everything and commit."""
    porcelain.add(repo, paths=".")
    return porcelain.commit(repo, message=message, author=AUTHOR, committer=AUTHOR)


def _commit_file(repo: Repo, name: str) -> bytes:
    """Write, stage and commit a file, returning the new commit id."""
    path = Path(repo.path) / name
    path.write_text("content")
    porcelain.add(repo, paths=[str(path)])
    return porcelain.commit(repo, message=b"msg", author=AUTHOR, committer=AUTHOR)


# --- dulwich_versioner (shared) ---
@pytest.fixture
def versioner() -> DulwichVersioner:
    """Provide a DulwichVersioner without authentication.

    Replaces: nothing.
    Kind: data.
    Behaviour: a real versioner with the default author.
    Not exercised: authenticated remote operations.
    Scope: function (cheap, built per test).
    """
    return DulwichVersioner()


# --- dulwich_versioner (pull) ---
@pytest.fixture
def upstream(tmp_path: Path) -> Path:
    """Create the upstream repository with an initial commit on master.

    Replaces: nothing.
    Kind: fake.
    Behaviour: a real repository under ``tmp_path`` holding a.txt, gone.txt and conf/app.conf.
    Not exercised: a network remote.
    Scope: function (each test mutates it).
    """
    path = tmp_path / "upstream"
    path.mkdir()
    (path / "conf").mkdir()
    (path / "a.txt").write_text("a1")
    (path / "gone.txt").write_text("gone")
    (path / "conf" / "app.conf").write_text("c1")
    with porcelain.init(str(path)) as repo:
        _commit_all(repo, b"initial")
        repo.refs[b"refs/heads/master"] = repo.head()
    return path


@pytest.fixture
def clone(tmp_path: Path, upstream: Path) -> Path:
    """Clone the upstream repository locally.

    Replaces: nothing.
    Kind: fake.
    Behaviour: a real clone on master whose ``origin`` is the local ``upstream`` path.
    Not exercised: a network remote.
    Scope: function (each test mutates it).
    """
    path = tmp_path / "clone"
    with porcelain.clone(str(upstream), str(path), branch=b"master") as repo:
        repo.refs[b"refs/heads/master"] = repo.head()
        repo.refs.set_symbolic_ref(b"HEAD", b"refs/heads/master")
    return path


@pytest.fixture
def pulled(versioner: DulwichVersioner, upstream: Path, clone: Path) -> PullResult:
    """Pull upstream changes (add, modify, delete) into the clone and return the result.

    Replaces: nothing.
    Kind: fake.
    Behaviour: a new commit upstream adds new.txt and db/upgrade_1_to_2.sql, edits a.txt and deletes gone.txt.
    Not exercised: a network remote.
    Scope: function (mutates the repositories).
    """
    (upstream / "a.txt").write_text("a2")
    (upstream / "gone.txt").unlink()
    (upstream / "new.txt").write_text("new")
    (upstream / "db").mkdir()
    (upstream / "db" / "upgrade_1_to_2.sql").write_text("sql")
    with Repo(str(upstream)) as repo:
        _commit_all(repo, b"upstream changes")
        repo.refs[b"refs/heads/master"] = repo.head()
    return versioner.pull(clone, "master")


# --- dulwich_versioner (read) ---
@pytest.fixture
def read_repo_path(tmp_path: Path) -> Path:
    """Create a repository with a single commit on the default branch.

    Replaces: nothing.
    Kind: fake.
    Behaviour: a real repository under ``tmp_path`` committing tracked.txt.
    Not exercised: remotes.
    Scope: function (each test mutates it).
    """
    path = tmp_path / "repo"
    path.mkdir()
    with porcelain.init(str(path)) as repo:
        _commit_file(repo, "tracked.txt")
    return path


@pytest.fixture
def make_tree(read_repo_path: Path) -> Callable[[dict[str, str]], None]:
    """Write untracked files into the working tree of ``read_repo_path``.

    Replaces: nothing.
    Kind: data.
    Behaviour: writes each ``{relative path: content}`` entry, creating its parent folders.
    Not exercised: symbolic links, staging, commits.
    Scope: function (writes into the per-test repository).
    """

    def make(tree: dict[str, str]) -> None:
        for name, content in tree.items():
            path = read_repo_path / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)

    return make


# --- dulwich_versioner (write) ---
@pytest.fixture
def write_repo_path(tmp_path: Path) -> Path:
    """Create a repository with two committed files.

    Replaces: nothing.
    Kind: fake.
    Behaviour: a real repository under ``tmp_path`` committing a.txt and sub/b.txt.
    Not exercised: remotes.
    Scope: function (each test mutates it).
    """
    path = tmp_path / "repo"
    path.mkdir()
    (path / "sub").mkdir()
    (path / "a.txt").write_text("a1")
    (path / "sub" / "b.txt").write_text("b1")
    with porcelain.init(str(path)) as repo:
        _commit_all(repo)
    return path


@pytest.fixture
def unstaged_edit(versioner: DulwichVersioner, write_repo_path: Path) -> Path:
    """Stage a modification of a.txt, unstage it and return the repository path.

    Replaces: nothing.
    Kind: fake.
    Behaviour: a.txt holds "a2" in the working tree and nothing is staged.
    Not exercised: unstaging of additions.
    Scope: function (mutates the repository).
    """
    (write_repo_path / "a.txt").write_text("a2")
    versioner.add(write_repo_path, ["a.txt"])
    versioner.unstage(write_repo_path, ["a.txt"])
    return write_repo_path


@pytest.fixture(params=[False, True], ids=["relative", "absolute"])
def unstaged_pair(request: pytest.FixtureRequest, versioner: DulwichVersioner, write_repo_path: Path) -> Path:
    """Stage a modification and an addition, then unstage both by relative or absolute path.

    Replaces: nothing.
    Kind: fake.
    Behaviour: a.txt is modified and new.txt is untracked afterwards; runs once per path style.
    Not exercised: unstaging without any commit.
    Scope: function (mutates the repository).
    """
    (write_repo_path / "a.txt").write_text("a2")
    (write_repo_path / "new.txt").write_text("new")
    versioner.add(write_repo_path, ["a.txt", "new.txt"])
    names = ["a.txt", "new.txt"]
    versioner.unstage(write_repo_path, [str(write_repo_path / name) for name in names] if request.param else names)
    return write_repo_path


@pytest.fixture
def reset_to_head(versioner: DulwichVersioner, write_repo_path: Path) -> Path:
    """Modify and stage a.txt, then hard-reset to HEAD; return the repository path.

    Replaces: nothing.
    Kind: fake.
    Behaviour: the repository is back at its single commit.
    Not exercised: resets to a tag.
    Scope: function (mutates the repository).
    """
    (write_repo_path / "a.txt").write_text("modified")
    versioner.add(write_repo_path, ["a.txt"])
    versioner.reset_hard(write_repo_path)
    return write_repo_path


@pytest.fixture
def rewound_to_tag(versioner: DulwichVersioner, write_repo_path: Path) -> tuple[Path, str]:
    """Commit a second change, hard-reset to the 'checkpoint' tag; return the path and tagged commit id.

    Replaces: nothing.
    Kind: fake.
    Behaviour: HEAD is back on the tagged commit.
    Not exercised: resets to HEAD.
    Scope: function (mutates the repository).
    """
    versioner.create_tag(write_repo_path, "checkpoint")
    original = versioner.head_commit_id(write_repo_path)
    (write_repo_path / "a.txt").write_text("a2")
    with Repo(str(write_repo_path)) as repo:
        _commit_all(repo, b"second")
    versioner.reset_hard(write_repo_path, "checkpoint")
    return write_repo_path, original


@pytest.fixture
def committed_removal(versioner: DulwichVersioner, write_repo_path: Path) -> Path:
    """Remove a.txt and commit the deletion; return the repository path.

    Replaces: nothing.
    Kind: fake.
    Behaviour: a.txt is deleted from the working tree and the history.
    Not exercised: commits of modifications.
    Scope: function (mutates the repository).
    """
    versioner.remove(write_repo_path, ["a.txt"])
    versioner.commit(write_repo_path, "drop a")
    return write_repo_path


# --- dulwich_versioner (ssh agent) ---
@pytest.fixture
def agent_auth(monkeypatch: pytest.MonkeyPatch):
    """Build a real SSH auth that goes through an agent socket.

    Replaces: os.environ["SSH_AUTH_SOCK"] (monkeypatch).
    Kind: fake.
    Behaviour: ``SSH_AUTH_SOCK`` points to ``/tmp/ssh-agent``; the auth is the real one.
    Not exercised: a running agent.
    Scope: function (environment restored at teardown).
    """
    monkeypatch.setenv("SSH_AUTH_SOCK", "/tmp/ssh-agent")
    return add_ssh_auth("ssh", username="git", use_agent=True)
