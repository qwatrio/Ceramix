# Ceramix Desktop (PyQt6)

PyQt6 desktop-клиент для Ceramix API: вход, обзор цеха, открытие партии и выполнение шагов, телеметрия, журнал событий и отправка сообщения о проблеме.

## Запуск

Сначала запустите API и базу данных из корня проекта. Затем из корня:

```bash
python -m venv .venv
.venv\\Scripts\\activate  # Windows PowerShell
pip install -r desktop_app/requirements.txt
python desktop_app/main.py
```

По умолчанию клиент подключается к `http://127.0.0.1:8000`. Другой адрес задаётся переменной `CERAMIX_API_URL`, например:

```powershell
$env:CERAMIX_API_URL = "http://192.168.1.20:8000"
python desktop_app/main.py
```

Выберите партию в обзоре и откройте её кнопкой или двойным щелчком. При выполнении шага вводите измерения в отдельных строках параметров; правила порядка и диапазонов проверяет сервер.
