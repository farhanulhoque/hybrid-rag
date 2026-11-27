# Convenience targets (macOS/Linux/WSL). On Windows, run the `rag ...` commands directly.
.PHONY: install install-all test demo doctor serve qdrant scifact eval-scifact eval-sample clean

install:
	pip install -e ".[dev]"

install-all:
	pip install -e ".[all]"

test:
	pytest

demo:
	rag demo

doctor:
	rag doctor

serve:
	rag serve --reload

qdrant:
	docker compose up -d qdrant

scifact:
	rag data beir scifact

eval-scifact: scifact
	rag eval experiments/scifact_ladder.yaml

eval-sample:
	rag eval experiments/sample_ladder.yaml

clean:
	rm -rf data/indexes data/qdrant data/cache results .pytest_cache
