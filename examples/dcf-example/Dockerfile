# Reference DCF model — built on the apilize-protocol Python SDK.
#
# Build context: repository root. The SDK lives at sdk/python/ and the model
# at examples/dcf-example/. Both are bundled into a single container image.

FROM python:3.12-slim

# CRITICAL: line-buffered STDOUT is required by the session-mode transport.
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Install the SDK from local source first (cacheable layer if SDK doesn't change).
COPY sdk/python /tmp/sdk
RUN pip install --no-cache-dir /tmp/sdk && rm -rf /tmp/sdk

# Then install the model — its pyproject.toml declares apilize-protocol as
# a dep already satisfied by the previous step, plus openpyxl for xlsx export.
COPY examples/dcf-example/pyproject.toml ./
RUN pip install --no-cache-dir "openpyxl>=3.1"

# Copy source and declarative metadata.
COPY examples/dcf-example/model/ ./model/
COPY examples/dcf-example/data/ ./data/

# Protocol containers speak STDIN/STDOUT JSON; the entry point reads
# messages and dispatches them via the SDK's session loop.
ENTRYPOINT ["python", "-m", "model"]
