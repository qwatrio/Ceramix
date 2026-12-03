"""A small PyQt6 desktop demo for the Ceramix production floor."""

import sys
from datetime import datetime

from PyQt6.QtCore import Qt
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

BATCHES = [
    ["PL-2026-0842", "Гранит Ривьера", "Линия 02", "В работе", "2 из 5"],
    ["PL-2026-0843", "Урбан Стоун", "Линия 01", "Нужно внимание", "1 из 5"],
    ["PL-2026-0844", "Классик Терра", "Линия 03", "В работе", "1 из 5"],
    ["PL-2026-0841", "Гранит Ривьера", "Линия 02", "Ожидает лабораторию", "5 из 5"],
]

EQUIPMENT = [
    ["Печь обжига № 2", "Линия 02", "Работает", "1184 °C"],
    ["Пресс PH-4400", "Линия 02", "Работает", "402 бар"],
    ["Сушилка № 1", "Линия 01", "Работает", "186 °C"],
]

EVENTS = [
    ["10:42", "PL-2026-0843", "Давление пресса кратковременно превысило план"],
    ["10:18", "PL-2026-0842", "Завершён шаг «Формование»"],
    ["09:56", "PL-2026-0844", "Партия запущена на производство · Линия 03"],
]


class CeramixWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Ceramix — рабочее место оператора")
        self.resize(1100, 700)
        self.setMinimumSize(820, 560)
        self.setStyleSheet(
            f"""
            QWidget {{ color: {TEXT}; font-family: Arial; font-size: 14px; }}
            QMainWindow {{ background: #f3f6fb; }}
            QFrame#sidebar {{ background: white; border-right: 1px solid #e2e8f0; }}
            QPushButton#nav {{
                text-align: left; padding: 11px 14px; border: 0; border-radius: 7px;
                color: #334155; background: transparent;
            }}
            QPushButton#nav:hover {{ background: {PALE_BLUE}; color: {BLUE}; }}
            QPushButton#primary {{
                color: white; background: {BLUE}; border: 0; border-radius: 7px;
                padding: 9px 16px; font-weight: bold;
            }}
            QPushButton#primary:hover {{ background: #1d4ed8; }}
            QLineEdit {{ background: white; border: 1px solid #cbd5e1; border-radius: 7px; padding: 9px; }}
            QTableWidget {{ background: white; border: 1px solid #e2e8f0; border-radius: 8px; gridline-color: #edf2f7; }}
            QHeaderView::section {{ background: {PALE_BLUE}; color: {DARK_BLUE}; padding: 9px; border: 0; font-weight: bold; }}
            """
        )

        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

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
            button.clicked.connect(lambda checked=False, page=index: self.pages.setCurrentIndex(page))
            side_layout.addWidget(button)

        side_layout.addStretch()
        operator = QLabel("Алексей Смирнов\nОператор линии · смена Б")
        operator.setStyleSheet("color: #475569; font-size: 12px; padding: 10px 8px;")
        side_layout.addWidget(operator)

        layout.addWidget(sidebar)
        layout.addWidget(self.pages, 1)

    def page_layout(self, kicker: str, title: str, subtitle: str) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(30, 26, 30, 26)
        layout.setSpacing(14)
        kicker_label = QLabel(kicker.upper())
        kicker_label.setStyleSheet(f"font-size: 11px; font-weight: bold; color: {BLUE}; letter-spacing: 1px;")
        title_label = QLabel(title)
        title_label.setStyleSheet("font-size: 26px; font-weight: bold;")
        subtitle_label = QLabel(subtitle)
        subtitle_label.setStyleSheet(f"color: {MUTED};")
        layout.addWidget(kicker_label)
        layout.addWidget(title_label)
        layout.addWidget(subtitle_label)
        return page, layout

    @staticmethod
    def make_table(headers: list[str], rows: list[list[str]]) -> QTableWidget:
        table = QTableWidget(len(rows), len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setAlternatingRowColors(True)
        table.verticalHeader().setVisible(False)
        for row_index, row in enumerate(rows):
            for column_index, text in enumerate(row):
                item = QTableWidgetItem(text)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                table.setItem(row_index, column_index, item)
        table.horizontalHeader().setStretchLastSection(True)
        table.resizeColumnsToContents()
        return table

    def create_overview_page(self) -> QWidget:
        page, layout = self.page_layout(
            "Цех / смена Б", "Обзор производства", "Краткая сводка текущей смены"
        )
        cards = QHBoxLayout()
        stats = [("Активные партии", "3"), ("Нужно внимания", "1"), ("Ожидают лабораторию", "1"), ("Завершено сегодня", "2")]
        for title, value in stats:
            card = QFrame()
            card.setStyleSheet("QFrame { background: white; border: 1px solid #e2e8f0; border-radius: 9px; }")
            card_layout = QVBoxLayout(card)
            number = QLabel(value)
            number.setStyleSheet(f"font-size: 27px; font-weight: bold; color: {BLUE}; border: 0;")
            label = QLabel(title)
            label.setStyleSheet(f"color: {MUTED}; border: 0;")
            card_layout.addWidget(number)
            card_layout.addWidget(label)
            cards.addWidget(card)
        layout.addLayout(cards)

        subheading = QLabel("Последние партии")
        subheading.setStyleSheet("font-size: 18px; font-weight: bold; margin-top: 12px;")
        layout.addWidget(subheading)
        layout.addWidget(self.make_table(["Номер", "Продукт", "Линия", "Статус", "Шаги"], BATCHES[:3]), 1)
        note = QLabel("Демо-режим: данные примера отображаются локально.")
        note.setStyleSheet(f"color: {MUTED}; font-size: 12px;")
        layout.addWidget(note)
        return page

    def create_batches_page(self) -> QWidget:
        page, layout = self.page_layout("Производство", "Активные партии", "Список производственных партий на смене")
        search = QLineEdit()
        search.setPlaceholderText("Поиск по номеру или продукту…")
        table = self.make_table(["Номер", "Продукт", "Линия", "Статус", "Шаги"], BATCHES)
        search.textChanged.connect(lambda text: self.filter_table(table, text))
        layout.addWidget(search)
        layout.addWidget(table, 1)
        return page

    def create_equipment_page(self) -> QWidget:
        page, layout = self.page_layout("Производство", "Оборудование", "Текущие показатели оборудования")
        layout.addWidget(self.make_table(["Оборудование", "Линия", "Состояние", "Показатель"], EQUIPMENT), 1)
        return page

    def create_events_page(self) -> QWidget:
        page, layout = self.page_layout("Производство", "Журнал событий", "Последние события рабочей смены")
        layout.addWidget(self.make_table(["Время", "Партия", "Событие"], EVENTS), 1)
        return page

    @staticmethod
    def filter_table(table: QTableWidget, text: str) -> None:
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
