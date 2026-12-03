# Ceramix — рабочее место оператора

FastAPI API и интерфейс NiceGUI для цеха керамической плитки, а также PyQt6 desktop-клиент. Сервер использует PostgreSQL.

## Быстрый запуск

```bash
docker compose up --build
```

Откройте <http://localhost:8000>. Демо-вход: `operator` / `operator123`.

Локально запустите PostgreSQL, задайте `DATABASE_URL`, затем выполните:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.server:app --reload
```

Используйте `app.server:app`, чтобы загрузить ERD-модели и расширенные маршруты API вместе с основным приложением. При запуске сервер создаёт недостающие таблицы. Для существующей базы это не заменяет миграции: `create_all` не меняет уже созданные таблицы.

## API по диаграммам

Основные рабочие маршруты:

| Метод | Маршрут | Назначение |
| --- | --- | --- |
| `POST` | `/api/auth/login` | Вход и выдача bearer-токена |
| `GET` | `/api/dashboard` | Показатели производства |
| `GET` | `/api/batches?status=active` | Активные партии |
| `GET` | `/api/batches/{id}` | Партия и технологические шаги |
| `POST` | `/api/batches/{id}/steps/{step_id}/start` | Начать шаг техкарты |
| `POST` | `/api/batches/{id}/steps/{step_id}/complete` | Сохранить измерения и завершить шаг |
| `GET/POST` | `/api/catalog/raw-materials` | Просмотр и добавление сырья |
| `GET/POST/PUT` | `/api/catalog/recipes` | Рецептуры; PUT архивирует предыдущую версию |
| `GET` | `/api/catalog/recipes/{id}/versions` | Архив версий рецептуры |
| `GET/POST` | `/api/catalog/tech-cards` | Технологические карты и шаги |
| `POST` | `/api/production/batches` | Создать партию по техкарте |
| `GET/POST` | `/api/catalog/orders` | Производственные заказы |
| `GET/POST` | `/api/quality/lab-tests` | Лабораторные испытания и результаты измерений |
| `GET/POST` | `/api/reports` | Создание и просмотр отчётов |
| `GET/POST` | `/api/admin/users` | Пользователи (только администратор) |
| `GET/POST` | `/api/admin/roles` | Роли (только администратор) |
| `GET/PUT` | `/api/admin/settings` | Настройки системы (только администратор) |

Новые модели дополняют текущие сущности `products`, `users` и `production_batches`, не переименовывая существующие таблицы. Дополнительные справочники типов сырья, добавок, статусов, коллекций, форматов, цветов и поверхностей доступны как ORM-таблицы; CRUD для них можно добавлять по мере появления экранов и уточнения правил диаграммы.

## Desktop-клиент

```bash
pip install -r desktop_app/requirements.txt
python desktop_app/main.py
```

По умолчанию desktop подключается к `http://127.0.0.1:8000`; адрес меняется через `CERAMIX_API_URL`.

## Важное для эксплуатации

Сейчас роли сверяются с названиями (`Технолог`, `Лаборант`, `Мастер смены`, `Администратор`). Не используйте демонстрационный пароль и локальный `SECRET_KEY` в производственной среде. Перед эксплуатацией добавьте Alembic-миграции, настройте уникальный `SECRET_KEY`, HTTPS и проверку разрешений на уровне организации.
