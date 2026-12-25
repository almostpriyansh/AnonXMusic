FROM python:3.13-slim

WORKDIR /app

RUN apt-get update -y \
    && apt-get install -y --no-install-recommends \
        ffmpeg curl unzip aria2 fonts-noto-core fonts-noto-extra \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* \
    && curl -fsSL https://deno.land/install.sh | sh

ENV DENO_INSTALL="/root/.deno"
ENV PATH="${DENO_INSTALL}/bin:${PATH}"

RUN curl -Ls https://astral.sh/uv/install.sh | sh
ENV PATH="/root/.local/bin:${PATH}"

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY . .

RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/cache /app/downloads /app/anony/cookies \
    && cp -a /root/.deno /home/appuser/.deno \
    && cp -a /root/.local /home/appuser/.local \
    && chown -R appuser:appuser /app /home/appuser

ENV DENO_INSTALL="/home/appuser/.deno"
ENV PATH="/home/appuser/.local/bin:/home/appuser/.deno/bin:${PATH}"
ENV HOME="/home/appuser"

USER appuser

HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD python3 -c "import os,sys; sys.exit(0 if any(b'anony' in open(f'/proc/{pid}/cmdline','rb').read() for pid in os.listdir('/proc') if pid.isdigit()) else 1)"

CMD ["bash", "start"]
