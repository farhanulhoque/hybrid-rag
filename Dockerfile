FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

# Dependencies first so the layer is cached across source edits.
COPY pyproject.toml README.md ./
COPY src ./src
# Set INSTALL_EXTRAS="[rerank]" to bake the cross-encoder (adds PyTorch, ~2 GB) into the image.
ARG INSTALL_EXTRAS=""
RUN pip install ".${INSTALL_EXTRAS}"

COPY experiments ./experiments
COPY data/sample ./data/sample

RUN useradd --create-home app && mkdir -p /app/data /app/results && chown -R app /app
USER app

EXPOSE 8100
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8100/health').status==200 else 1)"
CMD ["uvicorn", "hybridrag.api.app:app", "--host", "0.0.0.0", "--port", "8100"]
