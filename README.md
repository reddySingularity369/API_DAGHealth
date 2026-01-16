# API_DAGHealth
Python API that takes a JSON file with system relationships that translates into a DAG.

## Features
- JSON-based DAG configuration
- DAG validation (cycle detection)
- BFS traversal (levels from root nodes)
- Async health checks (parallel per BFS level)
- Dependency-aware failure propagation
- JSON & HTML table outputs
- DAG visualization with failed nodes in red

## Run Locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload