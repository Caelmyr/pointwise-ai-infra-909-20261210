FROM python:3.11-slim
WORKDIR /stall
COPY src /stall/src
ENV PYTHONPATH=/stall/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["python", "-m", "pinmarket", "--market", "/stall/var/market.sqlite", "serve", "--host", "0.0.0.0", "--port", "8080"]
