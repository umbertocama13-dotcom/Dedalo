# Dedalo backend for the server install (docker-compose.yml at the repository root).
# Build context: the repository root.
FROM python:3.12-slim

# No .pyc files in the image, log lines written immediately (docker logs).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    # The embedding model is downloaded here on first start and kept in a volume.
    HF_HOME=/models/huggingface

WORKDIR /app/backend

# requirements.txt pins torch==2.14.0+cpu, which exists only in the PyTorch CPU index:
# the CPU build avoids several GB of CUDA libraries that a server without GPU never uses.
COPY backend/requirements.txt .
RUN pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt

COPY backend/ .

# An unprivileged user: a bug in the app cannot write outside its own folders.
RUN useradd --create-home --uid 1000 dedalo && mkdir -p /models && chown dedalo /models
USER dedalo

EXPOSE 8000

# Brings the database to the latest schema (adopting a v2 one), then starts the API.
# migrate.py exits with an error on a database it cannot handle: the API is not started.
CMD ["sh", "-c", "python migrate.py && python run.py"]
