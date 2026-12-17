FROM python:3.12-slim

ARG HOST_UID=1000
ARG HOST_GID=1000

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN groupadd -g ${HOST_GID} -o appgroup \
    && useradd -m -u ${HOST_UID} -g ${HOST_GID} -o -s /bin/bash appuser

COPY pyproject.toml ./

# Instala dependencias em camada separada para rebuilds rapidos da API
RUN pip install --upgrade pip setuptools wheel \
    && python -c "import tomllib, subprocess, sys; d = tomllib.load(open('pyproject.toml', 'rb'))['project']; pkgs = d['dependencies'] + d.get('optional-dependencies', {}).get('dev', []); subprocess.check_call([sys.executable, '-m', 'pip', 'install', *pkgs])"

COPY src ./src
COPY tests ./tests

RUN pip install --no-deps --no-build-isolation . \
    && mkdir -p /app/data/curated \
    && chown -R appuser:appgroup /app

USER appuser

EXPOSE 8000

CMD ["uvicorn", "tm_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
