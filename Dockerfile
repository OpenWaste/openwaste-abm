FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=7860

WORKDIR /app

# Mesa-Geo / rasterio needs libexpat.so.1.
RUN apt-get update && \
    apt-get install -y --no-install-recommends libexpat1 && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-deckgl.txt ./

RUN python -m pip install --upgrade pip && \
    python -m pip install --no-cache-dir -r requirements-deckgl.txt

# Run as a non-root user and provide writable cache/config directories.
RUN useradd -m -u 1000 user && \
    mkdir -p \
        /home/user/.cache/solara \
        /home/user/.config/matplotlib \
        /home/user/.ipython && \
    chown -R user:user /home/user

ENV HOME=/home/user \
    XDG_CACHE_HOME=/home/user/.cache \
    MPLCONFIGDIR=/home/user/.config/matplotlib \
    IPYTHONDIR=/home/user/.ipython \
    SOLARA_PROXY_CACHE_DIR=/home/user/.cache/solara \
    UVICORN_PROXY_HEADERS=1 \
    FORWARDED_ALLOW_IPS="*"

COPY --chown=user:user . /app

USER user

EXPOSE 7860

CMD ["solara", "run", "app_deckgl.py", "--host=0.0.0.0", "--port=7860"]
