FROM python:3.12.7-slim
WORKDIR /app
COPY . .
ENV PYTHONPATH=src PYTHONUNBUFFERED=1
CMD ["sh", "-c", "python -m auditor.bench --n 100000 --out out && python -m auditor.cli data/sample/calls.jsonl --db out/sample.db > out/sample_results.jsonl"]
