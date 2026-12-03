"""A small PyQt6 client for the Ceramix production API."""

import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PyQt6.QtCore import QThread, pyqtSignal, Qt
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


BLUE = "#2563eb"
DARK_BLUE = "#173b72"
PALE_BLUE = "#eff6ff"
TEXT = "#1e293b"
MUTED = "#64748b"
API_URL = os.getenv("CERAMIX_API_URL", "http://127.0.0.1:8000").rstrip("/")


class ApiWorker(QThread):
    """Run one HTTP request away from the GUI thread."""

    succeeded = pyqtSignal(str, object)
    failed = pyqtSignal(str, str)

    def __init__(self, key: str, path: str, method: str = "GET", payload: dict | None = None,
                 token: str | None = None) -> None:
        super().__init__()
        self.key = key
        self.path = path
        self.method = method
        self.payload = payload
        self.token = token

    def run(self) -> None:
        headers = {"Accept": "application/json"}
        body = None
        if self.payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(self.payload).encode("utf-8")
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        request = Request(f"{API_URL}{self.path}", data=body, headers=headers, method=self.method)
        try:
            with urlopen(request, timeout=10) as response:
                raw = response.read()
            result = json.loads(raw.decode("utf-8")) if raw else {}
            self.succeeded.emit(self.key, result)
        except HTTPError as error:
            try:
                details = json.loads(error.read().decode("utf-8"))
                message = details.get("detail", str(error))
            except (ValueError, UnicodeDecodeError):
                message = str(error)
            self.failed.emit(self.key, str(message))
        except (URLError, TimeoutError, OSError, ValueError) as error:
            self.failed.emit(self.key, f"Не удалось связаться с API: {error}")


class CeramixWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Ceramix — рабочее место оператора")
        self.resize(1100, 700)
        self.setMinimumSize(820, 560)
        self.token: str | None = None
        self.user: dict = {}
        self.workers: set[ApiWorker] = set()
        self.tables: dict[str, QTableWidget] = {}
        self.stats_labels: dict[str, QLabel] = {}
        self.setStyleSheet(
            f"""
            QWidget {{ color: {TEXT}; font-family: Arial; font-size: 14px; }}
            QMainWindow {{ background: #f3f6fb; }}
            QFrame#sidebar {{ background: white; border-right: 1px solid #e2e8f0; }}
            QPushButton#nav {{ text-align: left; padding: 11px 14px; border: 0; border-radius: 7px;
                color: #334155; background: transparent; }}
            QPushButton#nav:hover {{ background: {PALE_BLUE}; color: {BLUE}; }}
            QPushButton#primary {{ color: white; background: {BLUE}; border: 0; border-radius: 7px;
                padding: 9px 16px; font-weight: bold; }}
            QPushButton#primary:hover {{ background: #1d4ed8; }}
            QLineEdit {{ background: white; border: 1px solid #cbd5e1; border-radius: 7px; padding: 9px; }}
            QTableWidget {{ background: white; border: 1px solid #e2e8f0; border-radius: 8px;
                gridline-color: #edf2f7; }}
            QHeaderView::section {{ background: {PALE_BLUE}; color: {DARK_BLUE}; padding: 9px;
                border: 0; font-weight: bold; }}
            """
        )

        root = QWidget()
        self.setCentralWidget(root)
        self.root_layout = QHBoxLayout(root)
        self.root_layout.setContentsMargins(0, 0, 0, 0)
        self.root_layout.setSpacing(0)
        self.show_login()

    def clear_root(self) -> None:
        while self.root_layout.count():
            item = self.root_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def show_login(self) -> None:
        self.clear_root()
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.addStretch()
        card = QFrame()
        card.setMaximumWidth(440)
        card.setStyleSheet("QFrame { background: white; border: 1px solid #dbeafe; border-radius: 12px; }")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(28, 28, 28, 28)
        title = QLabel("Ceramix")
        title.setStyleSheet(f"font-size: 28px; font-weight: bold; color: {BLUE}; border: 0;")
        subtitle = QLabel("Вход в рабочее место оператора")
        subtitle.setStyleSheet(f"color: {MUTED}; border: 0;")
        self.username_input = QLineEdit("operator")
        self.username_input.setPlaceholderText("Логин")
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Пароль")
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.login_message = QLabel(f"API: {API_URL}")
        self.login_message.setWordWrap(True)
        self.login_message.setStyleSheet(f"font-size: 12px; color: {MUTED}; border: 0;")
        self.login_button = QPushButton("Войти")
        self.login_button.setObjectName("primary")
        self.login_button.clicked.connect(self.login)
        self.password_input.returnPressed.connect(self.login)
        for widget in (title, subtitle, self.username_input, self.password_input,
                       self.login_message, self.login_button):
            card_layout.addWidget(widget)
        layout.addWidget(card, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch()
        self.root_layout.addWidget(page)

    def show_app(self) -> None:
        self.clear_root()
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(220)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(16, 24, 16, 20)
        side_layout.setSpacing(8)
        brand = QLabel("Ceramix")
        brand.setStyleSheet(f"font-size: 24px; font-weight: bold; color: {BLUE}; padding: 0 8px 18px;")
        side_layout.addWidget(brand)
        section = QLabel("ПРОИЗВОДСТВО")
        section.setStyleSheet("font-size: 11px; font-weight: bold; color: #94a3b8; padding: 4px 8px;")
        side_layout.addWidget(section)

        self.pages = QStackedWidget()
        self.pages.addWidget(self.create_overview_page())
        self.pages.addWidget(self.create_batches_page())
        self.pages.addWidget(self.create_equipment_page())
        self.pages.addWidget(self.create_events_page())
        for index, title in enumerate(("Обзор цеха", "Активные партии", "Оборудование", "Журнал событий")):
            button = QPushButton(title)
            button.setObjectName("nav")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda checked=False, page=index: self.open_page(page))
            side_layout.addWidget(button)
        side_layout.addStretch()
        self.operator_label = QLabel("")
        self.operator_label.setStyleSheet("color: #475569; font-size: 12px; padding: 10px 8px;")
        side_layout.addWidget(self.operator_label)
        logout_button = QPushButton("Выйти")
        logout_button.setObjectName("nav")
        logout_button.clicked.connect(self.logout)
        side_layout.addWidget(logout_button)
        self.root_layout.addWidget(sidebar)
        self.root_layout.addWidget(self.pages, 1)
        self.set_user_label()
        self.refresh_all()

    def set_user_label(self) -> None:
        self.operator_label.setText(
            f"{self.user.get('full_name', '')}\n{self.user.get('role', '')}"
        )

    def page_layout(self, kicker: str, title: str, subtitle: str) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(30, 26, 30, 26)
        layout.setSpacing(14)
        for text, style in (
            (kicker.upper(), f"font-size: 11px; font-weight: bold; color: {BLUE}; letter-spacing: 1px;"),
            (title, "font-size: 26px; font-weight: bold;"),
            (subtitle, f"color: {MUTED};"),
        ):
            label = QLabel(text)
            label.setStyleSheet(style)
            layout.addWidget(label)
        return page, layout

    @staticmethod
    def make_table(name: str, headers: list[str]) -> QTableWidget:
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setAlternatingRowColors(True)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setStretchLastSection(True)
        table.setObjectName(name)
        return table

    @staticmethod
    def fill_table(table: QTableWidget, rows: list[list[str]]) -> None:
        table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            for column_index, text in enumerate(row):
                item = QTableWidgetItem(str(text))
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                table.setItem(row_index, column_index, item)
        table.resizeColumnsToContents()

    def create_overview_page(self) -> QWidget:
        page, layout = self.page_layout("Цех / смена", "Обзор производства", "Данные загружаются из API Ceramix")
        cards = QHBoxLayout()
        for key, title in (("active_batches", "Активные партии"), ("attention_batches", "Нужно внимания"),
                           ("awaiting_lab", "Ожидают лабораторию"), ("completed_today", "Завершено сегодня")):
            card = QFrame()
            card.setStyleSheet("QFrame { background: white; border: 1px solid #e2e8f0; border-radius: 9px; }")
            card_layout = QVBoxLayout(card)
            number = QLabel("—")
            number.setStyleSheet(f"font-size: 27px; font-weight: bold; color: {BLUE}; border: 0;")
            label = QLabel(title)
            label.setStyleSheet(f"color: {MUTED}; border: 0;")
            card_layout.addWidget(number)
            card_layout.addWidget(label)
            self.stats_labels[key] = number
            cards.addWidget(card)
        layout.addLayout(cards)
        refresh = QPushButton("Обновить данные")
        refresh.setObjectName("primary")
        refresh.clicked.connect(self.refresh_all)
        layout.addWidget(refresh, alignment=Qt.AlignmentFlag.AlignLeft)
        subheading = QLabel("Последние партии")
        subheading.setStyleSheet("font-size: 18px; font-weight: bold; margin-top: 12px;")
        layout.addWidget(subheading)
        table = self.make_table("overview", ["Номер", "Продукт", "Линия", "Статус", "Шаги"])
        self.tables["overview"] = table
        layout.addWidget(table, 1)
        return page

    def create_batches_page(self) -> QWidget:
        page, layout = self.page_layout("Производство", "Активные партии", "Список производственных партий из API")
        self.batch_search = QLineEdit()
        self.batch_search.setPlaceholderText("Поиск по номеру или продукту…")
        self.batch_search.textChanged.connect(self.filter_batches)
        layout.addWidget(self.batch_search)
        table = self.make_table("batches", ["Номер", "Продукт", "Линия", "Статус", "Шаги"])
        self.tables["batches"] = table
        layout.addWidget(table, 1)
        return page

    def create_equipment_page(self) -> QWidget:
        page, layout = self.page_layout("Производство", "Оборудование", "Телеметрия, полученная из API")
        table = self.make_table("equipment", ["Оборудование", "Линия", "Состояние", "Показатели"])
        self.tables["equipment"] = table
        layout.addWidget(table, 1)
        return page

    def create_events_page(self) -> QWidget:
        page, layout = self.page_layout("Производство", "Журнал событий", "Последние события из API")
        table = self.make_table("events", ["Время", "Партия", "Событие"])
        self.tables["events"] = table
        layout.addWidget(table, 1)
        return page

    def request(self, key: str, path: str, method: str = "GET", payload: dict | None = None) -> None:
        worker = ApiWorker(key, path, method, payload, self.token)
        self.workers.add(worker)
        worker.succeeded.connect(self.handle_success)
        worker.failed.connect(self.handle_error)
        worker.finished.connect(lambda current=worker: self.workers.discard(current))
        worker.start()

    def login(self) -> None:
        username = self.username_input.text().strip()
        password = self.password_input.text()
        if not username or not password:
            self.login_message.setText("Введите логин и пароль")
            return
        self.login_button.setEnabled(False)
        self.login_message.setText("Подключение к серверу…")
        self.request("login", "/api/auth/login", "POST", {"username": username, "password": password})

    def logout(self) -> None:
        self.token = None
        self.user = {}
        self.tables.clear()
        self.stats_labels.clear()
        self.show_login()

    def open_page(self, index: int) -> None:
        self.pages.setCurrentIndex(index)
        if index == 0:
            self.request("dashboard", "/api/dashboard")
            self.request("overview_batches", "/api/batches?status=active")
        elif index == 1:
            self.request("batches", "/api/batches?status=active")
        elif index == 2:
            self.request("equipment", "/api/equipment")
        elif index == 3:
            self.request("events", "/api/events?limit=100")

    def refresh_all(self) -> None:
        if not self.token:
            return
        self.request("dashboard", "/api/dashboard")
        self.request("overview_batches", "/api/batches?status=active")
        self.request("batches", "/api/batches?status=active")
        self.request("equipment", "/api/equipment")
        self.request("events", "/api/events?limit=100")

    def handle_success(self, key: str, data: object) -> None:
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
            self.fill_table(self.tables["events"], self.event_rows(data.get("latest_events", [])))
        elif key in {"batches", "overview_batches"} and isinstance(data, list):
            rows = self.batch_rows(data)
            if key == "batches":
                self.fill_table(self.tables["batches"], rows)
                self.filter_batches(self.batch_search.text())
            else:
                self.fill_table(self.tables["overview"], rows[:5])
        elif key == "equipment" and isinstance(data, list):
            rows = []
            for item in data:
                telemetry = item.get("telemetry", {})
                readings = []
                for name, value in telemetry.items():
                    if name == "zones" and isinstance(value, list):
                        readings.append("Зоны: " + ", ".join(f"{zone} °C" for zone in value))
                    elif isinstance(value, dict):
                        readings.append(f"{name}: {value.get('value', '—')} {value.get('unit', '')}")
                state = "Работает" if item.get("state") == "running" else str(item.get("state", "—"))
                rows.append([item.get("name", "—"), item.get("line", "—"), state, "; ".join(readings)])
            self.fill_table(self.tables["equipment"], rows)
        elif key == "events" and isinstance(data, list):
            self.fill_table(self.tables["events"], self.event_rows(data))

    @staticmethod
    def batch_rows(batches: list) -> list[list[str]]:
        status_names = {
            "in_progress": "В работе", "attention": "Нужно внимание", "queued": "В очереди",
            "awaiting_lab": "Ожидает лабораторию", "completed": "Завершена",
        }
        rows = []
        for batch in batches:
            status = status_names.get(batch.get("status"), batch.get("status", "—"))
            progress = f"{batch.get('completed_steps', 0)} из {batch.get('total_steps', 0)}"
            rows.append([batch.get("number", "—"), batch.get("product_name", "—"),
                         batch.get("line", "—"), status, progress])
        return rows

    @staticmethod
    def event_rows(events: list) -> list[list[str]]:
        rows = []
        for event in events:
            timestamp = str(event.get("created_at", "—")).replace("T", " ")[:16]
            rows.append([timestamp, event.get("batch_number", "—"), event.get("message", "—")])
        return rows

    def handle_error(self, key: str, message: str) -> None:
        if key == "login":
            self.login_button.setEnabled(True)
            self.login_message.setText(message)
            return
        if "401" in message or "не авториз" in message.casefold():
            QMessageBox.warning(self, "Сеанс завершён", "Авторизация не прошла. Войдите в систему ещё раз.")
            self.logout()
            return
        QMessageBox.warning(self, "Ошибка API", message)

    def filter_batches(self, text: str) -> None:
        table = self.tables.get("batches")
        if table is None:
            return
        query = text.casefold().strip()
        for row in range(table.rowCount()):
            matches = any(
                query in (table.item(row, column).text().casefold() if table.item(row, column) else "")
                for column in range(table.columnCount())
            )
            table.setRowHidden(row, not matches)


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = CeramixWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
