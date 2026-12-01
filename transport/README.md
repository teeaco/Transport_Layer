# Транспортный уровень — LLM вариант 5

Эта папка самостоятельная: перенесите её целиком на нужный компьютер. Общая папка проекта не нужна.
Узел содержит FastAPI, Kafka KRaft и SQLite. LOSS_RATE=0.05, ASSEMBLY_INTERVAL=2, IDLE_CYCLES=3 — параметры ТЗ. APPLICATION_URL и AGENT_URL указывают на компьютеры соответствующих уровней. Kafka и SQLite находятся только на этом узле.

## Требования

Docker Engine 24+ и Compose v2 либо Docker Desktop с Linux containers.
Windows 10/11 с поддержкой Docker Desktop или Linux с Docker; Windows 7 для современного Docker не подходит.
Node.js/Python устанавливать на хост не требуется — они входят в образ.
Первое создание образа требует доступа к Docker Hub и реестрам npm/PyPI.

## Настройка

1. Скопируйте `.env.example` в `.env`.
2. Задайте одинаковый `INTERNAL_API_KEY` длиной не менее 16 символов на трёх уровнях.
3. На трёх компьютерах замените `host.docker.internal` в URL адресами LAN нужных компьютеров.
   Для запуска трёх папок на одном компьютере оставьте адреса из примеров.
4. Не меняйте параметры потерь, сборки и сегментации при обычной демонстрации.

```powershell
Copy-Item .env.example .env
# Отредактируйте .env, затем:
./start.ps1
```

Linux: `cp .env.example .env`, отредактировать `.env`, затем `sh start.sh`.
Скрипт собирает образ из текущей папки и запускает только этот уровень.

## Проверка и остановка

Готовность: http://localhost:8080/health

Swagger: http://localhost:8080/docs

```powershell
docker compose ps
docker compose logs --tail 100
docker compose down
```

Остановка без `-v` сохраняет данные Kafka/SQLite/модель. Для просмотра Swagger исходник —
`transport/openapi.yaml`.
Swagger описывает входящие методы этого уровня и их ответы.
Внутренние методы используют заголовок `X-Internal-Key`, браузер — HttpOnly-cookie сессии.
Порт 8080 должен быть доступен другим компьютерам локальной сети.
Порты Kafka и Ollama наружу контейнерной сети не публикуются.

## Изменение кода

После изменения исходников повторно запустите `start.ps1` / `start.sh`.
Рабочий образ не монтирует код из соседних папок.
Файл `SOURCE-MANIFEST.json` содержит контрольные суммы поставленных исходников.
