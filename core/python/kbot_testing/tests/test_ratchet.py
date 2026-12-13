"""Tests for kbot_testing.ratchet."""

import pytest

from kbot_testing.ratchet import main
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("base", "head", "expected"),
    [
        pytest.param(
            {".pending-tests.txt": "# h\na.py\n"}, {".pending-tests.txt": "# h\na.py\nb.py\n"}, 1, id="entry-added"
        ),
        pytest.param({".pending-tests.txt": "# h\na.py\nb.py\n"}, {".pending-tests.txt": "# h\na.py\n"}, 0, id="entry-removed"),
        pytest.param({}, {".pending-tests.txt": "# h\na.py\n"}, 0, id="no-base-pending-list"),
        pytest.param(
            {"pyproject.toml": "[tool.coverage.report]\nfail_under = 80\n"},
            {"pyproject.toml": "[tool.coverage.report]\nfail_under = 70\n"},
            1,
            id="floor-lowered",
        ),
        pytest.param(
            {"pyproject.toml": "[tool.coverage.report]\nfail_under = 70\n"},
            {"pyproject.toml": "[tool.coverage.report]\nfail_under = 80\n"},
            0,
            id="floor-raised",
        ),
        pytest.param({"pyproject.toml": "[tool.coverage.report]\nfail_under = 70\n"}, {}, 1, id="floor-removed"),
        pytest.param({}, {"pyproject.toml": "[project]\nname = 'x'\n"}, 0, id="no-base-pyproject"),
    ],
)
def test_main_valid_returns_ratchet_status(git_base, base, head, expected) -> None:
    git_base(base=base, head=head)

    assert compare("eq", main(["--base", "origin/dev"]), expected)


@pytest.mark.parametrize(
    ("base", "head", "expected"),
    [
        pytest.param(
            {".pending-tests.txt": "a.py\n"},
            {".pending-tests.txt": "a.py\nc.py\nb.py\n"},
            ".pending-tests.txt: pending entries added: b.py, c.py\n",
            id="entries-added",
        ),
        pytest.param(
            {"pyproject.toml": "[tool.coverage.report]\nfail_under = 80\n"},
            {"pyproject.toml": "[tool.coverage.report]\nfail_under = 72.5\n"},
            "pyproject.toml: coverage fail_under lowered: 80 -> 72.5\n",
            id="floor-lowered",
        ),
    ],
)
def test_main_invalid_explains_failure(git_base, capsys, base, head, expected) -> None:
    git_base(base=base, head=head)
    main(["--base", "origin/dev"])

    assert compare("eq", capsys.readouterr().err, expected)
