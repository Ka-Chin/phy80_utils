.PHONY: check debug lint run test

default: run

check: lint test

debug:
	@uv run ./testbot.py -d

design:
	@uv run pyside6-designer modbot/modbot.ui
	@uv run pyside6-uic modbot/modbot.ui -o modbot/ui_main.py

lint:
	@basedpyright .

run:
	@uv run python -m modbot.main2

test:
	@uv run pytest test/*.py
