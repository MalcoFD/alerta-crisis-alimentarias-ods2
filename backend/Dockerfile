FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app backend/app
ENV ARTIFACTS_DIR=/artifacts OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
EXPOSE 8000
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000", "--root-path", "/api"]
