install:
	uv sync --group dev

run:
	uv run mcusb

test:
	uv run pytest tests/ -v

lint:
	uv run ruff check src/mcusb/

fix:
	uv run ruff check --fix src/mcusb/

.PHONY: install run test lint fix
