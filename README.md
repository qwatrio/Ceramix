# Ceramix — рабочее место оператора

FastAPI API и интерфейс NiceGUI для цеха керамической плитки, а также PyQt6 desktop-клиент. PostgreSQL хранит производственные данные, рецептуры и технологические карты.

## Быстрый запуск

```bash
docker compose up --build
```

Откройте http://localhost:8000. Демо-вход: `operator` / `operator123`.

Для локального запуска PostgreSQL задайте `DATABASE_URL`, установите зависимости и запустите:

```bash
pip install -r requirements.txt
uvicorn app.server:app --reload
```

Используйте `app.server:app`: этот ASGI entry point загружает модели рецептур/карт и расширенные маршруты. При запуске создаются недостающие таблицы и добавляется стартовая рецептура и техкарта, если каталоги пустые. Для существующей базы примените SQL-скрипты из `migrations/`; `create_all` не меняет уже существующие колонки.

## Сценарии

Сайт и desktop используют одни API. В обзоре открывается активная партия и выполняются шаги. В каталоге можно получить рецептуры и техкарты; технолог/администратор создают рецептуру, шаги техкарты и партию по утверждённой карте. Телеметрия оборудования показывается прямо в карточке шага, отдельной вкладки оборудования нет.

| Метод | Маршрут | Назначение |
| --- | --- | --- |
| `POST` | `/api/auth/login` | Вход |
| `GET` | `/api/dashboard` | Сводка и последние события |
| `GET` | `/api/batches?status=active` | Активные партии |
| `GET` | `/api/batches/{id}` | Партия и маршрут шагов |
| `POST` | `/api/batches/{id}/steps/{step_id}/start` | Начать шаг |
| `POST` | `/api/batches/{id}/steps/{step_id}/complete` | Отправить измерения и завершить шаг |
| `GET` | `/api/catalog/recipes` | Список рецептур |
| `POST/PUT` | `/api/catalog/recipes` | Создать/изменить рецептуру; изменение архивирует версию |
| `GET` | `/api/catalog/tech-cards` | Список технологических карт |
| `POST` | `/api/catalog/tech-cards` | Создать карту с маршрутными шагами |
| `POST` | `/api/production/batches` | Создать партию по утверждённой техкарте |
| `GET` | `/api/equipment` | Телеметрия для контекста шага |
| `GET` | `/api/events` | Журнал событий |
| `POST` | `/api/issues` | Сообщить о проблеме |

## Desktop

```bash
pip install -r desktop_app/requirements.txt
python desktop_app/main.py
```

По умолчанию desktop обращается к `http://127.0.0.1:8000`; переопределение: `CERAMIX_API_URL`.
