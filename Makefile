.PHONY: archive run test lint format check install uninstall wipe release packages package test-packages test-package

ICONS_DIR := $(HOME)/.local/share/icons/hicolor/scalable/apps
APPS_DIR  := $(HOME)/.local/share/applications
SRC_ICON      := src/linxdock/icons/linxdock.svg
SRC_PREF_ICON := src/linxdock/icons/linxdock-preferences.svg
DESKTOP       := $(APPS_DIR)/linxdock.desktop
PREF_DESKTOP  := $(APPS_DIR)/linxdock-preferences.desktop

run:
	PYTHONPATH=src python3 -m linxdock.main

install:
	bash install

uninstall:
	bash uninstall

wipe:
	bash uninstall --wipe

test:
	python3 -m pytest tests/ -v

lint:
	python3 -m ruff check src/ tests/
	python3 -m black --check src/ tests/

format:
	python3 -m black src/ tests/
	python3 -m ruff check --fix src/ tests/

check: lint test

release:
	bash packaging/scripts/release.sh

packages:
	bash packaging/scripts/packages.sh

package:
	bash packaging/scripts/packages.sh --interactive

test-packages:
	bash packaging/scripts/test-packages.sh

test-package:
	bash packaging/scripts/test-packages.sh --interactive

archive:
	tar --exclude="*.pyc" --exclude="__pycache__" --exclude=".git" --exclude="linxdock.tar.gz" -czf linxdock.tar.gz -C .. $(notdir $(CURDIR))
