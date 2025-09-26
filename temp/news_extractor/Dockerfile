# Use the latest Playwright Python image (v1.48.0 or higher)
FROM mcr.microsoft.com/playwright/python:v1.48.0-focal

WORKDIR /app

# Install system dependencies required by lxml and newspaper3k
RUN apt-get update && apt-get install -y \
    libxml2-dev \
    libxslt1-dev \
    python3-dev \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copy your script
COPY extract.py /app/extract.py

# Ensure Python packages are installed
RUN pip install --no-cache-dir playwright feedparser requests newspaper3k lxml_html_clean

# Install browsers (Chromium, Firefox, WebKit)
RUN python -m playwright install

# Run the script
CMD ["python", "extract.py"]
