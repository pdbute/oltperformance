FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY olt_perf_tester/ olt_perf_tester/

ENTRYPOINT ["python"]
CMD ["-m", "olt_perf_tester"]
