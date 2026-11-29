FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade 'pip>=26.2.2' \
    && pip install --no-cache-dir --requirement requirements.txt \
    && useradd --create-home nova
COPY app.py .
COPY .streamlit .streamlit
COPY nova_lab nova_lab
COPY assets assets
COPY data data
COPY demo_data demo_data
COPY notebooks notebooks
USER nova
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.getenv('PORT','8501')+'/_stcore/health',timeout=3).close()"
CMD ["sh", "-c", "exec streamlit run app.py --server.address 0.0.0.0 --server.port ${PORT:-8501}"]
