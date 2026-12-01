# BDUI Lab — учебный backend под вакансию

## Что здесь есть
FastAPI/Python: создание и редактирование draft, публикация, валидация протокола,
ETag/If-Match, оптимистическая блокировка, PostgreSQL как источник истины,
MongoDB как проекция неизменяемых публикаций, transactional outbox и worker.
Go-клиент читает опубликованный экран. Это второй язык, а не вторая копия сервера.

## Быстрый запуск на Windows
Нужны Docker Desktop с запущенным Linux engine и Python для demo.py.
Откройте PowerShell в распакованной папке:

```powershell
Copy-Item .env.example .env
# Откройте .env и задайте собственный длинный ADMIN_TOKEN.
docker compose up --build -d
docker compose logs api worker
python demo.py
```

API: http://127.0.0.1:8000/docs — ввод токена через заголовок Authorization
в каждом admin-методе: Bearer <ваш ADMIN_TOKEN>.
Для изменения нужен If-Match со значением ETag, включая двойные кавычки: "1".
demo.py показывает полный сценарий, включая ожидание outbox.
Повторный запуск demo.py публикует текущий draft; он не сбрасывает вашу редакцию.

Остановить, сохранив данные: `docker compose down`.
Не добавляйте `-v`, если хотите сохранить учебную базу.
init.sql выполняется при первом создании чистого тома PostgreSQL. Изменения схемы
на существующей БД оформляйте миграциями, а не ожиданием повторного init.sql.
Если порт занят, измените левый 8000 в compose.yaml и BASE в demo.py.

## Тесты без Docker
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
```
Тесты API используют MemoryRepo. Они проверяют контракт, валидацию и сценарии,
но НЕ проверяют SQL, блокировки или драйвер MongoDB. Нужен отдельный прогон
с реальными БД: create → edit → stale edit (412) → publish (202) → render,
остановка worker перед publish (503) → перезапуск → успешная доставка.

## Go
Установите поддерживаемый Go. После публикации home:
`go run ./go-client/main.go`

## Семантика версий
Создание: version=1. Каждая редакция и публикация увеличивает version.
published_version указывает на последнюю принятую публикацию.
Draft можно менять, не меняя уже опубликованный snapshot.
Если snapshot ещё не доставлен, render отвечает 503 и Retry-After: 1.
Outbox и publish фиксируются в одной PostgreSQL-транзакции.
Если Mongo записала документ, а подтверждение в PG не сохранилось, повтор
безопасен: immutable snapshot имеет стабильный _id slug:version и $setOnInsert.
Это at-least-once delivery с идемпотентным эффектом, не exactly-once transport.

## Ограничения учебного стенда
Локальный admin-токен вместо пользователей/ролей; нет tenant isolation,
rate limiting, ограничения HTTP-body на gateway, полноценного readiness,
аудита, пула PostgreSQL-соединений, ротации секретов, retention outbox,
миграционного инструмента и production deployment. MongoDB без auth доступна
только во внутренней compose-сети; наружу опубликован только API на loopback.
Публичный render выдаёт одинаковый неперсональный контент всем.
Нельзя просто открыть этот стенд в интернет. Сначала спроектируйте перечисленные
контроли под контекст и нагрузку. Базовые теги образов/диапазоны пакетов выбраны
для учебной установки; после успешного запуска зафиксируйте точные версии/digest.

## Что доделать самостоятельно
1. List API с limit и keyset pagination; тесты прав и чужих объектов.
2. Пользователи, роли editor/publisher, audit log и scope на экран.
3. Миграции и отдельные integration-тесты двух параллельных редакторов.
4. Метрики возраста outbox, ошибок доставки, p95/p99 и readiness зависимостей.
5. Поддержка schema_version=2 с проверкой старого клиента и fallback.
6. CI, README с замерами и ADR об источнике истины.

Курс и проект — учебные материалы, не гарантия соответствия вакансии.
