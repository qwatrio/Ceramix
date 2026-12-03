"""PyQt6 desktop client for the Ceramix production API."""

import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

BLUE = "#2563eb"
DARK_BLUE = "#173b72"
PALE_BLUE = "#eff6ff"
TEXT = "#1e293b"
MUTED = "#64748b"
API_URL = os.getenv("CERAMIX_API_URL", "http://127.0.0.1:8000").rstrip("/")

STATUS_LABELS = {
    "in_progress": "В работе",
    "attention": "Нужно внимание",
    "queued": "В очереди",
    "awaiting_lab": "Ожидает лабораторию",
    "completed": "Завершена",
    "pending": "Ожидает",
    "completed_step": "Выполнен",
}


class ApiWorker(QThread):
    """Perform HTTP requests away from the GUI thread."""

    succeeded = pyqtSignal(str, object)
    failed = pyqtSignal(str, str, int)

    def __init__(self, key, path, method="GET", payload=None, token=None):
        super().__init__()
        self.key = key
        self.path = path
        self.method = method
        self.payload = payload
        self.token = token

    def run(self):
        headers = {"Accept": "application/json"}
        body = None
        if self.payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(self.payload).encode("utf-8")
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        try:
            request = Request(
                f"{API_URL}{self.path}", data=body, headers=headers, method=self.method
            )
            with urlopen(request, timeout=10) as response:
                raw = response.read()
            result = json.loads(raw.decode("utf-8")) if raw else {}
            self.succeeded.emit(self.key, result)
        except HTTPError as error:
            try:
                detail = json.loads(error.read().decode("utf-8")).get("detail", str(error))
            except (ValueError, UnicodeDecodeError):
                detail = str(error)
            self.failed.emit(self.key, str(detail), error.code)
        except (URLError, TimeoutError, OSError, ValueError) as error:
            self.failed.emit(self.key, f"Не удалось связаться с API: {error}", 0)


class CeramixWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Ceramix — рабочее место оператора")
        self.resize(1180, 760)
        self.setMinimumSize(900, 620)
        self.token = None
        self.user = {}
        self.workers = set()
        self.tables = {}
        self.stats_labels = {}
        self.current_batch_id = None
        self.current_batch = {}
        self.step_inputs = {}
        self.setStyleSheet(
            f"""
            QWidget {{ color: {TEXT}; font-family: Arial; font-size: 14px; }}
            QMainWindow {{ background: #f3f6fb; }}
            QFrame#sidebar {{ background: white; border-right: 1px solid #e2e8f0; }}
            QFrame#card {{ background: white; border: 1px solid #e2e8f0; border-radius: 9px; }}
            QPushButton#nav {{ text-align: left; padding: 11px 14px; border: 0;
                border-radius: 7px; color: #334155; background: transparent; }}
            QPushButton#nav:hover {{ background: {PALE_BLUE}; color: {BLUE}; }}
            QPushButton#primary {{ color: white; background: {BLUE}; border: 0;
                border-radius: 7px; padding: 9px 16px; font-weight: bold; }}
            QPushButton#primary:hover {{ background: #1d4ed8; }}
            QLineEdit, QComboBox, QDoubleSpinBox, QTextEdit {{ color: {TEXT}; background: white;
                border: 1px solid #cbd5e1; border-radius: 7px; padding: 8px; }}
            QComboBox QAbstractItemView, QListWidget {{ color: {TEXT}; background: white;
                selection-background-color: #dbeafe; selection-color: {DARK_BLUE};
                border: 1px solid #cbd5e1; outline: 0; }}
            QListWidget::item {{ color: {TEXT}; background: white; padding: 9px; }}
            QListWidget::item:selected {{ color: {DARK_BLUE}; background: #dbeafe; }}
            QTableWidget {{ color: {TEXT}; background: white; alternate-background-color: white;
                selection-background-color: #dbeafe; selection-color: {DARK_BLUE};
                border: 1px solid #e2e8f0; border-radius: 8px; gridline-color: #edf2f7; }}
            QTableWidget::item {{ color: {TEXT}; background: white; padding: 5px; }}
            QHeaderView::section {{ background: {PALE_BLUE}; color: {DARK_BLUE};
                padding: 9px; border: 0; font-weight: bold; }}
            QScrollArea {{ background: transparent; border: 0; }}
            QMessageBox {{ background: white; }}
            QMessageBox QLabel {{ color: {TEXT}; background: white; }}
            """
        )

        root = QWidget()
        self.setCentralWidget(root)
        self.root_layout = QHBoxLayout(root)
        self.root_layout.setContentsMargins(0, 0, 0, 0)
        self.root_layout.setSpacing(0)
        self.show_login()

    def clear_root(self):
        while self.root_layout.count():
            item = self.root_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

    def show_login(self):
        self.clear_root()
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.addStretch()
        card = QFrame()
        card.setObjectName("card")
        card.setMaximumWidth(440)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(28, 28, 28, 28)
        title = QLabel("Ceramix")
        title.setStyleSheet(f"font-size: 28px; font-weight: bold; color: {BLUE};")
        self.username_input = QLineEdit("operator")
        self.username_input.setPlaceholderText("Логин")
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Пароль")
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.login_message = QLabel(f"API: {API_URL}")
        self.login_message.setWordWrap(True)
        self.login_message.setStyleSheet(f"color: {MUTED}; font-size: 12px;")
        self.login_button = QPushButton("Войти")
        self.login_button.setObjectName("primary")
        self.login_button.clicked.connect(self.login)
        self.password_input.returnPressed.connect(self.login)
        for widget in (title, QLabel("Вход в рабочее место оператора"), self.username_input,
                       self.password_input, self.login_message, self.login_button):
            card_layout.addWidget(widget)
        layout.addWidget(card, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch()
        self.root_layout.addWidget(page)

    def show_app(self):
        self.clear_root()
        self.tables.clear()
        self.stats_labels.clear()
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(220)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(16, 24, 16, 20)
        brand = QLabel("Ceramix")
        brand.setStyleSheet(f"font-size: 24px; font-weight: bold; color: {BLUE}; padding: 0 8px 18px;")
        side_layout.addWidget(brand)
        section = QLabel("ПРОИЗВОДСТВО")
        section.setStyleSheet("font-size: 11px; font-weight: bold; color: #94a3b8; padding: 4px 8px;")
        side_layout.addWidget(section)

        self.pages = QStackedWidget()
        self.pages.addWidget(self.create_overview_page())
        self.pages.addWidget(self.create_equipment_page())
        self.pages.addWidget(self.create_events_page())
        self.pages.addWidget(self.create_issue_page())
        self.pages.addWidget(self.create_program_page())
        for title, index in (("Обзор цеха", 0), ("Печь LIVE", 1),
                             ("Журнал событий", 2), ("Сообщить о проблеме", 3)):
            button = QPushButton(title)
            button.setObjectName("nav")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda checked=False, page=index: self.open_page(page))
            side_layout.addWidget(button)
        side_layout.addStretch()
        self.operator_label = QLabel(
            f"{self.user.get('full_name', '')}\n{self.user.get('role', '')}"
        )
        self.operator_label.setStyleSheet("color: #475569; font-size: 12px; padding: 10px 8px;")
        side_layout.addWidget(self.operator_label)
        logout_button = QPushButton("Выйти")
        logout_button.setObjectName("nav")
        logout_button.clicked.connect(self.logout)
        side_layout.addWidget(logout_button)
        self.root_layout.addWidget(sidebar)
        self.root_layout.addWidget(self.pages, 1)
        self.refresh_overview()

    def page_layout(self, title, subtitle, description=None):
        """Build page heading; description is accepted for older three-part calls."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(30, 26, 30, 26)
        layout.setSpacing(14)
        title_label = QLabel(title)
        title_label.setStyleSheet("font-size: 26px; font-weight: bold;")
        layout.addWidget(title_label)
        if description is None:
            subtitle_label = QLabel(subtitle)
            subtitle_label.setStyleSheet(f"color: {MUTED};")
            layout.addWidget(subtitle_label)
        else:
            subtitle_label = QLabel(subtitle)
            subtitle_label.setStyleSheet("font-size: 18px; font-weight: bold;")
            description_label = QLabel(description)
            description_label.setWordWrap(True)
            description_label.setStyleSheet(f"color: {MUTED};")
            layout.addWidget(subtitle_label)
            layout.addWidget(description_label)
        return page, layout

    @staticmethod
    def make_table(headers):
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setAlternatingRowColors(False)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setStretchLastSection(True)
        return table

    @staticmethod
    def fill_table(table, rows):
        table.setRowCount(len(rows))
        for row_index, values in enumerate(rows):
            for column_index, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                table.setItem(row_index, column_index, item)
        table.resizeColumnsToContents()

    def create_overview_page(self):
        page, layout = self.page_layout("Обзор производства", "Сводка смены и активные партии")
        cards = QHBoxLayout()
        for key, title in (("active_batches", "Активные партии"),
                           ("attention_batches", "Нужно внимания"),
                           ("awaiting_lab", "Ожидают лабораторию"),
                           ("completed_today", "Завершено сегодня")):
            card = QFrame()
            card.setObjectName("card")
            card_layout = QVBoxLayout(card)
            number = QLabel("—")
            number.setStyleSheet(f"font-size: 27px; font-weight: bold; color: {BLUE};")
            card_layout.addWidget(number)
            card_layout.addWidget(QLabel(title))
            self.stats_labels[key] = number
            cards.addWidget(card)
        layout.addLayout(cards)
        refresh = QPushButton("Обновить данные")
        refresh.setObjectName("primary")
        refresh.clicked.connect(self.refresh_overview)
        layout.addWidget(refresh, alignment=Qt.AlignmentFlag.AlignLeft)
        header = QHBoxLayout()
        header.addWidget(QLabel("Активные партии"))
        open_button = QPushButton("Открыть выбранную партию")
        open_button.clicked.connect(self.open_selected_batch)
        header.addWidget(open_button)
        layout.addLayout(header)
        batches = self.make_table(["Номер", "Продукт", "Линия", "Статус", "Шаги"])
        batches.cellDoubleClicked.connect(lambda row, _column: self.open_batch_from_row(row))
        self.tables["batches"] = batches
        layout.addWidget(batches, 1)
        layout.addWidget(QLabel("Последние события"))
        events = self.make_table(["Время", "Партия", "Событие"])
        self.tables["overview_events"] = events
        layout.addWidget(events, 1)
        return page

    def create_equipment_page(self):
        page, layout = self.page_layout("Печь LIVE", "Текущая телеметрия оборудования")
        self.tables["equipment"] = self.make_table(["Оборудование", "Линия", "Состояние", "Показатели"])
        layout.addWidget(self.tables["equipment"], 1)
        return page

    def create_events_page(self):
        page, layout = self.page_layout("Журнал событий", "События производственной смены")
        self.tables["events"] = self.make_table(["Время", "Партия", "Событие", "Автор"])
        layout.addWidget(self.tables["events"], 1)
        return page

    def create_issue_page(self):
        # Accept the three-part heading used by this page and older versions.
        page, layout = self.page_layout("Обратная связь", "Сообщить о проблеме", "Опишите ситуацию для мастера смены")
        self.issue_batch = QComboBox()
        self.issue_category = QComboBox()
        for value in ("Оборудование", "Качество сырья", "Параметры процесса", "Безопасность", "Другое"):
            self.issue_category.addItem(value, value)
        self.issue_severity = QComboBox()
        self.issue_severity.addItem("Предупреждение", "warning")
        self.issue_severity.addItem("Критическая проблема", "critical")
        self.issue_description = QTextEdit()
        self.issue_description.setPlaceholderText("Опишите проблему и текущую ситуацию")
        self.issue_description.setMinimumHeight(130)
        for label, control in (("Производственная партия", self.issue_batch),
                               ("Тип проблемы", self.issue_category),
                               ("Серьёзность", self.issue_severity),
                               ("Описание", self.issue_description)):
            row = QHBoxLayout()
            row.addWidget(QLabel(label), 1)
            row.addWidget(control, 3)
            layout.addLayout(row)
        send_button = QPushButton("Отправить сообщение")
        send_button.setObjectName("primary")
        send_button.clicked.connect(self.submit_issue)
        layout.addWidget(send_button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addStretch()
        return page

    def create_program_page(self):
        page, layout = self.page_layout("Программа партии", "Шаги, параметры и результаты выполнения")
        back_button = QPushButton("← К обзору цеха")
        back_button.setObjectName("nav")
        back_button.clicked.connect(lambda: self.open_page(0))
        layout.addWidget(back_button, alignment=Qt.AlignmentFlag.AlignLeft)
        self.program_header = QLabel("Выберите партию в обзоре цеха.")
        self.program_header.setWordWrap(True)
        self.program_header.setStyleSheet(f"background: {PALE_BLUE}; color: {DARK_BLUE}; padding: 14px; font-weight: bold;")
        layout.addWidget(self.program_header)
        columns = QHBoxLayout()
        self.step_list = QListWidget()
        self.step_list.setMinimumWidth(270)
        self.step_list.currentRowChanged.connect(self.render_selected_step)
        columns.addWidget(self.step_list, 1)

        self.step_panel = QWidget()
        self.step_detail_layout = QVBoxLayout(self.step_panel)
        self.step_detail_layout.setContentsMargins(16, 10, 16, 10)
        self.step_scroll = QScrollArea()
        self.step_scroll.setWidgetResizable(True)
        self.step_scroll.setWidget(self.step_panel)
        columns.addWidget(self.step_scroll, 2)
        layout.addLayout(columns, 1)
        return page

    def request(self, key, path, method="GET", payload=None):
        worker = ApiWorker(key, path, method, payload, self.token)
        self.workers.add(worker)
        worker.succeeded.connect(self.handle_success)
        worker.failed.connect(self.handle_error)
        worker.finished.connect(lambda current=worker: self.workers.discard(current))
        worker.start()

    def login(self):
        username = self.username_input.text().strip()
        password = self.password_input.text()
        if not username or not password:
            self.login_message.setText("Введите логин и пароль")
            return
        self.login_button.setEnabled(False)
        self.login_message.setText("Подключение к серверу…")
        self.request("login", "/api/auth/login", "POST", {"username": username, "password": password})

    def logout(self):
        self.token = None
        self.user = {}
        self.current_batch_id = None
        self.show_login()

    def open_page(self, index):
        self.pages.setCurrentIndex(index)
        if index == 0:
            self.refresh_overview()
        elif index == 1:
            self.request("equipment", "/api/equipment")
        elif index == 2:
            self.request("events", "/api/events?limit=100")
        elif index == 3:
            self.request("issue_batches", "/api/batches?status=active")

    def refresh_overview(self):
        if self.token:
            self.request("dashboard", "/api/dashboard")
            self.request("batches", "/api/batches?status=active")

    def open_selected_batch(self):
        row = self.tables["batches"].currentRow()
        if row >= 0:
            item = self.tables["batches"].item(row, 0)
            batch_id = item.data(Qt.ItemDataRole.UserRole) if item else None
            if batch_id:
                self.open_batch(str(batch_id))

    def open_batch_from_row(self, row):
        item = self.tables["batches"].item(row, 0)
        batch_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        if batch_id:
            self.open_batch(str(batch_id))

    def open_batch(self, batch_id):
        self.current_batch_id = batch_id
        self.pages.setCurrentIndex(4)
        self.program_header.setText("Загружаем данные партии…")
        self.step_list.clear()
        self.clear_step_panel()
        self.request("batch_detail", f"/api/batches/{batch_id}")

    def clear_step_panel(self):
        while self.step_detail_layout.count():
            item = self.step_detail_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def render_selected_step(self, row):
        steps = self.current_batch.get("steps", [])
        if row < 0 or row >= len(steps):
            return
        step = steps[row]
        self.clear_step_panel()
        self.step_inputs = {}
        title = QLabel(step.get("title", "Шаг"))
        title.setWordWrap(True)
        title.setStyleSheet("font-size: 21px; font-weight: bold;")
        self.step_detail_layout.addWidget(title)
        self.step_detail_layout.addWidget(QLabel(f"Тип операции: {step.get('step_type', '—')}"))
        instructions = QLabel(step.get("instructions", "Инструкции не заданы"))
        instructions.setWordWrap(True)
        instructions.setStyleSheet(f"background: {PALE_BLUE}; padding: 12px; color: {DARK_BLUE};")
        self.step_detail_layout.addWidget(instructions)
        self.step_detail_layout.addWidget(QLabel("Параметры и фактические значения"))

        planned = step.get("planned") or {}
        actual = step.get("actual") or {}
        for key, spec in planned.items():
            spec = spec if isinstance(spec, dict) else {}
            unit = spec.get("unit", "")
            label_text = (
                f"{spec.get('label', key)}\n"
                f"Норма: {spec.get('min', '—')} – {spec.get('max', '—')} {unit}"
            )
            row_widget = QWidget()
            row_layout = QVBoxLayout(row_widget)
            row_layout.setContentsMargins(0, 4, 0, 8)
            label = QLabel(label_text)
            label.setWordWrap(True)
            label.setMinimumWidth(200)
            label.setStyleSheet("font-weight: 600;")
            row_layout.addWidget(label)
            if step.get("status") == "in_progress":
                control = QDoubleSpinBox()
                control.setDecimals(4)
                control.setRange(-1_000_000_000, 1_000_000_000)
                value = actual.get(key, spec.get("target", 0))
                control.setValue(float(value if value is not None else 0))
                control.setMinimumWidth(180)
                self.step_inputs[key] = control
                row_layout.addWidget(control, alignment=Qt.AlignmentFlag.AlignLeft)
                if unit:
                    row_layout.addWidget(QLabel(unit))
            else:
                value = actual.get(key, "—")
                actual_label = QLabel(f"Факт: {value} {unit}".strip())
                actual_label.setWordWrap(True)
                row_layout.addWidget(actual_label)
            row_widget.setStyleSheet(f"background: white; border: 1px solid #e2e8f0; border-radius: 7px;")
            self.step_detail_layout.addWidget(row_widget)

        status = step.get("status")
        if status == "pending":
            action = QPushButton("Начать шаг")
            action.setObjectName("primary")
            action.clicked.connect(lambda: self.start_step(step["id"]))
            self.step_detail_layout.addWidget(action, alignment=Qt.AlignmentFlag.AlignLeft)
        elif status == "in_progress":
            action = QPushButton("Завершить шаг и сохранить измерения")
            action.setObjectName("primary")
            action.clicked.connect(lambda: self.complete_step(step["id"]))
            self.step_detail_layout.addWidget(action, alignment=Qt.AlignmentFlag.AlignLeft)
        elif status == "completed":
            done = QLabel("Шаг завершён")
            done.setStyleSheet("color: #15803d; font-weight: bold;")
            self.step_detail_layout.addWidget(done)
        else:
            self.step_detail_layout.addWidget(QLabel(f"Статус шага: {status}"))
        self.step_detail_layout.addStretch()

    def start_step(self, step_id):
        if self.current_batch_id:
            self.request("step_action", f"/api/batches/{self.current_batch_id}/steps/{step_id}/start", "POST")

    def complete_step(self, step_id):
        if not self.current_batch_id:
            return
        actual = {key: control.value() for key, control in self.step_inputs.items()}
        self.request("step_action", f"/api/batches/{self.current_batch_id}/steps/{step_id}/complete", "POST", {"actual": actual})

    def submit_issue(self):
        batch_id = self.issue_batch.currentData()
        description = self.issue_description.toPlainText().strip()
        if not batch_id:
            QMessageBox.information(self, "Нет активных партий", "Сначала должна появиться активная партия.")
            return
        if len(description) < 5:
            QMessageBox.warning(self, "Проверьте описание", "Опишите проблему минимум пятью символами.")
            return
        self.request("issue_created", "/api/issues", "POST", {
            "batch_id": batch_id,
            "category": self.issue_category.currentData(),
            "severity": self.issue_severity.currentData(),
            "description": description,
        })

    def handle_success(self, key, data):
        if key == "login":
            response = data if isinstance(data, dict) else {}
            self.token = response.get("access_token")
            self.user = response.get("user", {})
            if not self.token:
                self.login_button.setEnabled(True)
                self.login_message.setText("Сервер не вернул токен авторизации")
                return
            self.show_app()
            return
        if key == "dashboard" and isinstance(data, dict):
            for name, label in self.stats_labels.items():
                label.setText(str(data.get(name, 0)))
            self.fill_table(self.tables["overview_events"], self.event_rows(data.get("latest_events", []), False))
        elif key == "batches" and isinstance(data, list):
            table = self.tables["batches"]
            self.fill_table(table, self.batch_rows(data))
            for index, batch in enumerate(data):
                table.item(index, 0).setData(Qt.ItemDataRole.UserRole, batch.get("id"))
        elif key == "equipment" and isinstance(data, list):
            rows = []
            for item in data:
                readings = []
                for name, value in (item.get("telemetry") or {}).items():
                    if name == "zones" and isinstance(value, list):
                        readings.append("Зоны: " + ", ".join(f"{zone} °C" for zone in value))
                    elif isinstance(value, dict):
                        readings.append(f'{name}: {value.get("value", "—")} {value.get("unit", "")} (цель {value.get("target", "—")})')
                state = "Работает" if item.get("state") == "running" else str(item.get("state", "—"))
                rows.append([item.get("name", "—"), item.get("line", "—"), state, "; ".join(readings)])
            self.fill_table(self.tables["equipment"], rows)
        elif key == "events" and isinstance(data, list):
            self.fill_table(self.tables["events"], self.event_rows(data, True))
        elif key == "batch_detail" and isinstance(data, dict):
            self.show_batch(data)
        elif key == "step_action":
            QMessageBox.information(self, "Сохранено", "Действие по шагу выполнено.")
            if self.current_batch_id:
                self.request("batch_detail", f"/api/batches/{self.current_batch_id}")
            self.refresh_overview()
        elif key == "issue_batches" and isinstance(data, list):
            self.issue_batch.clear()
            for batch in data:
                self.issue_batch.addItem(f'{batch.get("number", "—")} · {batch.get("product_name", "—")}', batch.get("id"))
            if not data:
                self.issue_batch.addItem("Нет активных партий", None)
        elif key == "issue_created":
            self.issue_description.clear()
            QMessageBox.information(self, "Сообщение отправлено", "Проблема передана мастеру смены.")
            self.refresh_overview()

    def show_batch(self, batch):
        self.current_batch = batch
        status = STATUS_LABELS.get(batch.get("status"), batch.get("status", "—"))
        steps = batch.get("steps", [])
        self.program_header.setText(
            f'{batch.get("number", "")} · {batch.get("product_name", "")} · '
            f'{batch.get("product_code", "")} · {batch.get("line", "")}\n'
            f'Статус: {status} · Выполнено шагов: '
            f'{sum(step.get("status") == "completed" for step in steps)} из {len(steps)}'
        )
        self.step_list.blockSignals(True)
        self.step_list.clear()
        for step in steps:
            step_status = STATUS_LABELS.get(step.get("status"), step.get("status", "—"))
            item = QListWidgetItem(f'{step.get("sequence", "")}. {step.get("title", "")} — {step_status}')
            item.setData(Qt.ItemDataRole.UserRole, step.get("id"))
            self.step_list.addItem(item)
        active_index = next((i for i, step in enumerate(steps) if step.get("status") == "in_progress"), None)
        if active_index is None:
            active_index = next((i for i, step in enumerate(steps) if step.get("status") == "pending"), None)
        if active_index is None and steps:
            active_index = len(steps) - 1
        if active_index is not None:
            self.step_list.setCurrentRow(active_index)
        self.step_list.blockSignals(False)
        if active_index is not None:
            self.render_selected_step(active_index)
        else:
            self.clear_step_panel()
            label = QLabel("Для партии не настроены технологические шаги.")
            label.setWordWrap(True)
            self.step_detail_layout.addWidget(label)

    @staticmethod
    def batch_rows(batches):
        rows = []
        for batch in batches:
            status = STATUS_LABELS.get(batch.get("status"), batch.get("status", "—"))
            progress = f'{batch.get("completed_steps", 0)} из {batch.get("total_steps", 0)}'
            rows.append([batch.get("number", "—"), batch.get("product_name", "—"), batch.get("line", "—"), status, progress])
        return rows

    @staticmethod
    def event_rows(events, include_actor):
        rows = []
        for event in events:
            created = str(event.get("created_at", "—")).replace("T", " ")[:16]
            row = [created, event.get("batch_number", "—"), event.get("message", "—")]
            if include_actor:
                row.append(event.get("actor", "—"))
            rows.append(row)
        return rows

    def handle_error(self, key, message, status_code):
        if key == "login":
            self.login_button.setEnabled(True)
            self.login_message.setText(message)
            return
        if status_code == 401:
            QMessageBox.warning(self, "Сеанс завершён", "Войдите в систему ещё раз.")
            self.logout()
            return
        QMessageBox.warning(self, "Ошибка API", message)
        if key in {"step_action", "batch_detail"} and self.current_batch_id:
            self.request("batch_detail", f"/api/batches/{self.current_batch_id}")


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = CeramixWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
