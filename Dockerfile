FROM python:3.12-slim

LABEL maintainer="pentafive"
LABEL description="WSPRnet to Home Assistant MQTT Bridge"
LABEL version="1.0.0"

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application files
COPY wspr-ha-bridge.py .
COPY config.py .

# Run the application
CMD ["python3", "-u", "wspr-ha-bridge.py"]
