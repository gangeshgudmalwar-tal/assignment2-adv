FROM python:3.12-slim
WORKDIR /simulator
COPY simulate.py ./
RUN pip install --no-cache-dir httpx
CMD ["python", "simulate.py"]
