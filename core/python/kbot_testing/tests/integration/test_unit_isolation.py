"""Integration test for kbot_testing.plugin: tests under tests/integration/ keep real I/O."""

from utils.utils_for_unit_tests import compare


def test_kbot_testing_isolation_valid_allows_network_in_integration_tests(strict_project) -> None:
    strict_project.makefile(
        ".py",
        **{
            "pkg/tests/integration/test_flow": """
                import socket

                from utils.utils_for_unit_tests import compare

                def test_getaddrinfo_valid_resolves_localhost():
                    assert compare("ne", socket.getaddrinfo("localhost", None), [])
            """
        },
    )

    result = strict_project.runpytest("-m", "integration")

    assert compare("eq", result.parseoutcomes().get("passed"), 1)
