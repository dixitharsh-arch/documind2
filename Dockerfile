FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/opt/models

WORKDIR /app

COPY requirements.txt .
RUN grep -viE "^(ragas|fakeredis)" requirements.txt > runtime.txt \
    && pip install -r runtime.txt

RUN python -c "from sentence_transformers import SentenceTransformer, CrossEncoder; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2'); CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2')"

COPY app ./app
COPY frontend ./frontend
COPY .streamlit ./.streamlit

RUN useradd --create-home appuser \
    && mkdir -p /app/data \
    && chown -R appuser /app/data /opt/models
USER appuser

EXPOSE 8000 8501
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
