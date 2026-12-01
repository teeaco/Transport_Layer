FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY common common
COPY transport transport
RUN useradd --create-home app && mkdir -p /app/data && chown app:app /app/data
USER app
ENV PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["uvicorn", "transport.main:app", "--host", "0.0.0.0", "--port", "8080"]
