.PHONY: install all data build analyze test lint clean

install:
	pip install -e ".[dev]"

all:        ## full pipeline: download -> warehouse -> analysis -> figures -> dashboard
	python -m footsize all --transfermarkt

data:
	python -m footsize download

build:
	python -m footsize build

analyze:
	python -m footsize analyze

test:
	pytest -q

lint:
	ruff check src tests

clean:
	rm -f data/processed/warehouse.duckdb
