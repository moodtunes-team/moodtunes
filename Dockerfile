# One image for all MoodTunes Python services (gateway, mood, playlist, worker).
# docker-compose.yml chooses which service each container runs.
FROM python:3.11-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1

# CPU-only PyTorch keeps the image much smaller (no GPU needed for our model)
COPY requirements.txt .
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY static ./static
