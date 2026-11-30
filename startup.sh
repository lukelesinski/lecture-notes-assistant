#!/bin/sh
set -eu
# One process preserves the prototype's in-process Speech concurrency limit.
exec python -m uvicorn main:app --host 0.0.0.0 --port 8000 --workers 1
