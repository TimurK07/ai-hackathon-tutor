IMAGE ?= ai-tutor:dev
PY ?= python3
# Пусто — образ под архитектуру машины (amd64 или arm64); например PLATFORM=linux/amd64.
PLATFORM ?=
PLATFORM_FLAG = $(if $(PLATFORM),--platform $(PLATFORM))

.PHONY: install bench bench-local serve docker-build docker-run docker-bench docker-verify check

install:            ## зависимости сервиса
	$(PY) -m pip install -r requirements.txt

bench: docker-verify  ## полный прогон в лимитах ТЗ с моделью из models/model.gguf

bench-local:          ## диагностический прогон с локальным TUTOR_BACKEND
	mkdir -p runs
	$(PY) -m bench.run_bench --csv data/check.csv --examples 3 --no-report --out runs/bench-local.json

serve:              ## сервис локально на :8000
	$(PY) -m uvicorn app.server:app --host 0.0.0.0 --port 8000

docker-build:       ## собрать образ решения (нужен models/model.gguf)
	docker build $(PLATFORM_FLAG) -t $(IMAGE) .

docker-run:         ## запустить образ в лимитах ТЗ: 8 ГБ RAM, 4 CPU
	docker run $(PLATFORM_FLAG) --rm -p 8000:8000 --cpus=4 --memory=8g --memory-swap=8g $(IMAGE)

docker-bench:       ## прогнать бенч против запущенного образа
	$(PY) -m bench.run_bench --url http://localhost:8000 --csv data/check.csv

docker-verify:       ## полный бенч модели команды в изолированном контейнере под архитектуру машины (или PLATFORM)
	IMAGE="$(IMAGE)" PLATFORM="$(PLATFORM)" bash scripts/verify_docker.sh

check:              ## быстрая проверка, что всё на месте
	mkdir -p runs
	$(PY) -m bench.run_bench --limit 5 --examples 1 --no-report --out runs/check-smoke.json
