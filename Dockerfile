# Образ решения команды. Базовый образ организатора уже содержит llama.cpp (CPU),
# Python с зависимостями сервиса и базовую модель Qwen3.5-0.8B (/opt/models/base.gguf).
# Сборка базового образа — base/Dockerfile.
ARG BASE_IMAGE=ghcr.io/pavlentiyys/ai-hackathon-base:latest
FROM ${BASE_IMAGE}

WORKDIR /srv/tutor
COPY requirements.txt .
RUN pip3 install --no-cache-dir --break-system-packages -r requirements.txt

COPY app/ app/
COPY prompts/ prompts/
COPY data/train.csv data/train.csv
COPY models/ models/
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

# FEWSHOT_K=0: дообученная модель знает формат сама, few-shot только удлиняет промпт
# и замедляет ответ. JSON_MODE=grammar: генерация по строгой грамматике, JSON всегда корректный.
# JSON_PREFILL=1: начало ответа {"diagnosis": " идёт в промпт как начатый ответ, генерация
# останавливается на "}, сервис дописывает начало и конец обратно.
# GOMP_SPINCOUNT=300000 — обычное ожидание потока OpenMP на барьере перед сном. libgomp из GCC 14
# в базовом образе на гибридных Intel (12–14 поколение, Core Ultra) сам ставит 1, и потоки засыпают
# на каждом барьере графа (llama.cpp #31516). На остальных процессорах 300000 и так по умолчанию.
ENV TUTOR_BACKEND=llamacpp \
    MODEL_PATH=/srv/tutor/models/model.gguf \
    LLAMA_URL=http://127.0.0.1:8081 \
    LLAMA_THREADS=4 \
    FEWSHOT_K=0 \
    JSON_MODE=grammar \
    MAX_NEW_TOKENS=384 \
    RELATION_HINT=1 \
    JSON_PREFILL=1 \
    GOMP_SPINCOUNT=300000 \
    PYTHONDONTWRITEBYTECODE=1

EXPOSE 8000
ENTRYPOINT ["/entrypoint.sh"]
