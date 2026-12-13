FROM python:3.13-slim
WORKDIR /app
COPY wheels/ /wheels/
COPY requirements.txt .
RUN pip install --no-index --find-links=/wheels --no-cache-dir -r requirements.txt || pip install --no-cache-dir -r requirements.txt
COPY server.py vector_delivery.py delivery_guard.py political_paths.py .
COPY web/dist ./web/dist
USER 65534
CMD ["uvicorn","server:app","--host","0.0.0.0","--port","8000","--no-access-log"]
