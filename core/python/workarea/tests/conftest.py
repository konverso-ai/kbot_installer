"""Shared fixtures for the workarea tests."""

from pathlib import Path
from unittest.mock import NonCallableMagicMock, create_autospec

import pytest
from interactivity.base import InteractivePrompter
from pytest_mock import MockerFixture
from utils.product.product import Product
from workarea.rule_action import RuleAction
from workarea.workarea_rule import WorkareaRule


# --- workarea_rule / utils ---
@pytest.fixture
def make_rule():
    """Provide a factory building WorkareaRule instances.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_rule(source="a", action=RuleAction.LINK, **overrides)`` returns a rule.
    Not exercised: JSON parsing.
    Scope: function.

    Returns:
        The factory callable.

    """
    return lambda source="a", action=RuleAction.LINK, **kw: WorkareaRule(source=Path(source), action=action, **kw)


# --- utils ---
@pytest.fixture
def mock_prompter(mocker: MockerFixture) -> InteractivePrompter:
    """Provide the InteractivePrompter used by ``workarea.utils``.

    Replaces: workarea.utils.InteractivePrompter.
    Kind: mock.
    Behaviour: the class returns one autospec instance whose ``ask_yn`` answers True.
    Not exercised: reading the answer from the terminal.
    Scope: function.

    Returns:
        The autospec prompter instance.

    """
    prompter = create_autospec(InteractivePrompter, instance=True, spec_set=True)
    prompter.ask_yn.return_value = True
    mocker.patch("workarea.utils.InteractivePrompter", autospec=True, return_value=prompter)
    return prompter


# --- utils ---
@pytest.fixture
def mock_product(mocker: MockerFixture) -> type[Product]:
    """Provide the Product class used by ``workarea.utils``.

    Replaces: workarea.utils.Product.
    Kind: stub.
    Behaviour: ``from_xml_file`` returns a product named after the file's parent folder,
        ``from_json_file`` returns a bare product, ``merge`` returns the first one;
        ``to_json`` gives ``{"name": ..., "parents": []}``.
    Not exercised: description.xml / description.json parsing and merging.
    Scope: function.

    Returns:
        The patched class.

    """

    def make(name: str) -> NonCallableMagicMock:
        product = NonCallableMagicMock(spec_set=["name", "to_json"])
        product.name = name
        product.to_json.return_value = {"name": name, "parents": []}
        return product

    cls = mocker.patch("workarea.utils.Product", autospec=True)
    cls.from_xml_file.side_effect = lambda path: make(Path(path).parent.name)
    cls.from_json_file.side_effect = lambda path: make("json")
    cls.merge.side_effect = lambda first, _second: first
    return cls
