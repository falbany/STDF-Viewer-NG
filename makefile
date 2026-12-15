# ============================================
# STDF-Viewer-NG Makefile
# ============================================
# Canonical toolchain: uv. `make help` lists all targets.
# `make check` runs the same five commands as the CI job "Quality gates".

UV := uv
BRIEFCASE := $(UV) run briefcase

.DEFAULT_GOAL := help
.PHONY: help install run test lint-check pylint typecheck check clean

install: ## Install dependencies from the committed lock file
	$(UV) sync --locked --dev

run: ## Run the app from source
	$(UV) run python STDF-Viewer.py

test: ## Run the tests with coverage (>= 95 %)
	$(UV) run pytest --cov=deps/exporter --cov-report=term --cov-fail-under=95

lint-check: ## Ruff, without fixing
	$(UV) run ruff check deps/exporter

pylint: ## Pylint (score >= 10.0)
	$(UV) run pylint deps/exporter --fail-under=10.0

typecheck: ## Pyright
	$(UV) run pyright

check: ## All CI gates, read-only: tests, ruff, pylint, pyright
	$(UV) run pytest --cov=deps/exporter --cov-report=term --cov-fail-under=95
	$(UV) run ruff check deps/exporter
	$(UV) run pylint deps/exporter --fail-under=10.0
	$(UV) run pyright

clean: ## Remove caches and coverage data (keeps .venv)
	rm -rf .pytest_cache .ruff_cache .coverage
	find . -type d -name __pycache__ -not -path "./.venv/*" -prune -exec rm -rf {} +

# ============================================
# Briefcase native installers (NG#4)
# ============================================
# Every target needs the rust_stdf_helper wheel in packaging/wheels first. uv builds
# it with a Rust toolchain of its own when there is none on the PATH; a toolchain
# that is too old produces a binary macOS refuses to load (packaging/wheels/README.md).
.PHONY: wheels briefcase-dev briefcase-build briefcase-run briefcase-package briefcase-package-windows briefcase-package-macos briefcase-package-linux-deb briefcase-package-local briefcase-clean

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
	$(UV) build --wheel deps/rust_stdf_helper --out-dir packaging/wheels
	# uv writes a .gitignore there that hides everything, README.md included
	rm -f packaging/wheels/.gitignore

briefcase-dev: wheels ## Run the app from the sources through Briefcase
	$(BRIEFCASE) dev

briefcase-build: wheels ## Build the app bundle of this system with Briefcase
	$(BRIEFCASE) build $(PLATFORM)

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
