.PHONY: test lint format check

test:
	python -m pytest tests/ -v

lint:
	python -m ruff check src/ tests/

format:
	python -m black src/ tests/
	python -m ruff check --fix src/ tests/

check: lint test