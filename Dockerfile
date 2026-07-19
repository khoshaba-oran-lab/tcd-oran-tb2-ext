FROM python:3.12-slim AS runtime-base

LABEL org.opencontainers.image.title="tcd-oran-tb2-ext" \
      org.opencontainers.image.description="Runnable Python service images for the safe Tb2-ext v0.1.1 reference flow" \
      org.opencontainers.image.source="https://github.com/okhoshaba/tcd-oran-tb2-ext" \
      org.opencontainers.image.version="0.1.1" \
      org.opencontainers.image.licenses="GPL-3.0-or-later"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

RUN addgroup --system tb2ext && \
    adduser --system --ingroup tb2ext --home /nonexistent --no-create-home tb2ext

COPY tb2_ext ./tb2_ext

USER tb2ext

FROM runtime-base AS telemetry-generator
LABEL org.opencontainers.image.title="tb2-ext telemetry-generator"
ENTRYPOINT ["python", "-m", "tb2_ext.services.telemetry_generator"]

FROM runtime-base AS controller
LABEL org.opencontainers.image.title="tb2-ext controller"
EXPOSE 8080
ENTRYPOINT ["python", "-m", "tb2_ext.services.controller"]

FROM runtime-base AS result-collector
LABEL org.opencontainers.image.title="tb2-ext result-collector"
EXPOSE 8081
ENTRYPOINT ["python", "-m", "tb2_ext.services.result_collector"]
