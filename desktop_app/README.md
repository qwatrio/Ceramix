# Ceramix Desktop (PyQt6)

Небольшое desktop-приложение на PyQt6 для рабочего места оператора. Приложение подключается к FastAPI из корневого проекта: запрашивает вход, показатели обзора, активные партии, оборудование и журнал событий. Данные не захардкожены. HTTP-запросы выполняются в фоновом потоке, поэтому окно остаётся отзывчивым.

## Запуск API

Из корня репозитория запустите сервер и базу данных по инструкции основного README (например, `uvicorn app.main:app --reload`, если PostgreSQL уже доступен). API должен быть доступен по адресу `http://127.0.0.1:8000`.

## Запуск desktop-клиента

Из корня репозитория:

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r desktop_app/requirements.txt
python desktop_app/main.py
```

Для другого адреса API задайте `CERAMIX_API_URL` перед запуском. Например:

```bash
CERAMIX_API_URL=http://192.168.1.20:8000 python desktop_app/main.py
```

В Windows PowerShell:

```powershell
$env:CERAMIX_API_URL = "http://192.168.1.20:8000"
python desktop_app/main.py
```

Войди с учётной записью оператора, созданной сервером (для локального демо по умолчанию: `operator` / `operator123`). Клиент использует `/api/auth/login`, `/api/dashboard`, `/api/batches`, `/api/equipment` и `/api/events`. Если сервер недоступен или вернул ошибку, приложение покажет сообщение; кнопка «Обновить данные» повторно загружает информацию.
