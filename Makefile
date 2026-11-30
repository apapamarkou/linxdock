.PHONY: test lint format check run

test:
	python -m pytest tests/ -v

lint:
	python -m ruff check src/ tests/

format:
	python -m black src/ tests/
	python -m ruff check --fix src/ tests/

check: lint test

run:
	python -m src.linxdock.main