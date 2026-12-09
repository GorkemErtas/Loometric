# syntax=docker/dockerfile:1
FROM node:24.11.1-bookworm-slim@sha256:48abc13a19400ca3985071e287bd405a1d99306770eb81d61202fb6b65cf0b57 AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY frontend/ ./
COPY examples/planning/ /build/examples/planning/
COPY examples/scheduling/ /build/examples/scheduling/
COPY examples/scenarios/ /build/examples/scenarios/
RUN npm run build

FROM python:3.13.14-slim-bookworm@sha256:67a1e1f215ccda113cfc024e8639049257e88f273898f595b61476d128d387e8 AS dependencies
COPY requirements/runtime-linux.txt /requirements.txt
RUN pip install --no-cache-dir --no-compile --only-binary=:all: --target /opt/python -r /requirements.txt
# Dependency self-tests are not needed for serving. Keep all runtime modules and metadata.
RUN python -c "from pathlib import Path; import shutil; [shutil.rmtree(p) for p in sorted(Path('/opt/python').rglob('tests'), reverse=True) if p.is_dir()]"

FROM python:3.13.14-slim-bookworm@sha256:67a1e1f215ccda113cfc024e8639049257e88f273898f595b61476d128d387e8 AS runtime
ENV PYTHONPATH=/app/src \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    NUMEXPR_NUM_THREADS=1 \
    MALLOC_ARENA_MAX=2 \
    PORT=8000 \
    LOOMETRIC_MODEL_PROFILE=serving
WORKDIR /app
COPY --from=dependencies /opt/python /usr/local/lib/python3.13/site-packages
COPY src/ /app/src/
COPY configs/ /app/configs/
COPY data/processed/experimental_ml/v1/manifest.json data/processed/experimental_ml/v1/metadata.json /app/data/processed/experimental_ml/v1/
COPY data/processed/experimental_ml/v2/ /app/data/processed/experimental_ml/v2/
COPY data/processed/experimental_ml/v3/ /app/data/processed/experimental_ml/v3/
COPY --from=frontend /build/frontend/dist/ /app/frontend/dist/
# Read-only bytecode avoids recompiling sklearn/pandas in each isolated cold worker.
RUN python -m compileall -q /usr/local/lib/python3.13/site-packages /app/src
# Read-only parity for History Boost and RF Physics; metadata retains archived comparisons.
RUN python -m loometric.runtime.verify --automatic
USER 10001:10001
EXPOSE 8000
STOPSIGNAL SIGTERM
CMD ["python", "-m", "loometric.runtime"]

# Full research image remains available locally; no historical model or evidence is deleted.
FROM runtime AS full
COPY data/processed/experimental_ml/v1/random_forest.joblib data/processed/experimental_ml/v1/histogram_gradient_boosting.joblib data/processed/experimental_ml/v1/grouped_mean.json /app/data/processed/experimental_ml/v1/
ENV LOOMETRIC_MODEL_PROFILE=full
RUN python -m loometric.runtime.verify

# Optional Linux regression target. Test dependencies and examples never enter production.
FROM full AS regression
USER 0
COPY requirements/test-linux.txt /test-requirements.txt
RUN pip install --no-cache-dir --no-compile --no-deps -r /test-requirements.txt
COPY pyproject.toml README.md /app/
COPY tests/ /app/tests/
COPY examples/ /app/examples/
RUN mkdir /app/.tmp && chown 10001:10001 /app/.tmp
USER 10001:10001
CMD ["python", "-m", "pytest", "tests/api", "tests/runtime", "tests/experimental_ml", "-q", "-p", "no:cacheprovider"]

FROM runtime AS production
