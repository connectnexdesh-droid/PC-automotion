from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from pynput import keyboard

from app.core.player import PlaybackWorker
from app.core.recorder import InputRecorder
from app.core.storage import (
    MACRO_DIR,
    delete_macro,
    list_macros,
    load_macro,
    rename_macro,
    save_macro,
    update_macro_events,
)

from app.ui.macro_editor import MacroEditorDialog


class MainWindow(QMainWindow):
    emergency_stop_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("PC Automation")
        self.setMinimumSize(980, 680)
        self.resize(1180, 780)

        self.recorder = InputRecorder()
        self.player: PlaybackWorker | None = None
        self._playback_error = ""

        self._build_ui()
        self._apply_theme()
        self._refresh_macros()
        self._set_status("Ready to automate", "ready")
        self._update_controls()

        self._clock = QTimer(self)
        self._clock.timeout.connect(self._update_clock)
        self._clock.start(200)

        self.emergency_stop_requested.connect(self._emergency_stop)
        self._hotkeys = keyboard.GlobalHotKeys(
            {"<f12>": self._request_emergency_stop}
        )
        self._hotkeys.start()

    def _build_ui(self) -> None:
        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(218)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(22, 26, 18, 22)
        side.setSpacing(14)

        brand = QHBoxLayout()
        brand_mark = QLabel("PA")
        brand_mark.setObjectName("brandMark")
        brand_name = QLabel("PC AUTOMATION")
        brand_name.setObjectName("brandName")
        brand.addWidget(brand_mark)
        brand.addWidget(brand_name)
        brand.addStretch()
        side.addLayout(brand)

        side.addSpacing(34)
        section = QLabel("WORKSPACE")
        section.setObjectName("sideSection")
        side.addWidget(section)

        nav_dashboard = QLabel("◈   Dashboard")
        nav_dashboard.setObjectName("navActive")
        side.addWidget(nav_dashboard)

        nav_macros = QLabel("▤   My recordings")
        nav_macros.setObjectName("navItem")
        side.addWidget(nav_macros)

        side.addStretch()
        side_note = QLabel(
            "YOUR DESKTOP,\nON AUTOPILOT\n\n"
            "Record once. Replay whenever you need."
        )
        side_note.setObjectName("sideNote")
        side_note.setWordWrap(True)
        side.addWidget(side_note)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(34, 28, 34, 28)
        content_layout.setSpacing(20)

        header = QHBoxLayout()
        header_titles = QVBoxLayout()
        title = QLabel("Your automation workspace")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Capture repetitive work and replay it in seconds.")
        subtitle.setObjectName("pageSubtitle")
        header_titles.addWidget(title)
        header_titles.addWidget(subtitle)
        header.addLayout(header_titles)
        header.addStretch()

        self.status_pill = QLabel("READY")
        self.status_pill.setObjectName("statusPill")
        self.timer_label = QLabel("00:00")
        self.timer_label.setObjectName("timerLabel")
        header.addWidget(self.status_pill)
        header.addWidget(self.timer_label)
        content_layout.addLayout(header)

        hero = QFrame()
        hero.setObjectName("heroCard")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(26, 24, 26, 24)
        hero_layout.setSpacing(18)

        hero_text = QVBoxLayout()
        eyebrow = QLabel("DESKTOP AUTOMATION")
        eyebrow.setObjectName("eyebrow")
        hero_title = QLabel("Make the repetitive stuff\nhappen automatically.")
        hero_title.setObjectName("heroTitle")
        hero_description = QLabel(
            "Record mouse and keyboard actions, save them as a macro, "
            "then replay the sequence with its original timing."
        )
        hero_description.setObjectName("heroDescription")
        hero_description.setWordWrap(True)
        hero_text.addWidget(eyebrow)
        hero_text.addWidget(hero_title)
        hero_text.addWidget(hero_description)
        hero_text.addStretch()
        hero_layout.addLayout(hero_text, 1)

        hero_badge = QFrame()
        hero_badge.setObjectName("heroBadge")
        badge_layout = QVBoxLayout(hero_badge)
        badge_layout.setContentsMargins(22, 18, 22, 18)
        badge_icon = QLabel("●")
        badge_icon.setObjectName("heroDot")
        badge_caption = QLabel("LOCAL\nRECORDING")
        badge_caption.setObjectName("heroBadgeText")
        badge_layout.addWidget(badge_icon, alignment=Qt.AlignCenter)
        badge_layout.addWidget(badge_caption, alignment=Qt.AlignCenter)
        hero_layout.addWidget(hero_badge, 0)
        content_layout.addWidget(hero)

        stats = QHBoxLayout()
        stats.setSpacing(14)
        self.macro_count_value = QLabel("0")
        self.action_count_value = QLabel("0")
        self.storage_value = QLabel("LOCAL")
        stats.addWidget(
            self._stat_card("SAVED MACROS", self.macro_count_value, "Your reusable recordings")
        )
        stats.addWidget(
            self._stat_card("LATEST ACTIONS", self.action_count_value, "Events in selected macro")
        )
        stats.addWidget(
            self._stat_card("DATA STORAGE", self.storage_value, "Files stay on this PC")
        )
        content_layout.addLayout(stats)

        workspace = QHBoxLayout()
        workspace.setSpacing(16)

        recordings_card = QFrame()
        recordings_card.setObjectName("card")
        recordings_layout = QVBoxLayout(recordings_card)
        recordings_layout.setContentsMargins(20, 18, 20, 18)
        recordings_layout.setSpacing(12)

        recordings_header = QHBoxLayout()
        recordings_title = QLabel("My recordings")
        recordings_title.setObjectName("cardTitle")
        recordings_hint = QLabel("Select a macro to replay")
        recordings_hint.setObjectName("mutedText")
        recordings_header.addWidget(recordings_title)
        recordings_header.addStretch()
        recordings_header.addWidget(recordings_hint)
        recordings_layout.addLayout(recordings_header)

        self.macro_list = QListWidget()
        self.macro_list.setObjectName("macroList")
        self.macro_list.currentItemChanged.connect(self._on_selection_changed)
        recordings_layout.addWidget(self.macro_list, 1)

        list_buttons = QHBoxLayout()
        self.edit_button = QPushButton("Edit actions")
        self.edit_button.setObjectName("secondaryButton")
        self.edit_button.clicked.connect(self._edit_selected)
        self.rename_button = QPushButton("Rename")
        self.rename_button.setObjectName("secondaryButton")
        self.rename_button.clicked.connect(self._rename_selected)
        self.delete_button = QPushButton("Delete")
        self.delete_button.setObjectName("quietDangerButton")
        self.delete_button.clicked.connect(self._delete_selected)
        self.folder_button = QPushButton("Open folder")
        self.folder_button.setObjectName("secondaryButton")
        self.folder_button.clicked.connect(self._open_macro_folder)
        list_buttons.addWidget(self.edit_button)
        list_buttons.addWidget(self.rename_button)
        list_buttons.addWidget(self.delete_button)
        list_buttons.addStretch()
        list_buttons.addWidget(self.folder_button)
        recordings_layout.addLayout(list_buttons)
        workspace.addWidget(recordings_card, 3)

        controls_card = QFrame()
        controls_card.setObjectName("card")
        controls_layout = QVBoxLayout(controls_card)
        controls_layout.setContentsMargins(20, 18, 20, 18)
        controls_layout.setSpacing(12)

        controls_title = QLabel("Automation controls")
        controls_title.setObjectName("cardTitle")
        controls_subtitle = QLabel("Record a new workflow or replay a saved one.")
        controls_subtitle.setObjectName("mutedText")
        controls_subtitle.setWordWrap(True)
        controls_layout.addWidget(controls_title)
        controls_layout.addWidget(controls_subtitle)

        self.record_button = QPushButton("●   Start recording")
        self.record_button.setObjectName("primaryButton")
        self.record_button.setMinimumHeight(44)
        self.record_button.clicked.connect(self._start_recording)
        controls_layout.addWidget(self.record_button)

        self.play_button = QPushButton("▶   Play selected")
        self.play_button.setObjectName("playButton")
        self.play_button.setMinimumHeight(42)
        self.play_button.clicked.connect(self._play_selected)
        controls_layout.addWidget(self.play_button)

        transport = QHBoxLayout()
        self.pause_button = QPushButton("Pause")
        self.pause_button.setObjectName("secondaryButton")
        self.pause_button.clicked.connect(self._pause_resume)
        self.stop_button = QPushButton("■   Stop")
        self.stop_button.setObjectName("stopButton")
        self.stop_button.clicked.connect(self._stop_action)
        transport.addWidget(self.pause_button)
        transport.addWidget(self.stop_button)
        controls_layout.addLayout(transport)

        controls_layout.addSpacing(4)
        speed_row = QHBoxLayout()
        speed_label = QLabel("Playback speed")
        speed_label.setObjectName("fieldLabel")
        self.speed_combo = QComboBox()
        self.speed_combo.addItem("0.5x", 0.5)
        self.speed_combo.addItem("1.0x", 1.0)
        self.speed_combo.addItem("1.5x", 1.5)
        self.speed_combo.addItem("2.0x", 2.0)
        self.speed_combo.setCurrentIndex(1)
        speed_row.addWidget(speed_label)
        speed_row.addStretch()
        speed_row.addWidget(self.speed_combo)
        controls_layout.addLayout(speed_row)

        repeat_row = QHBoxLayout()
        repeat_label = QLabel("Repeat count")
        repeat_label.setObjectName("fieldLabel")
        self.repeat_spin = QSpinBox()
        self.repeat_spin.setRange(1, 999)
        self.repeat_spin.setValue(1)
        repeat_row.addWidget(repeat_label)
        repeat_row.addStretch()
        repeat_row.addWidget(self.repeat_spin)
        controls_layout.addLayout(repeat_row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setObjectName("playbackProgress")
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        controls_layout.addWidget(self.progress_bar)

        self.progress_label = QLabel("Ready when you are.")
        self.progress_label.setObjectName("mutedText")
        self.progress_label.setWordWrap(True)
        controls_layout.addWidget(self.progress_label)

        controls_layout.addStretch()
        emergency_hint = QLabel("Emergency stop: F12")
        emergency_hint.setObjectName("emergencyHint")
        controls_layout.addWidget(emergency_hint)

        workspace.addWidget(controls_card, 2)
        content_layout.addLayout(workspace, 1)

        privacy = QLabel(
            "PRIVACY FIRST  •  Keyboard input may include sensitive text. "
            "Record only when you intend to capture it. Macros are saved locally."
        )
        privacy.setObjectName("privacyNote")
        privacy.setWordWrap(True)
        content_layout.addWidget(privacy)

        root_layout.addWidget(sidebar)
        root_layout.addWidget(content, 1)
        self.setCentralWidget(root)

    def _stat_card(self, heading: str, value: QLabel, note: str) -> QFrame:
        card = QFrame()
        card.setObjectName("statCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 14, 18, 14)
        label = QLabel(heading)
        label.setObjectName("statHeading")
        value.setObjectName("statValue")
        note_label = QLabel(note)
        note_label.setObjectName("mutedText")
        layout.addWidget(label)
        layout.addWidget(value)
        layout.addWidget(note_label)
        return card

    def _apply_theme(self) -> None:
        self.setStyleSheet(
            """
            QWidget {
                color: #17243b;
                font-family: "Segoe UI";
                font-size: 10pt;
            }
            QMainWindow, QWidget#qt_central_widget { background: #f4f7fb; }
            QFrame#sidebar { background: #ffffff; border-right: 1px solid #e7edf5; }
            QLabel#brandMark {
                background: #e8f1ff; color: #2463d3; border-radius: 11px;
                min-width: 36px; max-width: 36px; min-height: 36px; max-height: 36px;
                font-size: 11pt; font-weight: 800; qproperty-alignment: AlignCenter;
            }
            QLabel#brandName { color: #1d2d49; font-size: 9pt; font-weight: 800; letter-spacing: 1px; }
            QLabel#sideSection { color: #9aa8ba; font-size: 8pt; font-weight: 700; letter-spacing: 1px; }
            QLabel#navActive {
                background: #edf4ff; color: #245fca; border-radius: 9px;
                padding: 11px 12px; font-weight: 700;
            }
            QLabel#navItem { color: #78869b; padding: 10px 12px; }
            QLabel#sideNote { color: #8c9bb0; font-size: 9pt; line-height: 1.4; }
            QLabel#pageTitle { color: #1b2a43; font-size: 21pt; font-weight: 750; }
            QLabel#pageSubtitle, QLabel#mutedText { color: #8492a7; font-size: 9pt; }
            QLabel#statusPill {
                background: #e8f7ef; color: #16814a; border-radius: 11px;
                padding: 7px 12px; font-size: 8pt; font-weight: 800;
            }
            QLabel#timerLabel { color: #62728a; font-size: 11pt; font-weight: 700; min-width: 52px; }
            QFrame#heroCard {
                background: #eaf2ff; border: 1px solid #dce8fb; border-radius: 16px;
            }
            QLabel#eyebrow { color: #4776c5; font-size: 8pt; font-weight: 800; letter-spacing: 1.4px; }
            QLabel#heroTitle { color: #1d3152; font-size: 20pt; font-weight: 750; }
            QLabel#heroDescription { color: #607492; font-size: 9pt; }
            QFrame#heroBadge {
                background: #ffffff; border: 1px solid #dce8fb; border-radius: 14px;
                min-width: 108px; max-width: 108px;
            }
            QLabel#heroDot { color: #2f73df; font-size: 22pt; }
            QLabel#heroBadgeText { color: #61748f; font-size: 8pt; font-weight: 800; letter-spacing: 1px; }
            QFrame#statCard, QFrame#card {
                background: #ffffff; border: 1px solid #e8edf4; border-radius: 13px;
            }
            QLabel#statHeading { color: #91a0b4; font-size: 8pt; font-weight: 800; letter-spacing: 1px; }
            QLabel#statValue { color: #20314d; font-size: 20pt; font-weight: 750; }
            QLabel#cardTitle { color: #20314d; font-size: 12pt; font-weight: 750; }
            QListWidget#macroList {
                background: #fbfcfe; border: 1px solid #edf1f6; border-radius: 9px;
                padding: 5px; outline: none;
            }
            QListWidget#macroList::item {
                background: #ffffff; border: 1px solid #edf1f6; border-radius: 8px;
                padding: 12px 10px; margin: 3px; color: #31415b;
            }
            QListWidget#macroList::item:selected {
                background: #edf4ff; border: 1px solid #b9d1fb; color: #205fc5;
            }
            QPushButton {
                border: 1px solid #e2e9f2; border-radius: 8px; padding: 9px 12px;
                background: #ffffff; color: #52637d; font-weight: 650;
            }
            QPushButton:hover { background: #f3f7fd; }
            QPushButton:disabled { color: #b5bfcd; background: #f5f7fa; }
            QPushButton#primaryButton {
                background: #2869d7; color: #ffffff; border: 1px solid #2869d7;
                font-weight: 750;
            }
            QPushButton#primaryButton:hover { background: #1e5dc8; }
            QPushButton#playButton {
                background: #eaf7ef; color: #17814a; border: 1px solid #d5efdf;
                font-weight: 750;
            }
            QPushButton#playButton:hover { background: #def3e7; }
            QPushButton#stopButton {
                background: #fff3f1; color: #c54a40; border: 1px solid #f5dfdc;
            }
            QPushButton#quietDangerButton { color: #c45a51; background: #fffafa; }
            QLabel#fieldLabel { color: #687992; font-size: 9pt; font-weight: 650; }
            QComboBox, QSpinBox {
                background: #fbfcfe; border: 1px solid #e4eaf2; border-radius: 7px;
                padding: 6px 8px; min-width: 76px; color: #33445f;
            }
            QProgressBar#playbackProgress {
                background: #edf1f6; border: none; border-radius: 4px; min-height: 7px; max-height: 7px;
            }
            QProgressBar#playbackProgress::chunk { background: #3679df; border-radius: 4px; }
            QLabel#emergencyHint { color: #a0acbc; font-size: 8pt; }
            QLabel#privacyNote { color: #8795a9; font-size: 8pt; padding: 4px 2px; }
            """
        )

    def _window_screen_rect(self) -> tuple[int, int, int, int]:
        rect = self.frameGeometry()
        return (rect.left(), rect.top(), rect.right(), rect.bottom())

    def _set_status(self, message: str, mode: str = "ready") -> None:
        self.status_pill.setText(message.upper())
        colors = {
            "ready": ("#e8f7ef", "#16814a"),
            "recording": ("#fff0ef", "#c4473d"),
            "playing": ("#edf4ff", "#2869d7"),
            "paused": ("#fff7e8", "#a36a12"),
            "stopping": ("#f0f2f5", "#6f7d91"),
        }
        background, foreground = colors.get(mode, colors["ready"])
        self.status_pill.setStyleSheet(
            f"background:{background}; color:{foreground}; border-radius:11px; "
            "padding:7px 12px; font-size:8pt; font-weight:800;"
        )

    def _refresh_macros(self) -> None:
        selected_path = self._selected_macro_path()
        self.macro_list.clear()
        macros = list_macros()

        for path in macros:
            try:
                macro = load_macro(path)
            except Exception:
                continue
            name = str(macro.get("name", path.stem))
            count = int(macro.get("event_count", len(macro["events"])))
            duration = float(macro.get("duration", 0.0))
            item = QListWidgetItem(
                f"{name}\n{count:,} actions   •   {duration:.1f} seconds"
            )
            item.setData(Qt.UserRole, str(path))
            self.macro_list.addItem(item)
            if selected_path and Path(selected_path) == path:
                self.macro_list.setCurrentItem(item)

        self.macro_count_value.setText(str(len(macros)))
        self._on_selection_changed(self.macro_list.currentItem(), None)

    def _selected_macro_path(self) -> str | None:
        item = self.macro_list.currentItem() if hasattr(self, "macro_list") else None
        return str(item.data(Qt.UserRole)) if item else None

    def _on_selection_changed(
        self,
        current: QListWidgetItem | None,
        _previous: QListWidgetItem | None,
    ) -> None:
        if current is None:
            self.action_count_value.setText("0")
        else:
            try:
                macro = load_macro(current.data(Qt.UserRole))
                self.action_count_value.setText(f"{int(macro.get('event_count', 0)):,}")
            except Exception:
                self.action_count_value.setText("—")
        self._update_controls()

    def _update_controls(self) -> None:
        recording = self.recorder.is_running
        playing = self.player is not None and self.player.isRunning()
        busy = recording or playing
        self.record_button.setEnabled(not busy)
        self.play_button.setEnabled(not busy and self._selected_macro_path() is not None)
        self.pause_button.setEnabled(busy)
        self.stop_button.setEnabled(busy)
        self.edit_button.setEnabled(not busy and self._selected_macro_path() is not None)
        self.rename_button.setEnabled(not busy and self._selected_macro_path() is not None)
        self.delete_button.setEnabled(not busy and self._selected_macro_path() is not None)
        self.speed_combo.setEnabled(not busy)
        self.repeat_spin.setEnabled(not busy)

        if recording:
            self.pause_button.setText("Resume" if self.recorder.is_paused else "Pause")
        elif playing and self.player is not None:
            self.pause_button.setText("Resume" if self.player.is_paused else "Pause")
        else:
            self.pause_button.setText("Pause")

    def _start_recording(self) -> None:
        answer = QMessageBox.warning(
            self,
            "Before you record",
            "Keyboard recording can capture passwords, private messages and other "
            "sensitive text.\n\nOnly record applications and sessions you control. "
            "Your macro will be saved locally on this PC.\n\nStart recording now?",
            QMessageBox.Yes | QMessageBox.Cancel,
            QMessageBox.Cancel,
        )
        if answer != QMessageBox.Yes:
            return

        try:
            self.recorder.start(ignore_rect=self._window_screen_rect())
        except Exception as exc:
            QMessageBox.critical(self, "Could not start recording", str(exc))
            return

        self.progress_label.setText("Recording mouse and keyboard actions…")
        self.progress_bar.setValue(0)
        self._set_status("Recording", "recording")
        self._update_controls()

    def _pause_resume(self) -> None:
        if self.recorder.is_running:
            if self.recorder.is_paused:
                self.recorder.resume()
                self._set_status("Recording", "recording")
                self.progress_label.setText("Recording resumed.")
            else:
                self.recorder.pause()
                self._set_status("Paused", "paused")
                self.progress_label.setText("Recording paused. No input is being captured.")
        elif self.player is not None and self.player.isRunning():
            if self.player.is_paused:
                self.player.resume()
                self._set_status("Playing", "playing")
                self.progress_label.setText("Playback resumed.")
            else:
                self.player.pause()
                self._set_status("Paused", "paused")
                self.progress_label.setText("Playback paused.")
        self._update_controls()

    def _stop_action(self) -> None:
        if self.recorder.is_running:
            self._finish_recording()
        elif self.player is not None and self.player.isRunning():
            self._set_status("Stopping", "stopping")
            self.progress_label.setText("Stopping playback…")
            self.player.stop()
            self._update_controls()

    def _finish_recording(self) -> None:
        result = self.recorder.stop()
        events = result["events"]
        duration = float(result["duration"])

        if events:
            name = datetime.now().strftime("Recording %Y-%m-%d %H-%M-%S")
            try:
                path = save_macro(name, events, duration)
                self._refresh_macros()
                for index in range(self.macro_list.count()):
                    item = self.macro_list.item(index)
                    if item.data(Qt.UserRole) == str(path):
                        self.macro_list.setCurrentItem(item)
                        break
                self.progress_label.setText(
                    f"Saved {len(events):,} actions to {path.name}"
                )
            except Exception as exc:
                QMessageBox.critical(self, "Could not save recording", str(exc))
        else:
            self.progress_label.setText("No actions were captured. Nothing was saved.")

        self.timer_label.setText("00:00")
        self._set_status("Ready to automate", "ready")
        self._update_controls()

    def _play_selected(self) -> None:
        path = self._selected_macro_path()
        if not path:
            QMessageBox.information(
                self, "Select a recording", "Choose a macro from My recordings first."
            )
            return

        try:
            macro = load_macro(path)
        except Exception as exc:
            QMessageBox.critical(self, "Could not load macro", str(exc))
            return

        events = macro["events"]
        if not events:
            QMessageBox.information(
                self, "Empty macro", "This recording has no actions to replay."
            )
            return

        self._playback_error = ""
        speed = float(self.speed_combo.currentData())
        repeat = int(self.repeat_spin.value())
        self.player = PlaybackWorker(events, speed=speed, repeat=repeat)
        self.player.progress.connect(self._on_playback_progress)
        self.player.failed.connect(self._on_playback_failed)
        self.player.completed.connect(self._on_playback_completed)
        self.progress_bar.setRange(0, len(events) * repeat)
        self.progress_bar.setValue(0)
        self.progress_label.setText(
            f"Playing {macro.get('name', 'macro')} at {speed:g}x · {repeat} time(s)."
        )
        self._set_status("Playing", "playing")
        self.player.start()
        self._update_controls()

    def _on_playback_progress(self, current: int, total: int) -> None:
        self.progress_bar.setRange(0, max(1, total))
        self.progress_bar.setValue(current)
        self.progress_label.setText(f"Replaying actions: {current:,} / {total:,}")

    def _on_playback_failed(self, message: str) -> None:
        self._playback_error = message

    def _on_playback_completed(self) -> None:
        if self.player is not None:
            self.player.wait(500)
            self.player = None
        self._set_status("Ready to automate", "ready")
        if self._playback_error:
            self.progress_label.setText(self._playback_error)
            QMessageBox.warning(self, "Playback issue", self._playback_error)
            self._playback_error = ""
        else:
            self.progress_label.setText("Playback finished.")
        self._update_controls()

    def _update_clock(self) -> None:
        if self.recorder.is_running:
            self.recorder.set_ignore_rect(self._window_screen_rect())
            seconds = int(self.recorder.elapsed)
            self.timer_label.setText(f"{seconds // 60:02d}:{seconds % 60:02d}")
        elif self.player is None or not self.player.isRunning():
            self.timer_label.setText("00:00")

    def _edit_selected(self) -> None:
        path = self._selected_macro_path()
        if not path:
            return
        try:
            macro = load_macro(path)
            dialog = MacroEditorDialog(macro.get("events", []), self)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            update_macro_events(path, dialog.events)
            self._refresh_macros()
            self.progress_label.setText(
                f"Saved {len(dialog.events):,} edited actions."
            )
        except Exception as exc:
            QMessageBox.critical(self, "Could not edit macro", str(exc))

    def _rename_selected(self) -> None:
        path = self._selected_macro_path()
        if not path:
            return
        try:
            macro = load_macro(path)
            current_name = str(macro.get("name", Path(path).stem))
            new_name, accepted = QInputDialog.getText(
                self, "Rename recording", "Recording name:", text=current_name
            )
            if accepted and new_name.strip():
                rename_macro(path, new_name)
                self._refresh_macros()
                self.progress_label.setText("Recording renamed.")
        except Exception as exc:
            QMessageBox.critical(self, "Rename failed", str(exc))

    def _delete_selected(self) -> None:
        path = self._selected_macro_path()
        if not path:
            return
        answer = QMessageBox.question(
            self,
            "Delete recording",
            "Delete this saved macro? This cannot be undone.",
            QMessageBox.Yes | QMessageBox.Cancel,
            QMessageBox.Cancel,
        )
        if answer == QMessageBox.Yes:
            try:
                delete_macro(path)
                self._refresh_macros()
                self.progress_label.setText("Recording deleted.")
            except Exception as exc:
                QMessageBox.critical(self, "Delete failed", str(exc))

    def _open_macro_folder(self) -> None:
        MACRO_DIR.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(MACRO_DIR)))

    def _request_emergency_stop(self) -> None:
        self.emergency_stop_requested.emit()

    def _emergency_stop(self) -> None:
        if self.recorder.is_running:
            self._finish_recording()
            self.progress_label.setText("Emergency stop used. Recording saved.")
        elif self.player is not None and self.player.isRunning():
            self.player.stop()
            self._set_status("Stopping", "stopping")
            self.progress_label.setText("Emergency stop requested.")
            self._update_controls()

    def closeEvent(self, event) -> None:
        if self.recorder.is_running:
            self._finish_recording()
        if self.player is not None and self.player.isRunning():
            self.player.stop()
            self.player.wait(1500)
        try:
            self._hotkeys.stop()
            self._hotkeys.join(timeout=1.0)
        except Exception:
            pass
        event.accept()
