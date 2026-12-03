"""Simple PyQt6 desktop demo for Ceramix — API-connected client."""

import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
    QMessageBox, QPushButton, QStackedWidget, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

BLUE = "#2563eb"
DARK_BLUE = "#173b72"
PALE_BLUE = "#eff6ff"
TEXT = "#1e293b"
MUTED = "#64748b"
API_URL = os.getenv("CERAMIX_API_URL", "http://127.0.0.1:8000").rstrip("/")


class ApiWorker(QThread):
    succeeded = pyqtSignal(str, object)
    failed = pyqtSignal(str, str)

    def __init__(self, key: str, path: str, method: str = "GET", payload: dict | None = None, token: str | None = None) -> None:
        super().__init__()
        self.key, self.path, self.method = key, path, method
        self.payload, self.token = payload, token

    def run(self) -> None:
        headers = {"Accept": "application/json"}
        body = None
        if self.payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(self.payload).encode("utf-8")
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        try:
            request = Request(f"{API_URL}{self.path}", data=body, headers=headers, method=self.method)
            with urlopen(request, timeout=10) as response:
                raw = response.read()
            result = json.loads(raw.decode("utf-8")) if raw else {}
            self.succeeded.emit(self.key, result)
        except HTTPError as error:
            try:
                message = json.loads(error.read().decode("utf-8")).get("detail", str(error))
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
        self.token = None
        self.user = {}
        self.workers = set()
        self.tables = {}
        self.stats_labels = {}
        self.setStyleSheet(f"""
            QWidget {{ color: {TEXT}; font-family: Arial; font-size: 14px; }}
            QMainWindow {{ background: #f3f6fb; }}
            QFrame#sidebar {{ background: white; border-right: 1px solid #e2e8f0; }}
            QPushButton#nav {{ text-align: left; padding: 11px 14px; border: 0; border-radius: 7px; color: #334155; background: transparent; }}
            QPushButton#nav:hover {{ background: {PALE_BLUE}; color: {BLUE}; }}
            QPushButton#primary {{ color: white; background: {BLUE}; border: 0; border-radius: 7px; padding: 9px 16px; font-weight: bold; }}
            QLineEdit {{ background: white; border: 1px solid #cbd5e1; border-radius: 7px; padding: 9px; }}
            QTableWidget {{ background: white; border: 1px solid #e2e8f0; border-radius: 8px; gridline-color: #edf2f7; }}
            QHeaderView::section {{ background: {PALE_BLUE}; color: {DARK_BLUE}; padding: 9px; border: 0; font-weight: bold; }}
        """)

        root = QWidget()
        self.setCentralWidget(root)
        self.root_layout = QHBoxLayout(root)
        self.root_layout.setContentsMargins(0, 0, 0, 0)
        self.root_layout.setSpacing(0)
        self.show_login()

    def clear_root(self) -> None:
        while self.root_layout.count():
            item = self.root_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def show_login(self) -> None:
        self.clear_root()
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.addStretch()
        card = QFrame()
        card.setMaximumWidth(440)
        card_layout = QVBoxLayout(card)
        title = QLabel("Ceramix")
        title.setStyleSheet(f"font-size: 28px; font-weight: bold; color: {BLUE};")
        self.username_input = QLineEdit("operator")
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Пароль")
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.login_message = QLabel(f"API: {API_URL}")
        self.login_message.setStyleSheet(f"color: {MUTED};")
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

    def show_app(self) -> None:
        self.clear_root()
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(220)
        side_layout = QVBoxLayout(sidebar)
        brand = QLabel("Ceramix")
        brand.setStyleSheet(f"font-size: 24px; font-weight: bold; color: {BLUE}; padding: 10px;")
        side_layout.addWidget(brand)

        self.pages = QStackedWidget()
        self.pages.addWidget(self.create_overview_page())
        self.pages.addWidget(self.create_equipment_page())
        self.pages.addWidget(self.create_events_page())

        for index, title in enumerate(("Обзор цеха", "Оборудование", "Журнал событий")):
            button = QPushButton(title)
            button.setObjectName("nav")
            button.clicked.connect(lambda checked=False, page=index: self.open_page(page))
            side_layout.addWidget(button)

        side_layout.addStretch()
        logout = QPushButton("Выйти")
        logout.setObjectName("nav")
        logout.clicked.connect(self.logout)
        side_layout.addWidget(logout)
        self.root_layout.addWidget(sidebar)
        self.root_layout.addWidget(self.pages, 1)
        self.refresh_all()

    def page_layout(self, title: str, subtitle: str) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(30, 26, 30, 26)
        layout.setSpacing(14)
        title_label = QLabel(title)
        title_label.setStyleSheet("font-size: 26px; font-weight: bold;")
        subtitle_label = QLabel(subtitle)
        subtitle_label.setStyleSheet(f"color: {MUTED};")
        layout.addWidget(title_label)
        layout.addWidget(subtitle_label)
        return page, layout

    @staticmethod
    def make_table(headers: list[str]) -> QTableWidget:
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setAlternatingRowColors(False)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setStretchLastSection(True)
        return table

    @staticmethod
    def fill_table(table: QTableWidget, rows: list[list[str]]) -> None:
        table.setRowCount(len(rows))
        for row, values in enumerate(rows):
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                table.setItem(row, column, item)
        table.resizeColumnsToContents()

    def create_overview_page(self) -> QWidget:
        page, layout = self.page_layout("Обзор производства", "Активные партии и сводка смены")
        cards = QHBoxLayout()
        for key, title in (("active_batches", "Активные партии"), ("attention_batches", "Нужно внимания"),
                           ("awaiting_lab", "Ожидают лабораторию"), ("completed_today", "Завершено сегодня")):
            card = QFrame()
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
        refresh.clicked.connect(self.refresh_all)
        layout.addWidget(refresh, alignment=Qt.AlignmentFlag.AlignLeft)

        layout.addWidget(QLabel("Активные партии"))
        table = self.make_table(["Номер", "Продукт", "Линия", "Статус", "Шаги"])
        self.tables["batches"] = table
        layout.addWidget(table, 1)
        return page

    def create_equipment_page(self) -> QWidget:
        page, layout = self.page_layout("Оборудование", "Телеметрия из API")
        table = self.make_table(["Оборудование", "Линия", "Состояние", "Показатели"])
        self.tables["equipment"] = table
        layout.addWidget(table, 1)
        return page

    def create_events_page(self) -> QWidget:
        page, layout = self.page_layout("Журнал событий", "Последние события производственной смены")
        table = self.make_table(["Время", "Партия", "Событие"])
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
        if not self.username_input.text().strip() or not self.password_input.text():
            self.login_message.setText("Введите логин и пароль")
            return
        self.login_button.setEnabled(False)
        self.request("login", "/api/auth/login", "POST", {
            "username": self.username_input.text().strip(),
            "password": self.password_input.text(),
        })

    def logout(self) -> None:
        self.token = None
        self.user = {}
        self.show_login()

    def open_page(self, index: int) -> None:
        self.pages.setCurrentIndex(index)
        if index == 0:
            self.refresh_all()
        elif index == 1:
            self.request("equipment", "/api/equipment")
        elif index == 2:
            self.request("events", "/api/events?limit=100")

    def refresh_all(self) -> None:
        if not self.token:
            return
        self.request("dashboard", "/api/dashboard")
        self.request("batches", "/api/batches?status=active")

    def handle_success(self, key: str, data: object) -> None:
        if key == "login":
            response = data if isinstance(data, dict) else {}
            self.token = response.get("access_token")
            self.user = response.get("user", {})
            if not self.token:
                self.login_button.setEnabled(True)
                self.login_message.setText("Сервер не вернул токен")
                return
            self.show_app()
            return

        if key == "dashboard" and isinstance(data, dict):
            for name, label in self.stats_labels.items():
                label.setText(str(data.get(name, 0)))
        elif key == "batches" and isinstance(data, list):
            names = {"in_progress": "В работе", "attention": "Нужно внимание", "queued": "В очереди", "awaiting_lab": "Ожидает лабораторию", "completed": "Завершена"}
            rows = [[item.get("number", "—"), item.get("product_name", "—"), item.get("line", "—"), names.get(item.get("status"), item.get("status", "—")), f"{item.get('completed_steps', 0)} из {item.get('total_steps', 0)}"] for item in data]
            self.fill_table(self.tables["batches"], rows)
        elif key == "equipment" and isinstance(data, list):
            rows = []
            for item in data:
                readings = []
                for name, value in item.get("telemetry", {}).items():
                    if name == "zones" and isinstance(value, list):
                        readings.append("Зоны: " + ", ".join(f"{zone} °C" for zone in value))
                    elif isinstance(value, dict):
                        readings.append(f'{name}: {value.get("value", "—")} {value.get("unit", "")}')
                rows.append([item.get("name", "—"), item.get("line", "—"), "Работает" if item.get("state") == "running" else str(item.get("state", "—")), "; ".join(readings)])
            self.fill_table(self.tables["equipment"], rows)
        elif key == "events" and isinstance(data, list):
            rows = [[str(item.get("created_at", "—")).replace("T", " ")[:16], item.get("batch_number", "—"), item.get("message", "—")] for item in data]
            self.fill_table(self.tables["events"], rows)

    def handle_error(self, key: str, message: str) -> None:
        if key == "login":
            self.login_button.setEnabled(True)
            self.login_message.setText(message)
            return
        QMessageBox.warning(self, "Ошибка API", message)


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = CeramixWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
