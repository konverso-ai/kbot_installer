"""Tests for interactivity.http_prompter."""

import pytest

from interactivity.http_prompter import HttpPrompter
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("config", "kwargs", "expected"),
    [
        pytest.param({}, {}, {"http_interface": "*", "http_port": None, "https_port": None}, id="empty"),
        pytest.param(
            {"http_interface": "lo", "http_port": "80", "https_port": "443"},
            {},
            {"http_interface": "lo", "http_port": "80", "https_port": "443"},
            id="from-config",
        ),
        pytest.param(
            {"http_interface": "lo", "http_port": "80", "https_port": "443"},
            {"http_interface": "eth", "http_port": "81", "https_port": "444"},
            {"http_interface": "eth", "http_port": "81", "https_port": "444"},
            id="arguments-win",
        ),
    ],
)
def test_prompthttpports_valid_basic_returns_values(http_prompter, config, kwargs, expected) -> None:
    assert compare("eq", http_prompter.prompt_http_ports(config, basic_installation=True, **kwargs), expected)


def test_prompthttpports_valid_basic_does_not_ask(http_prompter) -> None:
    http_prompter.prompt_http_ports({}, basic_installation=True)
    http_prompter.ask_yn.assert_not_called()


@pytest.mark.parametrize(
    ("answers", "ports", "expected"),
    [
        pytest.param(
            [True, True],
            ["8080", "8443"],
            {"http_interface": "localhost", "http_port": "8080", "https_port": "8443"},
            id="http-and-https",
        ),
        pytest.param(
            [False],
            ["8443"],
            {"http_interface": "localhost", "http_port": None, "https_port": "8443"},
            id="https-only",
        ),
        pytest.param(
            [True, False],
            ["8080"],
            {"http_interface": "localhost", "http_port": "8080", "https_port": None},
            id="http-only",
        ),
    ],
)
def test_prompthttpports_valid_advanced_returns_choices(http_prompter, answers, ports, expected) -> None:
    http_prompter.ask_input.return_value = "localhost"
    http_prompter.ask_yn.side_effect = answers
    http_prompter.ask_port.side_effect = ports
    assert compare("eq", http_prompter.prompt_http_ports({}, basic_installation=False), expected)


def test_prompthttpports_valid_advanced_asks_the_interface(http_prompter) -> None:
    http_prompter.ask_yn.return_value = False
    http_prompter.ask_port.return_value = "8443"
    http_prompter.prompt_http_ports({}, basic_installation=False)
    http_prompter.ask_input.assert_called_once_with(
        "Specify the network interface which web server should listen on [*]: ", "*"
    )


@pytest.mark.parametrize(
    ("config", "default"),
    [pytest.param({"http_port": "80"}, "yes", id="configured"), pytest.param({}, "no", id="not-configured")],
)
def test_prompthttpports_valid_advanced_http_question_default(http_prompter, config, default) -> None:
    http_prompter.ask_yn.return_value = False
    http_prompter.ask_port.return_value = "8443"
    http_prompter.prompt_http_ports(config, basic_installation=False)
    http_prompter.ask_yn.assert_any_call(f"Are you going to use HTTP port? [{default}]: ", default)


def test_prompthttpports_valid_advanced_proposes_default_ports(http_prompter) -> None:
    http_prompter.ask_yn.return_value = True
    http_prompter.ask_port.side_effect = ["8080", "8443"]
    http_prompter.prompt_http_ports({}, basic_installation=False)
    http_prompter.ask_port.assert_any_call(
        "Enter HTTPS port number for web server in range 1024..65535",
        "8443",
        "https",
        http_port="8080",
        https_port=None,
    )


def test_prompthttpports_valid_advanced_proposes_configured_port(http_prompter) -> None:
    http_prompter.ask_yn.return_value = True
    http_prompter.ask_port.side_effect = ["8081", "8443"]
    http_prompter.prompt_http_ports({"http_port": "8081"}, basic_installation=False)
    http_prompter.ask_port.assert_any_call(
        "Enter HTTP port number for web server in range 1024..65535",
        "8081",
        "http",
        http_port="8081",
        https_port=None,
    )


@pytest.mark.parametrize(
    ("kwargs", "config", "expected"),
    [
        pytest.param({"hostname": "a"}, {}, "a", id="argument"),
        pytest.param({}, {"hostname": "  h  "}, "h", id="config-stripped"),
        pytest.param({"hostname": "a"}, {"hostname": "h"}, "a", id="argument-wins"),
    ],
)
def test_prompthostname_valid_known_hostname_is_not_asked(http_prompter, kwargs, config, expected) -> None:
    http_prompter.ask_input.return_value = "url"
    assert compare("eq", http_prompter.prompt_hostname(config, **kwargs)["hostname"], expected)


def test_prompthostname_valid_unknown_hostname_is_asked(http_prompter) -> None:
    http_prompter.ask_input.side_effect = ["asked.example", "url"]
    assert compare("eq", http_prompter.prompt_hostname({})["hostname"], "asked.example")


def test_prompthostname_valid_unknown_hostname_asks_the_question(http_prompter) -> None:
    http_prompter.ask_input.side_effect = ["asked.example", "url"]
    http_prompter.prompt_hostname({})
    http_prompter.ask_input.assert_any_call("Specify the current host name: ")


@pytest.mark.parametrize(
    ("config", "https_port", "default"),
    [
        pytest.param({}, None, "http://h", id="http-scheme"),
        pytest.param({}, "8443", "https://h", id="https-scheme"),
        pytest.param({"kbot_external_root_url": "https://server.domain.com"}, None, "http://h", id="placeholder-url"),
        pytest.param({"kbot_external_root_url": "https://x.org"}, None, "https://x.org", id="configured-url"),
    ],
)
def test_prompthostname_valid_url_question_default(http_prompter, config, https_port, default) -> None:
    http_prompter.ask_input.return_value = "url"
    http_prompter.prompt_hostname(config, hostname="h", https_port=https_port)
    http_prompter.ask_input.assert_called_once_with(f"Specify the external URL of UI [{default}]: ", default)


@pytest.mark.parametrize(
    ("answer", "config", "expected"),
    [
        pytest.param("https://typed", {}, "https://typed", id="typed"),
        pytest.param("", {"kbot_external_root_url": "https://x.org"}, "https://x.org", id="empty-keeps-configured"),
        pytest.param("", {}, "http://h", id="empty-uses-default"),
    ],
)
def test_prompthostname_valid_returns_external_url(http_prompter, answer, config, expected) -> None:
    http_prompter.ask_input.return_value = answer
    assert compare("eq", http_prompter.prompt_hostname(config, hostname="h")["kbot_external_root_url"], expected)
