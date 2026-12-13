"""Root pytest configuration: loads the shared test plugins.

- ``kbot_testing.plugin``: parent-product guard, unit/integration split, strict test checks,
  side-effect isolation, ``import_isolated`` (see kbot AGENTS.md -> Testing & QA).
- ``pytester``: runs pytest in-process for the self-tests of ``kbot_testing``.
"""

pytest_plugins = ("kbot_testing.plugin", "pytester")
