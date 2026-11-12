FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 TZ=Europe/Istanbul CIKTI_DIR=/data
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./
COPY prompts ./prompts
COPY marka ./marka
COPY tohum_paylasilanlar.json ./
CMD ["python", "sunucu.py"]
