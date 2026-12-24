# OrangeView - imagem Docker do servidor
# Build:  docker build -t orangeview .
# Run:    docker run -d -p 8000:8000 -v orangeview-data:/app/data orangeview
FROM python:3.12-slim

# ffmpeg é o motor de transcodificação (HLS + gravação + quadros)
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY server/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY server/ ./server/

# dados (banco, HLS, eventos, gravações) ficam no volume montado aqui
ENV ORANGEVIEW_DATA=/app/data
EXPOSE 8000

WORKDIR /app/server
CMD ["python", "run.py", "--host", "0.0.0.0", "--port", "8000"]
