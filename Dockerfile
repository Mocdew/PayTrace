# PayTrace demo image. Works on Hugging Face Spaces (port 7860), Render, Fly.io or any Docker host ($PORT).
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

# Hugging Face Spaces run the container as user 1000; the app needs to write case history to data/.
RUN useradd -m -u 1000 app && mkdir -p /home/app/paytrace && chown app:app /home/app/paytrace
WORKDIR /home/app/paytrace

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY --chown=app:app . .
USER app

# The simulated world is built the same way every time (fixed seed), so it's baked into the image.
RUN python scripts/build_world.py > /dev/null

EXPOSE 7860
CMD ["sh", "-c", "python scripts/serve.py --host 0.0.0.0 --port ${PORT:-7860}"]
