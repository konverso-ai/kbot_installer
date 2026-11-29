# Makefile for kbot-installer project
# Uses uv for Python package management and execution

.PHONY: help install install-dev lint lint-fix format check test test-cov tox clean uv-lock-requirements

# Default target - Show help with all available targets and their descriptions
help:
	@echo "Available targets:"
	@echo ""
	@echo "  check        - Run formatter then linter to check for issues"
	@echo "  clean        - Remove all Python cache files and temporary directories"
	@echo "  format       - Format code according to style guidelines"
	@echo "  install      - Install only production dependencies"
	@echo "  install-dev  - Install all dependencies including development tools"
	@echo "  lint         - Run code linter to check for issues (no fixes)"
	@echo "  lint-fix     - Run code linter and automatically fix issues"
	@echo "  requirements.txt - Regenerate requirements.txt from pyproject.toml/uv.lock (alias: uv-lock-requirements)"
	@echo "  test         - Run all tests using pytest"
	@echo "  test-cov     - Run tests with coverage report (HTML and terminal output)"
	@echo "  tox          - Run the full tox matrix (py310/py312: deps/lint/typecheck/test)"
	@echo ""
	@echo "Usage examples:"
	@echo "  make test                    # Run all tests"
	@echo "  make test PKG=provider       # Run tests for provider package only"
	@echo "  make test PKG=auth           # Run tests for auth package only"
	@echo "  make test PKG=auth/http_auth  # Run tests for specific subpackage"
	@echo "  make test-cov PKG=provider   # Run provider tests with coverage"
	@echo "  make test-cov PKG=auth       # Run auth tests with coverage"
	@echo ""
	@echo "Available packages:"
	@echo "  - provider (main package)"
	@echo "  - auth (includes http_auth subpackage)"
	@echo "  - utils/factory (dynamic factory helpers; use: make test PKG=utils/factory)"
	@echo "  - versioner"
	@echo "  - http_client"
	@echo "  - url_manager"

# Install production dependencies
install:
	uv sync

# Install all dependencies (production + lint + test)
install-dev:
	uv sync --all-packages --all-groups --all-extras

# Direct dependencies live in pyproject.toml; uv.lock pins them with their transitive dependencies.
# Rebuilt when pyproject.toml or uv.lock changes. Refresh every pin: rm uv.lock && make requirements.txt
requirements.txt: pyproject.toml uv.lock
	uv lock
	uv export --format requirements-txt --no-dev --no-emit-project --frozen -o requirements.txt

uv.lock:
	uv lock

uv-lock-requirements: requirements.txt

# Run ruff linter (check only, no fixes)
lint:
	uv run ruff check .
	uv run pylint core/python

# Run ruff linter with automatic fixes
lint-fix:
	uv run ruff check --fix .

# Run ruff formatter
format:
	uv run ruff format .

# Run formatter then linter (correct order: format first, then check)
check: format lint

# Bytecode (incl. pytest's assertion-rewritten test modules) is cached under /tmp instead of
# __pycache__ dirs in the tree. Do not use `python -B`: it disables the cache and forces every
# module (tests + .venv) to be recompiled at each collection.
export PYTHONPYCACHEPREFIX := /tmp/.pycache

# Run tests with pytest
# Usage: make test [PKG=package_name]
test:
ifdef PKG
	@echo "Running tests for package: $(PKG)"
	@if [ -d "$(PKG)" ]; then \
		uv run python -m pytest $(PKG)/ -v; \
	else \
		echo "Package $(PKG) not found!"; \
		exit 1; \
	fi
else
	@echo "Running all tests"
	uv run python -m pytest -v
endif


# Run tests with coverage report
# Usage: make test-cov [PKG=package_name]
test-cov:
ifdef PKG
	@echo "Running tests with coverage for package: $(PKG)"
	@if [ -d "$(PKG)" ]; then \
		uv run python -m pytest $(PKG)/ --cov=$(PKG) --cov-report=html --cov-report=term; \
	else \
		echo "Package $(PKG) not found!"; \
		exit 1; \
	fi
else
	@echo "Running all tests with coverage"
	uv run python -m pytest --cov=. --cov-report=html --cov-report=term
endif


# Run the full tox matrix (py310/py312, each with deps/lint/typecheck/test)
tox:
	uvx tox

# Clean Python cache files
clean:
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
	find . -name "*.pyo" -delete 2>/dev/null || true
	find . -name ".pytest_cache" -type d -exec rm -rf {} + 2>/dev/null || true
	find . -name ".coverage" -delete 2>/dev/null || true
	find . -name "htmlcov" -type d -exec rm -rf {} + 2>/dev/null || true
	find . -name ".ruff_cache" -type d -exec rm -rf {} + 2>/dev/null || true
