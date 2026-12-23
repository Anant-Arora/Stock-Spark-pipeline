FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends openjdk-17-jre-headless && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home runner && chown runner /app
COPY *.py *.sql ./
COPY sample/ sample/
USER runner
ENV SPARK_LOCAL_IP=127.0.0.1
CMD ["sh","-c","spark-submit --master local[2] --conf spark.sql.shuffle.partitions=2 pipeline.py --input sample --once --audit --max-reject-rate 0.4 && python report.py warehouse && cat warehouse/quality.json"]
