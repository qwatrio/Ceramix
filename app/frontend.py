import httpx
from fastapi import FastAPI
from nicegui import app as nicegui_app
from nicegui import ui
from sqlalchemy import select

from app.db import SessionLocal
from app.models import User
from app.security import SECRET_KEY, create_access_token, verify_password


def register_frontend(fastapi_app: FastAPI) -> None:
    ui.colors(primary="#2563eb", secondary="#64748b", accent="#60a5fa")
    ui.add_head_html(
        """
        <style>
          body { background: #f3f6fb; }
          .nicegui-content { padding: 0; }
          .blue-card { border: 1px solid #e1e8f2; border-radius: 10px; }
        </style>
        """
    )

    async def api_call(path: str, method: str = "GET", data: dict | None = None) -> dict | list:
        token = nicegui_app.storage.user.get("token")
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=fastapi_app),
            base_url="http://ceramix.local",
        ) as client:
            response = await client.request(method, path, json=data, headers=headers)
        if response.status_code == 401:
            nicegui_app.storage.user.clear()
            ui.navigate.reload()
            raise RuntimeError("Войдите в систему ещё раз")
        if not response.is_success:
            detail = response.json().get("detail", "Не удалось выполнить запрос")
            raise RuntimeError(detail)
        if response.status_code == 204:
            return {}
        return response.json()

    def page_title(kicker: str, title: str, subtitle: str) -> None:
        ui.label(kicker).classes("text-xs font-bold uppercase tracking-widest text-blue-600")
        ui.label(title).classes("mt-1 text-2xl font-bold text-slate-800")
        ui.label(subtitle).classes("mb-4 text-sm text-slate-500")

    def status_chip(value: str) -> None:
        colors = {
            "in_progress": "blue",
            "attention": "orange",
            "queued": "grey",
            "awaiting_lab": "purple",
            "completed": "green",
            "pending": "grey",
        }
        labels = {
            "in_progress": "В работе",
            "attention": "Нужно внимание",
            "queued": "В очереди",
            "awaiting_lab": "Ожидает лабораторию",
            "completed": "Завершена",
            "pending": "Ожидает",
            "completed_step": "Выполнен",
        }
        ui.badge(labels.get(value, value), color=colors.get(value, "blue"))

    async def render_batches(content, open_program) -> None:
        batches = await api_call("/api/batches?status=active")
        with content:
            page_title("Производственный участок", "Активные партии", "Текущие партии и этапы производства")
            if not batches:
                ui.label("Активных партий нет").classes("text-slate-500")
                return
            for batch in batches:
                with ui.card().classes("blue-card w-full"):
                    with ui.row().classes("w-full items-center justify-between"):
                        with ui.column().classes("gap-1"):
                            ui.label(batch["number"]).classes("text-base font-bold text-slate-800")
                            ui.label(
                                f'{batch["product_name"]} · {batch["product_code"]} · {batch["line"]}'
                            ).classes("text-sm text-slate-500")
                        status_chip(batch["status"])
                    with ui.row().classes("mt-3 w-full items-center justify-between"):
                        ui.label(f'Текущий шаг: {batch["current_step"] or "Маршрут завершён"}')
                        ui.label(
                            f'{batch["completed_steps"]} из {batch["total_steps"]} шагов'
                        ).classes("text-sm text-slate-500")
                        ui.button(
                            "Открыть программу",
                            icon="arrow_forward",
                            on_click=lambda batch_id=batch["id"]: open_program(batch_id),
                        )

    async def render_program(content, batch_id: str, open_program) -> None:
        if not batch_id:
            with content:
                page_title("Производственный участок", "Программа партии", "Выберите партию из списка")
                ui.button(
                    "К активным партиям",
                    on_click=lambda: render_page("batches"),
                )
            return
        batch = await api_call(f"/api/batches/{batch_id}")
        steps = batch["steps"]
        selected_id = nicegui_app.storage.user.get("selected_step")
        selected = next((step for step in steps if step["id"] == selected_id), None)
        if selected is None:
            selected = (
                next((step for step in steps if step["status"] == "in_progress"), None)
                or next((step for step in steps if step["status"] == "pending"), None)
                or (steps[-1] if steps else None)
            )
        with content:
            page_title("Цех / программа партии", "Программа партии", "Выполняйте шаги по порядку и записывайте фактические параметры")
            with ui.card().classes("blue-card w-full bg-blue-700 text-white"):
                ui.label(batch["number"]).classes("text-xl font-bold")
                ui.label(
                    f'{batch["product_name"]} · {batch["product_code"]} · {batch["line"]}'
                ).classes("text-sm text-blue-100")
                with ui.row().classes("items-center gap-2"):
                    status_chip(batch["status"])
                    ui.label(
                        f'{sum(step["status"] == "completed" for step in steps)} из {len(steps)} шагов завершено'
                    ).classes("text-sm")

            if not steps:
                ui.label("Для партии не настроены технологические шаги").classes("mt-4 text-slate-500")
                return

            with ui.row().classes("mt-4 w-full items-start gap-4"):
                with ui.card().classes("blue-card w-1/3"):
                    ui.label("Шаги производства").classes("mb-2 font-bold")
                    for step in steps:
                        label = f'{step["sequence"]}. {step["title"]}'
                        ui.button(
                            label,
                            on_click=lambda step_id=step["id"]: select_step(step_id),
                        ).props("outline").classes("w-full justify-start")
                        with ui.row().classes("mb-2"):
                            status_chip(step["status"])
                with ui.card().classes("blue-card min-w-0 grow"):
                    ui.label(selected["title"]).classes("text-lg font-bold")
                    ui.label(selected["step_type"]).classes("text-sm text-blue-600")
                    ui.label(selected["instructions"]).classes(
                        "my-3 rounded bg-blue-50 p-3 text-sm text-slate-700"
                    )
                    ui.label("Параметры").classes("font-bold text-slate-700")
                    inputs = {}
                    with ui.row().classes("w-full flex-wrap"):
                        for key, spec in selected["planned"].items():
                            actual = selected["actual"].get(key, spec.get("target"))
                            ui.label(
                                f'{spec.get("label", key)} · норма {spec.get("min", "—")}–'
                                f'{spec.get("max", "—")} {spec.get("unit", "")}'
                            ).classes("w-full text-sm text-slate-600")
                            if selected["status"] == "in_progress":
                                inputs[key] = ui.number(
                                    value=actual,
                                    format="%.2f",
                                ).props("outlined dense").classes("w-40")
                                ui.label(spec.get("unit", "")).classes("self-center")
                            else:
                                ui.label(
                                    f'{selected["actual"].get(key, "—")} {spec.get("unit", "")}'
                                ).classes("mb-2 text-sm font-medium")

                    if selected["status"] == "pending":
                        ui.button(
                            "Начать шаг",
                            icon="play_arrow",
                            on_click=lambda: start_step(batch["id"], selected["id"]),
                        ).classes("mt-4")
                    elif selected["status"] == "in_progress":
                        ui.button(
                            "Завершить шаг",
                            icon="check",
                            on_click=lambda: complete_step(
                                batch["id"], selected["id"], inputs
                            ),
                        ).classes("mt-4")
                    else:
                        ui.label("Шаг завершён").classes("mt-4 font-medium text-green-700")

    async def render_overview(content, open_program) -> None:
        dashboard = await api_call("/api/dashboard")
        batches = await api_call("/api/batches?status=active")
        with content:
            page_title("Цех / смена Б", "Обзор производства", "Краткая сводка текущей смены")
            with ui.row().classes("w-full flex-wrap"):
                stats = [
                    ("Активные партии", dashboard["active_batches"], "blue"),
                    ("Нужно внимания", dashboard["attention_batches"], "orange"),
                    ("Ожидают лабораторию", dashboard["awaiting_lab"], "purple"),
                    ("Завершено сегодня", dashboard["completed_today"], "green"),
                ]
                for title, value, color in stats:
                    with ui.card().classes("blue-card min-w-48 grow"):
                        ui.label(title).classes("text-sm text-slate-500")
                        ui.label(str(value)).classes(f"text-3xl font-bold text-{color}-700")

            with ui.row().classes("mt-4 w-full items-start"):
                with ui.column().classes("min-w-0 grow"):
                    ui.label("Активные партии").classes("mb-2 text-lg font-bold")
                    if not batches:
                        ui.label("Активных партий нет").classes("text-slate-500")
                    for batch in batches[:4]:
                        with ui.card().classes("blue-card w-full"):
                            with ui.row().classes("w-full items-center justify-between"):
                                with ui.column().classes("gap-1"):
                                    ui.label(batch["number"]).classes("font-bold")
                                    ui.label(
                                        f'{batch["product_name"]} · {batch["line"]}'
                                    ).classes("text-sm text-slate-500")
                                status_chip(batch["status"])
                            with ui.row().classes("w-full items-center justify-between"):
                                ui.label(f'Шаг: {batch["current_step"] or "Завершён"}')
                                ui.button(
                                    "Открыть",
                                    on_click=lambda batch_id=batch["id"]: open_program(batch_id),
                                )
                with ui.card().classes("blue-card min-w-72"):
                    ui.label("Последние события").classes("mb-2 text-lg font-bold")
                    for event in dashboard["latest_events"][:6]:
                        with ui.column().classes("w-full gap-1 border-b border-slate-100 py-2"):
                            ui.label(event["message"]).classes("text-sm")
                            ui.label(
                                f'{event["batch_number"]} · {event["actor"]}'
                            ).classes("text-xs text-slate-500")

    async def render_kiln(content) -> None:
        equipment = await api_call("/api/equipment")
        kiln = next((item for item in equipment if "Печь" in item["name"]), None)
        with content:
            page_title("Мониторинг оборудования", "Печь LIVE", "Текущие данные датчиков")
            if not kiln:
                ui.label("Данные печи пока не поступали").classes("text-slate-500")
                return
            with ui.card().classes("blue-card w-full"):
                ui.label(kiln["name"]).classes("text-lg font-bold")
                ui.label(kiln["line"]).classes("text-sm text-slate-500")
                for name, value in kiln["telemetry"].items():
                    if name == "zones":
                        ui.label("Температура по зонам").classes("mt-3 font-bold")
                        ui.label(" · ".join(f"{zone} °C" for zone in value)).classes(
                            "text-slate-700"
                        )
                    else:
                        label = {
                            "temperature": "Температура",
                            "speed": "Скорость конвейера",
                            "pressure": "Давление",
                        }.get(name, name)
                        ui.label(
                            f'{label}: {value["value"]} {value["unit"]} '
                            f'(цель {value.get("target", "—")})'
                        ).classes("mt-2 text-slate-700")
                ui.label("Демонстрационные данные оборудования").classes(
                    "mt-3 text-xs text-slate-400"
                )
            for item in equipment:
                with ui.card().classes("blue-card mt-3 w-full"):
                    ui.label(item["name"]).classes("font-bold")
                    ui.label(f'{item["line"]} · {item["state"]}').classes("text-sm text-slate-500")

    async def render_journal(content) -> None:
        events = await api_call("/api/events?limit=100")
        with content:
            page_title("Прослеживаемость", "Журнал событий", "Записи по производственным партиям")
            if not events:
                ui.label("Событий пока нет").classes("text-slate-500")
                return
            for event in events:
                with ui.card().classes("blue-card w-full"):
                    ui.label(event["message"]).classes("font-medium")
                    ui.label(
                        f'{event["batch_number"]} · {event["actor"]} · '
                        f'{event["created_at"][:16].replace("T", " ")}'
                    ).classes("text-xs text-slate-500")

    async def render_issue(content, default_batch: str | None = None) -> None:
        batches = await api_call("/api/batches?status=active")
        with content:
            page_title("Обратная связь", "Сообщить о проблеме", "Опишите ситуацию для мастера смены")
            if not batches:
                ui.label("Нет активных партий для сообщения").classes("text-slate-500")
                return
            choices = {
                batch["id"]: f'{batch["number"]} · {batch["product_name"]}'
                for batch in batches
            }
            batch_select = ui.select(
                choices,
                value=default_batch or batches[0]["id"],
                label="Производственная партия",
            ).classes("w-full")
            category = ui.select(
                [
                    "Оборудование",
                    "Качество сырья",
                    "Параметры процесса",
                    "Безопасность",
                    "Другое",
                ],
                value="Оборудование",
                label="Тип проблемы",
            ).classes("w-full")
            severity = ui.radio(
                {"warning": "Предупреждение", "critical": "Критическая проблема"},
                value="warning",
            ).props("inline")
            description = ui.textarea(
                label="Что произошло?",
                placeholder="Опишите проблему и текущую ситуацию",
            ).classes("w-full")

            async def submit_issue() -> None:
                try:
                    await api_call(
                        "/api/issues",
                        method="POST",
                        data={
                            "batch_id": batch_select.value,
                            "category": category.value,
                            "severity": severity.value,
                            "description": description.value or "",
                        },
                    )
                    ui.notify("Сообщение отправлено мастеру смены", type="positive")
                    await render_page("journal")
                except (RuntimeError, httpx.HTTPError) as error:
                    ui.notify(str(error), type="negative")

            ui.button("Отправить сообщение", icon="send", on_click=submit_issue).classes(
                "mt-3"
            )

    content_ref = {}

    async def render_page(page: str, batch_id: str | None = None) -> None:
        content = content_ref.get(id(ui.context.client))
        if content is None:
            return
        if batch_id is not None:
            nicegui_app.storage.user["batch_id"] = batch_id
        content.clear()
        try:
            if page == "overview":
                await render_overview(content, open_program)
            elif page == "batches":
                await render_batches(content, open_program)
            elif page == "program":
                await render_program(
                    content,
                    nicegui_app.storage.user.get("batch_id", ""),
                    open_program,
                )
            elif page == "kiln":
                await render_kiln(content)
            elif page == "journal":
                await render_journal(content)
            elif page == "issue":
                await render_issue(content, nicegui_app.storage.user.get("batch_id"))
        except (RuntimeError, httpx.HTTPError) as error:
            with content:
                ui.label(str(error)).classes("rounded bg-red-50 p-4 text-red-700")

    async def open_program(batch_id: str) -> None:
        if not batch_id:
            await render_page("batches")
            return
        nicegui_app.storage.user["batch_id"] = batch_id
        nicegui_app.storage.user.pop("selected_step", None)
        await render_page("program", batch_id)

    async def select_step(step_id: str) -> None:
        nicegui_app.storage.user["selected_step"] = step_id
        await render_page("program")

    async def start_step(batch_id: str, step_id: str) -> None:
        try:
            await api_call(f"/api/batches/{batch_id}/steps/{step_id}/start", method="POST")
            ui.notify("Шаг начат", type="positive")
            await render_page("program")
        except (RuntimeError, httpx.HTTPError) as error:
            ui.notify(str(error), type="negative")

    async def complete_step(batch_id: str, step_id: str, inputs: dict) -> None:
        actual = {}
        for key, control in inputs.items():
            if control.value is not None:
                actual[key] = control.value
        try:
            await api_call(
                f"/api/batches/{batch_id}/steps/{step_id}/complete",
                method="POST",
                data={"actual": actual},
            )
            ui.notify("Шаг завершён, данные сохранены", type="positive")
            await render_page("program")
        except (RuntimeError, httpx.HTTPError) as error:
            ui.notify(str(error), type="negative")

    async def login_view() -> None:
        ui.colors(primary="#2563eb")
        with ui.column().classes("w-full items-center justify-center p-8"):
            with ui.card().classes("blue-card w-full max-w-md p-6"):
                ui.label("Ceramix").classes("text-2xl font-bold text-blue-700")
                ui.label("Рабочее место оператора").classes("mb-4 text-sm text-slate-500")
                username = ui.input("Логин", value="operator").classes("w-full")
                password = ui.input(
                    "Пароль", value="operator123", password=True, password_toggle_button=True
                ).classes("w-full")
                message = ui.label("").classes("text-sm text-red-600")

                async def login() -> None:
                    async with SessionLocal() as session:
                        user = await session.scalar(
                            select(User).where(User.username == username.value)
                        )
                        if user is None or not verify_password(password.value or "", user.password_hash):
                            message.text = "Неверный логин или пароль"
                            return
                        nicegui_app.storage.user["token"] = create_access_token(user)
                    ui.navigate.reload()

                ui.button("Войти", on_click=login).classes("mt-2 w-full")
                ui.label("Демо: operator / operator123").classes(
                    "mt-2 text-xs text-slate-400"
                )

    @ui.page("/")
    async def home() -> None:
        token = nicegui_app.storage.user.get("token")
        if not token:
            await login_view()
            return
        try:
            user = await api_call("/api/auth/me")
        except (RuntimeError, httpx.HTTPError):
            await login_view()
            return

        with ui.row().classes("w-full min-h-screen flex-nowrap gap-0"):
            with ui.column().classes("w-60 shrink-0 gap-1 bg-white p-4 shadow-sm"):
                ui.label("Ceramix").classes("mb-4 text-xl font-bold text-blue-700")
                ui.label("ПРОИЗВОДСТВО").classes(
                    "mb-2 text-xs font-bold tracking-widest text-slate-400"
                )
                nav_items = [
                    ("Обзор цеха", "dashboard", "overview"),
                    ("Активные партии", "view_list", "batches"),
                    ("Печь LIVE", "device_thermostat", "kiln"),
                    ("Журнал событий", "history", "journal"),
                    ("Сообщить о проблеме", "report_problem", "issue"),
                ]
                for label, icon, page in nav_items:
                    ui.button(
                        label,
                        icon=icon,
                        on_click=lambda target=page: render_page(target),
                    ).props("flat").classes("w-full justify-start text-slate-700")
                ui.space()
                ui.separator()
                ui.label(user["full_name"]).classes("font-medium")
                ui.label(user["role"]).classes("text-xs text-slate-500")
                ui.button("Выйти", icon="logout", on_click=logout).props("flat").classes(
                    "w-full justify-start"
                )
            with ui.column().classes("min-w-0 grow p-6"):
                with ui.row().classes("mb-4 w-full items-center justify-between"):
                    ui.label("Цех · Смена Б").classes("text-sm text-slate-500")
                    ui.label(user["department"]).classes("text-xs text-slate-500")
                content = ui.column().classes("w-full")
                content_ref[id(ui.context.client)] = content
                await render_page("overview")

    async def logout() -> None:
        nicegui_app.storage.user.clear()
        ui.navigate.reload()

    ui.run_with(
        fastapi_app,
        title="Ceramix — оператор цеха",
        language="ru",
        storage_secret=SECRET_KEY,
    )
