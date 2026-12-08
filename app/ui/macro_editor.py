from __future__ import annotations

from copy import deepcopy
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pynput import keyboard


class EventEditDialog(QDialog):
    """Edit the timing and parameters of one recorded input event."""

    def __init__(self, event: dict[str, Any], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit action")
        self.setMinimumWidth(390)
        self.event = deepcopy(event)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)

        self.time_input = QDoubleSpinBox()
        self.time_input.setRange(0.0, 1_000_000.0)
        self.time_input.setDecimals(3)
        self.time_input.setSingleStep(0.05)
        self.time_input.setSuffix(" s")
        self.time_input.setValue(max(0.0, float(event.get("t", 0.0))))
        form.addRow("Time", self.time_input)

        self._inputs: dict[str, Any] = {}
        event_type = str(event.get("type", "unknown"))
        form.addRow("Action", QLabel(event_type.replace("_", " ").title()))

        if event_type.startswith("mouse_"):
            self._add_integer(form, "x", "X position", event.get("x", 0), -100000, 100000)
            self._add_integer(form, "y", "Y position", event.get("y", 0), -100000, 100000)

        if event_type in ("mouse_press", "mouse_release"):
            button = QComboBox()
            for value in ("left", "right", "middle"):
                button.addItem(value.title(), value)
            current_button = str(event.get("button", "left"))
            if button.findData(current_button) < 0:
                button.addItem(current_button.title(), current_button)
            button.setCurrentIndex(max(0, button.findData(current_button)))
            self._inputs["button"] = button
            form.addRow("Mouse button", button)

        if event_type == "mouse_scroll":
            self._add_integer(form, "dx", "Horizontal scroll", event.get("dx", 0), -10000, 10000)
            self._add_integer(form, "dy", "Vertical scroll", event.get("dy", 0), -10000, 10000)

        if event_type in ("key_press", "key_release"):
            key_data = event.get("key", {})
            if not isinstance(key_data, dict):
                key_data = {"kind": "text", "value": str(key_data)}

            kind = QComboBox()
            for value in ("char", "special", "vk", "text"):
                kind.addItem(value)
            current_kind = str(key_data.get("kind", "char"))
            if kind.findText(current_kind) < 0:
                kind.addItem(current_kind)
            kind.setCurrentText(current_kind)

            value = QLineEdit(str(key_data.get("value", "")))
            self._inputs["key_kind"] = kind
            self._inputs["key_value"] = value
            form.addRow("Key format", kind)
            form.addRow("Key value", value)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _add_integer(
        self,
        form: QFormLayout,
        key: str,
        label: str,
        value: Any,
        minimum: int,
        maximum: int,
    ) -> None:
        field = QSpinBox()
        field.setRange(minimum, maximum)
        try:
            field.setValue(int(value))
        except (TypeError, ValueError):
            field.setValue(0)
        self._inputs[key] = field
        form.addRow(label, field)

    def _save(self) -> None:
        candidate = deepcopy(self.event)
        candidate["t"] = round(float(self.time_input.value()), 3)

        for key in ("x", "y", "dx", "dy"):
            if key in self._inputs:
                candidate[key] = int(self._inputs[key].value())

        if "button" in self._inputs:
            candidate["button"] = str(self._inputs["button"].currentData())

        if "key_kind" in self._inputs:
            kind = self._inputs["key_kind"].currentText().strip()
            value = self._inputs["key_value"].text()
            if not value:
                QMessageBox.warning(self, "Missing key", "Enter a key value.")
                return
            if kind == "char" and len(value) != 1:
                QMessageBox.warning(
                    self, "Invalid character", "A character key must contain exactly one character."
                )
                return
            if kind == "vk":
                try:
                    value = int(value)
                except ValueError:
                    QMessageBox.warning(self, "Invalid virtual key", "Enter a whole-number key code.")
                    return
                if not 0 <= value <= 65535:
                    QMessageBox.warning(self, "Invalid virtual key", "The key code must be between 0 and 65535.")
                    return
            if kind == "special" and getattr(keyboard.Key, value, None) is None:
                QMessageBox.warning(
                    self, "Unknown special key", f"{value!r} is not a supported special key."
                )
                return
            candidate["key"] = {"kind": kind, "value": value}

        self.event = candidate
        self.accept()


class MacroEditorDialog(QDialog):
    """A non-destructive editor for the ordered events in a saved macro."""

    def __init__(self, events: list[dict[str, Any]], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit macro actions")
        self.resize(760, 520)
        self.events = deepcopy(events)

        layout = QVBoxLayout(self)
        intro = QLabel(
            "Edit an action's timing or input values, remove unwanted actions, "
            "or change the order. Your saved macro is not changed until you save."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Time", "Action", "Details"])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 100)
        self.table.setColumnWidth(1, 170)
        self.table.cellDoubleClicked.connect(lambda _row, _column: self._edit_selected())
        layout.addWidget(self.table, 1)

        actions = QHBoxLayout()
        self.edit_button = QPushButton("Edit action")
        self.edit_button.clicked.connect(self._edit_selected)
        self.delete_button = QPushButton("Delete action")
        self.delete_button.clicked.connect(self._delete_selected)
        self.up_button = QPushButton("Move up")
        self.up_button.clicked.connect(lambda: self._move_selected(-1))
        self.down_button = QPushButton("Move down")
        self.down_button.clicked.connect(lambda: self._move_selected(1))
        for button in (self.edit_button, self.delete_button, self.up_button, self.down_button):
            actions.addWidget(button)
        actions.addStretch()
        layout.addLayout(actions)

        self.summary = QLabel()
        layout.addWidget(self.summary)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept_changes)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.table.itemSelectionChanged.connect(self._update_actions)
        self._refresh_table()
        if self.events:
            self.table.selectRow(0)

    @staticmethod
    def _details(event: dict[str, Any]) -> str:
        event_type = str(event.get("type", "unknown"))
        if event_type.startswith("mouse_"):
            details = f"x={event.get('x', 0)}, y={event.get('y', 0)}"
            if "button" in event:
                details += f", {event['button']} button"
            if event_type == "mouse_scroll":
                details += f", dx={event.get('dx', 0)}, dy={event.get('dy', 0)}"
            return details
        if event_type.startswith("key_"):
            key = event.get("key", {})
            if isinstance(key, dict):
                return f"{key.get('kind', 'key')}: {key.get('value', '')}"
            return str(key)
        return "No additional parameters"

    def _refresh_table(self, selected_row: int | None = None) -> None:
        self.table.setRowCount(len(self.events))
        for row, event in enumerate(self.events):
            values = (
                f"{float(event.get('t', 0.0)):.3f} s",
                str(event.get("type", "unknown")).replace("_", " ").title(),
                self._details(event),
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(row, column, item)
        self.summary.setText(f"{len(self.events):,} actions")
        if self.events:
            row = min(max(0, selected_row or 0), len(self.events) - 1)
            self.table.selectRow(row)
        self._update_actions()

    def _selected_row(self) -> int:
        rows = self.table.selectionModel().selectedRows()
        return rows[0].row() if rows else -1

    def _update_actions(self) -> None:
        row = self._selected_row()
        selected = 0 <= row < len(self.events)
        self.edit_button.setEnabled(selected)
        self.delete_button.setEnabled(selected)
        self.up_button.setEnabled(selected and row > 0)
        self.down_button.setEnabled(selected and row < len(self.events) - 1)

    def _edit_selected(self) -> None:
        row = self._selected_row()
        if row < 0:
            return
        dialog = EventEditDialog(self.events[row], self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        candidate_time = float(dialog.event.get("t", 0.0))
        previous_time = float(self.events[row - 1].get("t", 0.0)) if row > 0 else 0.0
        next_time = (
            float(self.events[row + 1].get("t", candidate_time))
            if row < len(self.events) - 1
            else float("inf")
        )
        if candidate_time < previous_time or candidate_time > next_time:
            QMessageBox.warning(
                self,
                "Invalid action time",
                "Keep action times in chronological order. Adjust the neighbouring actions first if needed.",
            )
            return

        self.events[row] = dialog.event
        self._refresh_table(row)

    def _delete_selected(self) -> None:
        row = self._selected_row()
        if row < 0:
            return
        del self.events[row]
        self._refresh_table(min(row, len(self.events) - 1) if self.events else None)

    def _move_selected(self, offset: int) -> None:
        row = self._selected_row()
        target = row + offset
        if row < 0 or not 0 <= target < len(self.events):
            return

        # Swap action payloads while keeping the timeline slots chronological.
        first_time = self.events[row].get("t", 0.0)
        second_time = self.events[target].get("t", 0.0)
        first = deepcopy(self.events[row])
        second = deepcopy(self.events[target])
        first["t"], second["t"] = first_time, second_time
        self.events[row], self.events[target] = second, first
        self._refresh_table(target)

    def _accept_changes(self) -> None:
        previous_time = -1.0
        for event in self.events:
            try:
                current_time = float(event.get("t", 0.0))
            except (TypeError, ValueError):
                QMessageBox.warning(self, "Invalid action", "An action has an invalid time value.")
                return
            if current_time < 0 or current_time < previous_time:
                QMessageBox.warning(
                    self, "Invalid timeline", "Action times must be non-negative and chronological."
                )
                return
            previous_time = current_time
        self.accept()
