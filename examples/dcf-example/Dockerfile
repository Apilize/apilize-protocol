FROM python:3.12-slim

WORKDIR /app

# Install runtime dependencies first (cacheable layer).
COPY pyproject.toml ./
RUN pip install --no-cache-dir "PyYAML>=6.0" "jsonschema>=4.20" "openpyxl>=3.1"

# Copy source and declarative metadata.
COPY model/ ./model/
COPY data/ ./data/

# Protocol containers speak STDIN/STDOUT JSON; the entry point reads exactly
# one message per invocation. Use `docker run --rm -i` and pipe JSON to it.
ENTRYPOINT ["python", "-m", "model"]
