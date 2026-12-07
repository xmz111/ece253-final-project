FROM ubuntu:26.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-venv python3-pip tesseract-ocr tesseract-ocr-eng \
    ca-certificates libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /project
COPY requirements.lock.txt ./
RUN python3 -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir -r requirements.lock.txt
ENV PATH="/opt/venv/bin:${PATH}"
COPY . .
RUN python final_project/setup_runtime.py
CMD ["python", "final_project/check_saved_results.py"]
