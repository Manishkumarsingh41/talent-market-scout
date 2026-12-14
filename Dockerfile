FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DATA_DIR=/app/data

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY frontend ./frontend
COPY .streamlit ./.streamlit
COPY scripts ./scripts
COPY main.py .

RUN useradd --create-home --uid 10001 --user-group scout && mkdir -p /app/data && chown -R scout /app

EXPOSE 8000 8501
CMD ["python", "scripts/start_api.py"]
