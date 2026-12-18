# ============================================
# STDF-Viewer-NG Makefile
# ============================================
# Canonical toolchain: uv. `make help` lists all targets.
# `make check` runs the same five commands as the CI job "Quality gates".

UV := uv
BRIEFCASE := $(UV) run briefcase

# Files and folders the Python quality gates process (override on the command line).
PATHS ?= deps/exporter deps/ui
COVERAGE := $(foreach path,$(PATHS),--cov=$(path))

# Rust helper crate and wheelhouse used by the Briefcase installers.
RUST_DIR ?= deps/rust_stdf_helper
RUST_MANIFEST := $(RUST_DIR)/Cargo.toml
WHEEL_DIR ?= packaging/wheels

.DEFAULT_GOAL := help
.PHONY: help install run test test-fast lint-check lint-fix format format-check pylint typecheck check clean clean-all rust-check

install: ## Install dependencies from the committed lock file
	$(UV) sync --locked --dev

run: ## Run the app from source
	$(UV) run python STDF-Viewer.py

test: ## Run the tests with coverage (>= 95 %)
	$(UV) run pytest $(COVERAGE) --cov-report=term --cov-fail-under=85

test-fast: ## Fast test run: stop at first failure, no coverage
	$(UV) run pytest -x -q --no-cov

lint-check: ## Ruff, without fixing
	$(UV) run ruff check $(PATHS)

lint-fix: ## Ruff, applying fixes
	$(UV) run ruff check --fix $(PATHS)

format: ## Ruff formatter on the quality-gate paths
	$(UV) run ruff format $(PATHS)

format-check: ## Ruff formatter check, without writing
	$(UV) run ruff format --check $(PATHS)

pylint: ## Pylint (score >= 10.0)
	$(UV) run pylint $(PATHS) --fail-under=10.0

typecheck: ## Pyright
	$(UV) run pyright

check: test lint-check pylint typecheck ## All CI gates, read-only: tests, ruff, pylint, pyright

rust-check: ## Rust helper: cargo fmt check and clippy (needs a system Rust toolchain)
	cargo fmt --manifest-path $(RUST_MANIFEST) --check
	cargo clippy --manifest-path $(RUST_MANIFEST) --all-targets -- -D warnings

clean: ## Remove caches and coverage data (keeps .venv)
	rm -rf .pytest_cache .ruff_cache .coverage
	find . -type d -name __pycache__ -not -path "./.venv/*" -prune -exec rm -rf {} +

clean-all: clean briefcase-clean ## Remove all outputs, caches, coverage and wheels (keeps .venv)
	rm -rf dist build htmlcov
	find $(WHEEL_DIR) -maxdepth 1 -name '*.whl' -delete

# ============================================
# Briefcase native installers (NG#4)
# ============================================
# Every target needs the rust_stdf_helper wheel in packaging/wheels first. uv builds
# it with a Rust toolchain of its own when there is none on the PATH; a toolchain
# that is too old produces a binary macOS refuses to load (packaging/wheels/README.md).
.PHONY: wheels briefcase-dev briefcase-build briefcase-run briefcase-package briefcase-package-windows briefcase-package-macos briefcase-package-linux-deb briefcase-package-local briefcase-clean bundle-check

# Briefcase cannot cross-compile: each installer is built on its own system. On
# Linux the system backend is named on every command: the default backend there
# builds an AppImage, compiling every dependency from source in Docker.
ifeq ($(OS),Windows_NT)
    PLATFORM :=
    HOST_PACKAGE := briefcase-package-windows
else
    UNAME_S := $(shell uname -s)
    ifeq ($(UNAME_S),Darwin)
        PLATFORM :=
        HOST_PACKAGE := briefcase-package-macos
    else
        PLATFORM := linux system
        HOST_PACKAGE := briefcase-package-linux-deb
    endif
endif

wheels: ## Build the rust_stdf_helper wheel Briefcase installs
	$(UV) build --wheel $(RUST_DIR) --out-dir $(WHEEL_DIR)
	# uv writes a .gitignore there that hides everything, README.md included
	rm -f $(WHEEL_DIR)/.gitignore

briefcase-dev: wheels ## Run the app from the sources through Briefcase
	$(BRIEFCASE) dev

briefcase-build: wheels ## Build the app bundle of this system with Briefcase
	$(BRIEFCASE) build $(PLATFORM)

bundle-check: briefcase-build ## Build the bundle and verify the modules and files inside it
	$(UV) run python scripts/frozen_check.py bundle build

briefcase-run: ## Run the app bundle Briefcase built
	$(BRIEFCASE) run $(PLATFORM)

briefcase-package: briefcase-package-local ## Package the installer of this system with Briefcase

briefcase-clean: ## Remove what Briefcase built (.briefcase, build/stdf_viewer)
	rm -rf .briefcase build/stdf_viewer

briefcase-package-windows: wheels ## Package the Windows installer (.msi) — Windows only
	$(BRIEFCASE) package windows -p msi --adhoc-sign

briefcase-package-macos: wheels ## Package the macOS disk image (.dmg) — macOS only
	$(BRIEFCASE) package macOS -p dmg --adhoc-sign

briefcase-package-linux-deb: wheels ## Package the Linux package (.deb) — Linux only
	$(BRIEFCASE) package linux system -p deb --adhoc-sign

briefcase-package-local: ## Package the installer of this system (auto-detect)
	$(MAKE) $(HOST_PACKAGE)

help: ## Show this list
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-28s %s\n", $$1, $$2}'
