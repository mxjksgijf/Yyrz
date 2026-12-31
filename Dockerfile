FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN if [ -f /app/start.sh ]; then \
        sed -i 's/\r$//' /app/start.sh && chmod +x /app/start.sh; \
    else \
        printf '#!/bin/sh\nset -e\ncd /app\nexec python "${BOT_ENTRY:-main.py}"\n' > /app/start.sh && chmod +x /app/start.sh; \
    fi

CMD ["/app/start.sh"]
