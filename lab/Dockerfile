FROM python:3.12-slim
WORKDIR /app
COPY lab/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY lab/ lab/
COPY backend/worker.py backend/packet.py backend/
COPY telemetry/init.sql telemetry/
COPY simulator/load_test.py simulator/
USER 65534
ENTRYPOINT ["python","-B","-m","lab.run","--live"]
