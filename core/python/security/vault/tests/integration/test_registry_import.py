"""Integration test for security.vault.registry: imports the registry in a fresh interpreter."""

import os
import subprocess
import sys


def test_importing_the_registry_loads_no_cloud_credentials():
    code = (
        "import sys, security.vault.registry; "
        "print(sorted(m for m in sys.modules if m.startswith(('credentials.', 'backend.factory'))))"
    )
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True, env=env)

    assert result.stdout.strip() == "[]"
