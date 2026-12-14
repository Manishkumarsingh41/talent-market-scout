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
COPY main.py .

RUN useradd --create-home --uid 10001 scout && mkdir -p /app/data && chown -R scout /app
USER scout

EXPOSE 8000 8501
CMD ["python", "main.py", "api", "--host", "0.0.0.0", "--port", "8000"]
