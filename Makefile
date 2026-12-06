export PYTHONPATH := src:tests

run:  ## 100k simulated calls + sample audit + dashboard -> out/report.html (about 15s)
	python -m auditor.bench --n 100000 --out out
	python -m auditor.cli data/sample/calls.jsonl --db out/sample.db > out/sample_results.jsonl

test:
	python -m unittest discover -s tests -v

docker:
	docker build -t yubi-audit . && docker run --rm -v "$$PWD/out:/app/out" yubi-audit
