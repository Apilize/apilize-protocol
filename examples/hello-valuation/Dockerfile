# Hello-valuation: minimal Apilize Protocol v1 model built on the SDK.
#
# Adapted from sdk/python/Dockerfile.template.

FROM python:3.12-slim

# CRITICAL: line-buffered STDOUT is required by the session-mode transport.
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Install the SDK from the repo (CI builds in repo context) then the model itself.
COPY sdk/python /tmp/sdk
RUN pip install --no-cache-dir /tmp/sdk && rm -rf /tmp/sdk

COPY examples/hello-valuation/pyproject.toml ./
COPY examples/hello-valuation/model/ ./model/
COPY examples/hello-valuation/data/ ./data/

RUN pip install --no-cache-dir -e .

ENTRYPOINT ["python", "-m", "model"]
