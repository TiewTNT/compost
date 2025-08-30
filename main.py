import json
import platform
import sys
import threading
import time
from typing import Callable
from rapidfuzz import fuzz

import pyautogui
import unicodedata
from PySide6.QtCore import Qt, Slot, QObject, Signal, QTimer, QThread, QSize, QPropertyAnimation, QEasingCurve, QAbstractAnimation
from PySide6.QtGui import QIcon, QAction, QFont
from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel, QVBoxLayout, QPushButton,
    QSystemTrayIcon, QMenu, QHBoxLayout, QSplitter, QGridLayout,
    QScrollArea, QSpacerItem, QDialog, QLineEdit, QComboBox, QSlider, QCheckBox,
    QSizePolicy, QFrame
)
from pynput import keyboard, mouse
from pynput.keyboard import Key, KeyCode
from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

import utils
from get_data import composes, names

import random
import re

class InvokeMethod(QObject):
    _call = Signal()

    def __init__(self, method: Callable):
        super().__init__()
        self.method = method
        self.returned = None
        self._done = threading.Event()

        # live in the GUI thread
        app = QApplication.instance()
        self.moveToThread(app.thread())
        self.setParent(app)

        # queued to GUI thread
        self._call.connect(self._execute, Qt.QueuedConnection)

        if QThread.currentThread() == app.thread():
            # already on GUI thread
            self.returned = self.method()
        else:
            self._call.emit()
            self._done.wait()  # pure Python wait; safe from any thread

    @Slot()
    def _execute(self):
        try:
            self.returned = self.method()
        finally:
            self.setParent(None)
            self._done.set()

    def value(self):
        return self.returned


def is_capslock_on():
    system = platform.system()

    if system == "Windows":
        import ctypes
        return bool(ctypes.WinDLL("User32.dll").GetKeyState(0x14) & 1)

    elif system == "Darwin":  # macOS
        try:
            import subprocess
            result = subprocess.run(['ioreg', '-r', '-n', 'IOHIDKeyboard', '-d', '1'],
                                    capture_output=True, text=True)
            return '"Caps Lock"=Yes' in result.stdout
        except Exception as e:
            print("macOS check failed:", e)
            return None

    elif system == "Linux":
        try:
            import subprocess
            xset = subprocess.run(
                ['xset', 'q'], capture_output=True, text=True)
            return 'Caps Lock:   on' in xset.stdout
        except Exception as e:
            print("Linux check failed:", e)
            return None

    else:
        print(f"Unsupported OS: {system}")
        return None


def remove_widget(widget):
    QTimer.singleShot(0, lambda: widget.setParent(None))
    QTimer.singleShot(0, widget.deleteLater)


class WatchdogEventHandler(FileSystemEventHandler, QObject):
    update_triggered = Signal()

    def __init__(self):
        super().__init__()
        self.triggered = time.time()

    def on_any_event(self, event: FileSystemEvent) -> None:
        if time.time() - self.triggered > 0.01:
            self.triggered = time.time()
            print(event)
            self.update_triggered.emit()  # This is safe


composes_dict = composes()
names_dict = names()
flattened_dict = utils.flatten_dict(composes_dict)


def update_composes():

    global composes_dict
    global names_dict

    old_composes_dict = composes_dict

    composes_dict = composes()
    names_dict = names()
    if composes_dict != old_composes_dict:
        global flattened_dict
        flattened_dict = utils.flatten_dict(composes_dict)


class EditCustom(QDialog):
    class EditCustomCompose(QWidget):
        def __init__(self, typed_character, abbreviation, name):
            super().__init__()

            self.abbreviation = abbreviation
            self.typed_character = typed_character

            self.h = QHBoxLayout()
            self.setLayout(self.h)

            self.typed_character_edit = QLineEdit(
                typed_character, placeholderText="Typed Text")
            self.h.addWidget(self.typed_character_edit)
            self.abbreviation_edit = QLineEdit(
                abbreviation, placeholderText="Abbreviation")
            self.h.addWidget(self.abbreviation_edit)
            self.name_edit = QLineEdit(name, placeholderText="Name (Optional)")
            self.h.addWidget(self.name_edit)

            self.delete_btn = QPushButton('Delete')
            self.h.addWidget(self.delete_btn)

            self.setObjectName("editCustomCompose")

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Edit Custom Key Composes")

        layout = QVBoxLayout()
        self.setLayout(layout)

        self.v_widget = QWidget()
        self.v = QVBoxLayout()
        self.v_widget.setLayout(self.v)

        layout.addWidget(self.v_widget)

        self.update_stack()

        self.setStyleSheet("""
    QWidget#editCustomCompose {
        background-color: rgba(128, 128, 128, 0.3);
        font-size: 14px;
        padding: 10px;
        border-radius: 6px;
    }
""")

        self.new_compose_btn = QPushButton('New')
        self.new_compose_btn.clicked.connect(self.new_compose)
        layout.addWidget(self.new_compose_btn)

    def save_custom(self):
        custom_json = dict()
        for compose_widget in self.edit_custom_compose_widgets:
            if compose_widget:
                assert type(compose_widget) == self.EditCustomCompose
                if compose_widget.abbreviation_edit.text().strip(' '):
                    custom_json[compose_widget.abbreviation_edit.text(
                    )] = [compose_widget.typed_character_edit.text(), compose_widget.name_edit.text()]

        with open('./compose/Custom.json', 'w', encoding="utf-8") as f:
            json.dump(custom_json, f, ensure_ascii=False, indent=2)

    def new_compose(self):
        # Save it first so update_stack can see it

        with open('./compose/Custom.json', 'r', encoding="utf-8") as f:
            custom_json = dict(json.load(f))

        # Add a new unique dummy entry (avoid overwriting anything)
        new_key = 'new-abbr-1'
        suffix = 1
        while new_key in custom_json:
            suffix += 1
            new_key = f'new-abbr-{suffix}'

        custom_json[new_key] = [
            f"❓{suffix if suffix > 1 else ''}", f"New Abbreviation {suffix}"]

        with open('./compose/Custom.json', 'w', encoding="utf-8") as f:
            json.dump(custom_json, f, ensure_ascii=False, indent=2)

        self.update_stack()
        self.save_custom()

    def delete_compose(self, index_in_edit_custom_compose_widgets):
        print(index_in_edit_custom_compose_widgets)
        compose_widget = self.edit_custom_compose_widgets[index_in_edit_custom_compose_widgets]
        assert type(compose_widget) == self.EditCustomCompose
        with open('./compose/Custom.json', 'r', encoding="utf-8") as f:
            custom_json = dict(json.load(f))

        custom_json.pop(compose_widget.abbreviation_edit.text())

        with open('./compose/Custom.json', 'w', encoding="utf-8") as f:
            json.dump(custom_json, f, ensure_ascii=False, indent=2)

        compose_widget.deleteLater()
        self.edit_custom_compose_widgets[
            index_in_edit_custom_compose_widgets] = None

    def update_stack(self):
        update_composes()
        while self.v.count():
            item = self.v.takeAt(0)
            widget = item.widget()
            if widget is not None:
                remove_widget(widget)
        self.edit_custom_compose_widgets = []

        i = 0
        for abbreviation, typed_character in composes_dict['Custom'].items():
            self.make_compose_entry(
                typed_character, abbreviation, names_dict[abbreviation], i)
            i += 1

    def make_compose_entry(self, typed_character, abbreviation, name, i):
        edit_custom_compose_widget = self.EditCustomCompose(
            typed_character=typed_character, abbreviation=abbreviation, name=name)
        edit_custom_compose_widget.delete_btn.clicked.connect(
            lambda _, idx=len(self.edit_custom_compose_widgets): self.delete_compose(idx))

        edit_custom_compose_widget.typed_character_edit.textChanged.connect(
            self.save_custom)
        edit_custom_compose_widget.abbreviation_edit.textChanged.connect(
            self.save_custom)
        edit_custom_compose_widget.name_edit.textChanged.connect(
            self.save_custom)

        self.v.addWidget(edit_custom_compose_widget)
        self.edit_custom_compose_widgets.insert(i, edit_custom_compose_widget)

    def open(self, *args, **kwargs):
        self.update_stack()
        super().open()


class SettingsWindow(QWidget):
    def __init__(self, tray_app=None):
        super().__init__()
        self.setWindowTitle("Compost Settings")
        self.setWindowIcon(QIcon("assets/compost.svg"))
        self.setMinimumSize(420, 240)

        self.tray_app = tray_app

        self.v = QVBoxLayout()
        self.setLayout(self.v)

        with open('./app_data/settings.json', 'r') as f:
            self.settings = json.load(f)

        self.tray_app.starter = self.settings['starter']

        self.v.addWidget(FormattedLabel('Units', bold=True))
        self.setting_default_length_unit = QComboBox()
        self.setting_default_length_unit_options = {
            "Meters": "m",
            "Kilometers": "km",
            "Centimeters": "cm",
            "Millimeters": "mm"
        }

        self.setting_default_length_unit.addItems(
            self.setting_default_length_unit_options.keys())

        self.setting_default_length_unit.setCurrentText(
            {v: k for k, v in self.setting_default_length_unit_options.items()}[self.settings["default_length_unit"]])
        self.setting_default_length_unit.currentIndexChanged.connect(lambda: utils.set_default_length_unit(
            self.setting_default_length_unit_options[self.setting_default_length_unit.currentText()]))

        self.v.addWidget(QLabel("Length unit"))
        self.v.addWidget(self.setting_default_length_unit)

        self.setting_default_time_unit = QComboBox()
        self.setting_default_time_unit_options = {
            "Seconds": "s",
            "Minutes": "min",
            "Hours": "h",
        }

        self.setting_default_time_unit.addItems(
            self.setting_default_time_unit_options.keys())

        self.setting_default_time_unit.setCurrentText(
            {v: k for k, v in self.setting_default_time_unit_options.items()}[self.settings["default_time_unit"]])
        self.setting_default_time_unit.currentIndexChanged.connect(lambda: utils.set_default_time_unit(
            self.setting_default_time_unit_options[self.setting_default_time_unit.currentText()]))

        self.v.addWidget(QLabel("Time unit"))
        self.v.addWidget(self.setting_default_time_unit)

        self.setting_round_digits = QSlider(Qt.Horizontal)

        self.setting_round_digits.setRange(0, 10)
        self.setting_round_digits.setSingleStep(1)
        self.setting_round_digits.setValue(self.settings["round_digits"])
        self.setting_round_digits.valueChanged.connect(
            lambda: utils.set_round_digits(int(self.setting_round_digits.value())))
        self.setting_round_digits_label = QLabel(
            f"Answers rounded to {self.setting_round_digits.value()} decimal places.")
        self.setting_round_digits.valueChanged.connect(lambda: self.setting_round_digits_label.setText(
            f"Answers rounded to {self.setting_round_digits.value()} decimal places."))

        self.v.addWidget(self.setting_round_digits_label)
        self.v.addWidget(self.setting_round_digits)

        self.v.addWidget(FormattedLabel('Keyboard Input Methods', bold=True))
        self.v.addWidget(setting_starter_label := QLabel('Compose start'))
        self.setting_starter = QLineEdit('')
        self.setting_starter.setText(self.settings['starter'])

        def setting_starter_return_pressed():
            setting_starter_label.setText('Compose start')
            self.setting_starter.setText(self.setting_starter.text().strip())
            self.tray_app.starter = self.setting_starter.text()
            utils.update_settings({'starter': self.setting_starter.text()})

        self.setting_starter.returnPressed.connect(
            setting_starter_return_pressed)
        self.setting_starter.textChanged.connect(
            lambda: setting_starter_label.setText('Compose starter (Press enter to save)'))
        self.v.addWidget(self.setting_starter)

        self.v.addWidget(QLabel('Adding text'))
        self.setting_typing_method = QComboBox()
        self.setting_typing_method.addItems(
            ['Pasting (Fast but unreliable)', 'Typing (Slower)']
        )
        self.setting_typing_method.setCurrentText(
            self.settings["typing_method"])
        self.setting_typing_method.currentIndexChanged.connect(lambda: utils.update_settings(
            {'typing_method': self.setting_typing_method.currentText()}))
        self.v.addWidget(self.setting_typing_method)

        self.v.addWidget(QLabel('Deleting text'))
        self.setting_deleting_method = QComboBox()
        self.setting_deleting_method.addItems(
            ['Selecting (Fast but unreliable)', 'Keypresses (Slower)']
        )
        self.setting_deleting_method.setCurrentText(
            self.settings["deleting_method"])
        self.setting_deleting_method.currentIndexChanged.connect(lambda: utils.update_settings(
            {'deleting_method': self.setting_deleting_method.currentText()}))
        self.v.addWidget(self.setting_deleting_method)

        self.v.addWidget(FormattedLabel('Search', bold=True))
        self.setting_enable_search_checkbox = QCheckBox('Enable search bar')
        self.setting_enable_search_checkbox.setChecked(
            self.settings.get("enable_search", True))

        def setting_enable_search_checkbox_checkStateChanged():
            self.tray_app.window.search_bar.setVisible(
                self.setting_enable_search_checkbox.isChecked())
            utils.update_settings(
                {"enable_search": self.setting_enable_search_checkbox.isChecked()})
        self.setting_enable_search_checkbox.checkStateChanged.connect(
            setting_enable_search_checkbox_checkStateChanged)

        self.v.addWidget(self.setting_enable_search_checkbox)

        self.setting_search_limit = QSlider(Qt.Horizontal)
        self.setting_search_limit.setRange(3, 35)
        self.setting_search_limit.setValue(
            self.settings.get("search_limit", 15))
        self.setting_search_limit_label = QLabel(
            'Number of search results: '+str(self.setting_search_limit.value()))
        self.v.addWidget(self.setting_search_limit_label)

        def setting_search_limit_valueChanged():
            self.tray_app.window.search_limit = self.setting_search_limit.value()
            utils.update_settings(
                {"search_limit": self.tray_app.window.search_limit})
            self.setting_search_limit_label.setText(
                'Number of search results: '+str(self.setting_search_limit.value()))
        self.setting_search_limit.valueChanged.connect(
            setting_search_limit_valueChanged)
        self.v.addWidget(self.setting_search_limit)


class CollapsibleWidget(QWidget):
    def __init__(self, title="Details", content=None, indent=24, row_height=92):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)

        # --- HEADER (card-like, clickable anywhere) ---
        self.header = QFrame()
        # <- same style as your symbol rows
        self.header.setObjectName("composeRow")
        self.header.setCursor(Qt.PointingHandCursor)
        self.header.setFocusPolicy(Qt.StrongFocus)  # keyboard toggling
        self.header.setMinimumHeight(row_height)

        header_lay = QHBoxLayout(self.header)
        header_lay.setContentsMargins(10, 10, 10, 10)
        header_lay.setSpacing(10)

        # simple chevron; swap to ▾ when open
        self.arrow_lbl = QLabel("▶")
        self.arrow_lbl.setMinimumWidth(16)
        self.title_lbl = QLabel(title)
        self.title_lbl.setStyleSheet('font-size: 17px;')

        self.title_lbl.setTextInteractionFlags(Qt.NoTextInteraction)

        header_lay.addWidget(self.arrow_lbl, 0, Qt.AlignLeft | Qt.AlignVCenter)
        header_lay.addWidget(self.title_lbl, 1, Qt.AlignVCenter)

        # --- CONTENT ---
        self.content_area = QWidget()
        self.content_area.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Preferred)
        content_layout = QVBoxLayout(self.content_area)
        content_layout.setContentsMargins(
            indent, 0, 0, 0)   # fixed indent per level
        content_layout.setSpacing(12)
        if content:
            content_layout.addWidget(content)
        self.content_area.setVisible(False)

        # --- WRAP ---
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)
        root.addWidget(self.header)
        root.addWidget(self.content_area)

        # Click / key handling on the whole header surface
        self.header.mousePressEvent = self._on_header_clicked
        self.header.keyPressEvent = self._on_header_key

    # Toggle helpers
    def _set_expanded(self, expanded: bool):
        self.content_area.setVisible(expanded)
        self.arrow_lbl.setText("▼" if expanded else "▶")
        # poke layouts & nearest scroll area so scrolling updates
        if self.content_area.layout():
            self.content_area.layout().activate()
        self.content_area.updateGeometry()
        if self.layout():
            self.layout().activate()
        self.updateGeometry()

        p = self.parentWidget()
        while p:
            if p.layout():
                p.layout().activate()
            p.updateGeometry()
            p = p.parentWidget()

        area = self._nearest_scroll_area()
        if area:
            w = area.widget()
            if w and w.layout():
                w.layout().activate()
            if w:
                w.adjustSize()
                w.updateGeometry()
            area.viewport().update()

    def _on_header_clicked(self, evt):
        self._set_expanded(not self.content_area.isVisible())

    def _on_header_key(self, evt):
        if evt.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self._set_expanded(not self.content_area.isVisible())
            evt.accept()
        else:
            super(QFrame, self.header).keyPressEvent(evt)

    def _nearest_scroll_area(self):
        w = self.parentWidget()
        while w:
            if isinstance(w, QScrollArea):
                return w
            w = w.parentWidget()
        return None


class MainWindow(QWidget):
    def __init__(self, tray_app=None):
        super().__init__()
        self.setWindowTitle("Compost")
        self.setWindowIcon(QIcon("assets/compost.svg"))
        self.setMinimumSize(420, 240)

        self.tray_app = tray_app

        layout = QVBoxLayout(self)
        self.setLayout(layout)

        self.search_bar = QLineEdit(placeholderText="Search...")
        self.search_bar.textChanged.connect(
            lambda: self.search_results(search_str=self.search_bar.text()))
        layout.addWidget(self.search_bar)

        self.search_bar.setVisible(
            self.tray_app.settings_window.settings.get("enable_search", True))

        self.search_limit = self.tray_app.settings_window.settings.get(
            "search_limit", 15)

        self.splitter = QSplitter(Qt.Horizontal)
        layout.addWidget(self.splitter)

        self.sidebar = QVBoxLayout()
        self.sidebar.setContentsMargins(0, 0, 12, 0)
        self.sidebar_widget = QWidget()
        self.sidebar_widget.setLayout(self.sidebar)

        # --- scrollable category list ---
        self.cat_area = QScrollArea()
        self.cat_area.setWidgetResizable(True)

        self.cat_list_widget = QWidget()
        self.cat_list = QVBoxLayout(self.cat_list_widget)
        self.cat_list.setContentsMargins(0, 0, 0, 0)

        def checkbox_enable_category_clicked_connect(check):
            name = check.objectName()
            if check.isChecked():
                self.sidebar_category_checkboxes.add(name)
            else:
                self.sidebar_category_checkboxes.discard(name)

            self.tray_app.enable_abbreviations(
                list(self.sidebar_category_checkboxes))
            composes_set = set(composes_dict.keys())
            enabled_composes = dict()
            for category in composes_set:
                enabled_composes[category] = category in self.sidebar_category_checkboxes
            utils.update_settings({"enabled_categories": enabled_composes})
            self.search_results(search_str=self.search_bar.text())

        def make_checkbox_handler(check):
            return lambda checked=False: checkbox_enable_category_clicked_connect(check)

        self.sidebar_category_buttons = []
        self.sidebar_category_checkboxes = set()
        self.sidebar_category_checkbox_widgets = []
        self.sidebar_category_rows = []

        for category in composes_dict.keys():
            sidebar_row = QHBoxLayout()
            sidebar_row_widget = QWidget()
            sidebar_row_widget.setLayout(sidebar_row)

            cat_btn = QPushButton(category)
            cat_btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

            cat_btn.setMinimumHeight(32)
            cat_btn.setStyleSheet('padding: 2px')

            self.sidebar_category_buttons.append(cat_btn)

            cat_check = QCheckBox()
            try:
                cat_checked_enabled = self.tray_app.settings_window.settings[
                    "enabled_categories"][category]
            except KeyError:
                cat_checked_enabled = True
            cat_check.setChecked(cat_checked_enabled)

            cat_check.setObjectName(category)
            if cat_checked_enabled:
                self.sidebar_category_checkboxes.add(cat_check.objectName())

            cat_check.clicked.connect(make_checkbox_handler(cat_check))

            cat_check.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Expanding)

            cat_btn.clicked.connect(
                lambda checked=False, c=category: self.display_category(c))

            cat_check_wrapper = QVBoxLayout()
            cat_check_wrapper.setContentsMargins(0, 0, 0, 0)
            cat_check_wrapper.addStretch()
            cat_check.setStyleSheet("""
                QCheckBox {
                    margin: 0px;
                    padding: 2px;
                    accent-color: rgba(0, 0, 0, 0.5);
                }
            """)
            cat_check_wrapper.addWidget(cat_check, alignment=Qt.AlignHCenter)
            cat_check_wrapper.addStretch()

            cat_check_container = QWidget()
            cat_check_container.setLayout(cat_check_wrapper)

            self.sidebar_category_checkbox_widgets.append(cat_check_container)

            sidebar_row.addWidget(cat_check_container)
            sidebar_row.addWidget(cat_btn)
            sidebar_row_widget.setObjectName(category)
            self.sidebar_category_rows.append(sidebar_row_widget)

            self.cat_list.addWidget(sidebar_row_widget)

        # keep rows glued to the top of the scroll area
        self.cat_list.addStretch(1)

        self.cat_area.setWidget(self.cat_list_widget)
        self.sidebar.addWidget(self.cat_area)

        def toggle_hide_disabled(hide=True):
            print('hide', hide)
            for w in self.sidebar_category_rows:
                w.setVisible(
                    w.objectName() in self.sidebar_category_checkboxes or not hide)
            for w in self.sidebar_category_checkbox_widgets:
                w.setVisible(not hide)

            self.search_results(search_str=self.search_bar.text())

        self.hide_disabled_categories_checkbox = QCheckBox('Hide disabled')

        self.hide_disabled_categories_checkbox.checkStateChanged.connect(
            lambda: toggle_hide_disabled(self.hide_disabled_categories_checkbox.isChecked()))

        self.sidebar_widget.setMinimumWidth(200)
        self.splitter.addWidget(self.sidebar_widget)

        self.compose_stack = QGridLayout()

        self.compose_container = QWidget()
        self.compose_container.setLayout(self.compose_stack)

        self.compose_stack_widget = QScrollArea()
        self.compose_stack_widget.setWidgetResizable(
            True)  # Important for resizing behavior
        self.compose_stack_widget.setWidget(self.compose_container)

        randomized_dict = {}
        category_list = [k for k in composes_dict.keys(
        ) if self.tray_app.settings_window.settings["enabled_categories"][k]]
        random.shuffle(category_list)
        category_list = [random.choice(category_list) for _ in range(5)]
        for k in category_list:
            flattened_category = utils.flatten_dict(composes_dict[k])
            selected_key = random.choice(list(flattened_category.keys()))

            randomized_dict[selected_key] = flattened_category[selected_key]

        self.display_category(display_dict=randomized_dict)

        self.compose_stack_widget.setMinimumWidth(750)
        self.splitter.addWidget(self.compose_stack_widget)

        self.sidebar.addSpacerItem(QSpacerItem(0, 45))

        self.hide_disabled_categories_checkbox.setStyleSheet("""
                QCheckBox {
                    margin: 0px;
                    padding: 2px;
                    accent-color: rgba(0, 0, 0, 0.5);
                }
            """)
        self.sidebar.addWidget(
            self.hide_disabled_categories_checkbox, alignment=Qt.AlignBottom)

        self.edit_custom_dialog = EditCustom()
        edit_custom_btn = QPushButton("Edit Custom")
        edit_custom_btn.clicked.connect(lambda: self.edit_custom_dialog.open())
        self.sidebar.addWidget(edit_custom_btn, alignment=Qt.AlignBottom)

        exit_btn = QPushButton("Quit")
        exit_btn.clicked.connect(self.tray_app.quit)
        self.sidebar.addWidget(exit_btn, alignment=Qt.AlignBottom)

        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(
            "QWidget{}"
            "QLabel{font-size:14px;}"
            "QPushButton{padding:8px 12px;border-radius:8px;border:1px solid rgba(255, 255, 255, 0.3)}"
            "QPushButton:hover{background: rgba(127, 127, 127, 0.2);}"
            """QSplitter::handle {
        background-color: rgba(128, 128, 128, 0.3); /* semi-transparent gray */
        width: 4px;
        margin: 0px;
    }"""
        )

    def closeEvent(self, e):
        # Minimize-to-tray behavior
        self.edit_custom_dialog.close()
        self.edit_custom_dialog.save_custom()
        if QSystemTrayIcon.isSystemTrayAvailable():
            e.ignore()
            self.hide()
        else:
            super().closeEvent(e)

    def rebuild_compose_stack(self):
        self.compose_container.setParent(None)
        self.compose_container = QWidget()

        v = QVBoxLayout()
        v.setContentsMargins(12, 12, 12, 12)
        v.setSpacing(12)
        self.compose_container.setLayout(v)
        self.compose_container.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Minimum)

        self.compose_stack_widget.setWidget(self.compose_container)
        self.compose_stack = v

    current_category = None

    def search_results(self, search_str: str):
        search_str_clean = utils.clean_name(search_str.strip())
        if search_str_clean:
            results = []

            for k, v in self.tray_app.abbreviations.items() if self.hide_disabled_categories_checkbox.isChecked() else flattened_dict.items():
                name: str = names_dict.get(str(k), '').strip()

                results.append((self.scorer(name, search_str), k, v))

            results.sort(key=lambda x: x[0], reverse=True)
            results = results[:self.search_limit]
            
            self.display_category(display_dict={k: v for _, k, v in results})
        else:
            self.display_category(self.current_category)

    def scorer(self, query, choice):
        query = query.lower().strip()
        choice = choice.lower().strip()

        if query == choice:
            return 120  
        if choice.startswith(query + ' '):
            return 110 
        if query in choice.split():
            return 105  
        
        return fuzz.partial_ratio(query, choice)

    @Slot()
    def display_category(self, category='', display_dict=None):
        global composes_dict
        update_composes()

        if display_dict == None:
            try:
                displaying = composes_dict[category if category else self.current_category]
            except KeyError:
                return
            self.current_category = category
        else:
            displaying = display_dict

        self.rebuild_compose_stack()
        row_name = "composeRow"

        def add_symbol(abbreviation, typed_character, parent=self.compose_stack):
            row = QWidget()
            row_layout = QHBoxLayout()
            row.setLayout(row_layout)
            typed_character_row_btn = QPushButton(typed_character)
            typed_character_row_btn_font = QFont()
            typed_character_row_btn_font.setFamilies(
                ['Noto Sans', 'DejaVu Sans', 'Liberation Sans', 'Segoe UI', 'Unifont'])
            typed_character_row_btn.setFont(typed_character_row_btn_font)
            typed_character_row_btn.clicked.connect(
                lambda _, t=typed_character: self.tray_app.app.clipboard().setText(t))
            row_layout.addWidget(typed_character_row_btn)
            abbreviation_label = QLabel(abbreviation)
            abbreviation_label.setStyleSheet(
                """
* {
font-family: Consolas, Menlo, Courier, monospace
}
"""
            )
            label_v_layout = QVBoxLayout()
            label_v_widget = QWidget()
            label_v_widget.setLayout(label_v_layout)

            row_layout.addWidget(label_v_widget)

            if name := names_dict.get(abbreviation, False):
                name_label = QLabel(' » '.join(list(utils.find_paths(composes_dict, abbreviation, typed_character))[-1][:-1] +
                                               [name]), alignment=Qt.AlignCenter)
                name_label.setStyleSheet('color: gray; font-size: 12px;')
                label_v_layout.addWidget(name_label, alignment=Qt.AlignRight)
            label_v_layout.addWidget(
                abbreviation_label, alignment=Qt.AlignRight)

            row.setObjectName(row_name)
            row.setMinimumHeight(92)

            parent.addWidget(row)

        def symbol_display_loop(d):
            container_layout = QVBoxLayout()
            container_layout.setContentsMargins(0, 0, 0, 0)
            container_layout.setSpacing(12)
            container_widget = QWidget()
            container_widget.setLayout(container_layout)

            container_widget.setLayout(container_layout)

            for k, v in d.items():
                if isinstance(v, dict):
                    # Recurse to get child CollapsibleWidget
                    child_widget = symbol_display_loop(v)
                    container_layout.addWidget(
                        CollapsibleWidget(k.strip(), child_widget))
                else:
                    add_symbol(k, v, container_layout)

            return container_widget

        symbols_widget = symbol_display_loop(displaying)
        self.compose_stack.addWidget(symbols_widget)

        self.compose_stack_widget.setStyleSheet("""
    QWidget#composeRow {
        background-color: rgba(128, 128, 128, 0.3);
        font-size: 14px;
        padding: 10px;
        padding-right: 30px;
        border-radius: 6px;
    }
""")

    @Slot()
    def reload_current_category(self):
        if self.current_category != None:
            self.display_category(self.current_category)


class FormattedLabel(QLabel):
    def __init__(self, text, bold: bool = False, italics: bool = False, size: int = None):
        super().__init__(text=text)
        font = QFont()
        if size:
            font.setPointSize(size)
        if bold:
            font.setBold(True)
        if italics:
            font.setItalic(True)

        self.setFont(font)


class TrayApp:
    def __init__(self):
        self.app = QApplication(sys.argv)
        # keep running with only the tray
        self.app.setQuitOnLastWindowClosed(False)

        self.settings_window = SettingsWindow(tray_app=self)

        self.window = MainWindow(tray_app=self)

        # ---- System tray ----
        self.tray = QSystemTrayIcon(self.app)
        self.tray.setIcon(QIcon("assets/compost.svg"))
        self.tray.setToolTip("Assistant running")
        menu = QMenu()
        act_open = QAction("Composes", self.tray)
        act_settings = QAction("Settings", self.tray)
        act_quit = QAction("Quit", self.tray)
        menu.addAction(act_open)
        menu.addAction(act_settings)
        menu.addSeparator()
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self.tray.show()

        act_open.triggered.connect(self.show_window)
        act_settings.triggered.connect(self.show_settings_window)
        act_quit.triggered.connect(self.quit)
        self.tray.activated.connect(self.on_tray_activated)

        self.pressed_keys = set()
        self.keyboard_controller = keyboard.Controller()
        self.key_listener = keyboard.Listener(
            on_press=self.on_press,
            on_release=self.on_release)
        self.key_listener.start()

        self.enable_abbreviations(
            list(self.window.sidebar_category_checkboxes))

        def on_click(x, y, button, pressed):
            self.compose_buffer = ''

        self.mouse_listener = mouse.Listener(on_click=on_click)
        self.mouse_listener.start()

        event_handler = WatchdogEventHandler()
        self.observer = Observer()
        event_handler.update_triggered.connect(self.handle_files_changed)
        self.observer.schedule(event_handler, "./compose", recursive=False)
        self.observer.start()

        self._capslock_state = is_capslock_on()

        capslock_correction_timer = QTimer()
        capslock_correction_timer.timeout.connect(self._update_capslock_state)
        capslock_correction_timer.start(2500)

    def update_abbreviations(self, data=None):
        if not data:
            update_composes()
            data = composes_dict              # call once

        # flatten the nested dicts in one go
        self.abbreviations = utils.flatten_dict(data)

        self.abbreviations_cases_ignored = {
            key.lower(): value
            for key, value in self.abbreviations.items()
        }

    def enable_abbreviations(self, enabled_categories):
        data = composes()
        filtered = dict()
        for c in enabled_categories:
            filtered[c] = data[c]
        self.update_abbreviations(data=filtered)

    abbreviations = dict()
    abbreviations_cases_ignored = dict()
    compose_buffer = ''

    @staticmethod
    def key_to_name(key):
        if isinstance(key, KeyCode):
            return key.char.lower() if key.char else repr(key)
        elif isinstance(key, Key):
            return key.name
        else:
            return str(key)

    def on_press(self, key, injected=False):
        if key == keyboard.Key.caps_lock:
            self._capslock_state = not self._capslock_state
        if injected:
            return
        name = self.key_to_name(key)

        if name:
            self.pressed_keys.add(name)
            self.handle_abbr_key(name)

    def on_release(self, key, injected=False):
        if injected:
            return
        name = self.key_to_name(key)
        self.pressed_keys.discard(name)

    def handle_abbr_key(self, name):
        if len(name) == 1 and not any(mod in self.pressed_keys for mod in [
                'ctrl', 'ctrl_l', 'ctrl_r', 'command', 'cmd', 'cmd_l', 'cmd_r',
                'alt', 'alt_l', 'alt_r', 'alt_gr']):
            if name.isalpha():
                if ('shift' in self.pressed_keys or self._capslock_state) and not ('shift' in self.pressed_keys and self._capslock_state):
                    self.compose_buffer += name.upper()
                else:
                    self.compose_buffer += name
            else:
                self.compose_buffer += name
        elif name == "space":
            if any(shift in self.pressed_keys for shift in ['shift', 'shift_l', 'shift_r']) or not self.starter in self.compose_buffer:
                self.compose_buffer = ''
            else:

                self.program_typing = True
                starter = self.starter
                compose = self.compose_buffer.split(
                    starter)[-1]

                char_num = len(starter) + len(compose) + 1

                def delete_and_type(s):
                    self.delete_text(char_num)
                    self.type_str(s)
                    self.compose_buffer = ''

                try:

                    try:
                        typed = self.abbreviations[compose]
                    except KeyError:
                        typed = self.abbreviations_cases_ignored[compose.lower(
                        )]
                    delete_and_type(typed)


                except:
                    try:
                        if compose.startswith('u+'):
                            char = chr(int(compose[2:], 16))
                            self.delete_text(char_num)
                            self.type_str(char)
                            self.compose_buffer = ''

                        elif compose.startswith('u:'):
                            char = unicodedata.lookup(
                                compose[2:].replace('-', ' ').upper())
                            delete_and_type(char)

                        elif compose.startswith('n:'):
                            if compose[2:].strip().startswith('[') and compose[2:].strip().endswith(']'):
                                expression = compose[2:].strip()[1:-1]
                                typed = utils.pint_eval(expression)
                                delete_and_type(typed)
                        elif compose.startswith('f:'):
                            matched = re.match(r'^(\d+)/(\d+)$', compose.split(':', 1)[1])
                            if matched:
                                delete_and_type(f'{utils.to_superscript(matched.group(1))}⁄{utils.to_subscript(matched.group(2))}')
                            else:
                                raise
                                
                        elif compose.startswith('^:'):
                            content =  compose.split(':', 1)[1]
                            if content:
                                delete_and_type(utils.to_superscript(content))
                            else:
                                raise

                        elif compose.startswith('_:'):
                            content =  compose.split(':', 1)[1]
                            if content:
                                delete_and_type(utils.to_subscript(content))
                            else:
                                raise
                        else:
                            raise
                    except:
                        self.compose_buffer += ''

                if self.compose_buffer:
                    self.compose_buffer += ' '

        elif name == "backspace":
            if self.compose_buffer:
                self.compose_buffer = self.compose_buffer[:-1]

        elif name in ['up', 'down', 'left', 'right']:
            self.compose_buffer = ''

        print(self.compose_buffer)

    def delete_text(self, num: int):
        match self.settings_window.setting_deleting_method.currentText():
            case 'Selecting (Fast but unreliable)':
                with pyautogui.hold('shift'):
                    for _ in range(num):
                        pyautogui.press('left', _pause=False)
            case 'Keypresses (Slower)':
                for _ in range(num):
                    pyautogui.press('backspace', _pause=False)

    def type_str(self, s: str):
        match self.settings_window.setting_typing_method.currentText():
            case "Pasting (Fast but unreliable)":
                prev = InvokeMethod(
                    lambda: self.app.clipboard().text()).value()
                print('prev clipboard', prev)

                InvokeMethod(lambda: self.app.clipboard().setText(s))

                # Simulate Ctrl+V or Cmd+V
                pyautogui.hotkey('cmd' if platform.system()
                                 == "Darwin" else 'ctrl', 'v')

                # Let paste complete
                self.app.processEvents()
                QThread.msleep(30)

                # Restore clipboard synchronously
                InvokeMethod(lambda: self.app.clipboard().setText(prev))

            case "Typing (Slower)":
                print(f"s: {s!r}, type: {type(s)}")
                self.keyboard_controller.type(s)

    # ---------- Slots ----------

    @Slot()
    def handle_files_changed(self):
        self.update_abbreviations()
        self.window.reload_current_category()

    @Slot()
    def show_window(self):
        self.window.show()
        self.window.hide_disabled_categories_checkbox.setChecked(True)
        self.window.raise_()
        self.window.activateWindow()
        self.window.activateWindow()

    @Slot()
    def show_settings_window(self):
        self.settings_window.show()
        self.settings_window.raise_()
        self.settings_window.activateWindow()
        self.settings_window.activateWindow()

    @Slot(QSystemTrayIcon.ActivationReason)
    def on_tray_activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            if self.window.isVisible():
                self.window.hide()
            else:
                self.show_window()

    @Slot()
    def _update_capslock_state(self):
        self._capslock_state = is_capslock_on()

    @Slot()
    def quit(self):
        self.tray.hide()
        self.app.quit()
        self.observer.stop()
        self.observer.join()
        self.key_listener.stop()
        self.mouse_listener.stop()

    def run(self):
        return self.app.exec()


if __name__ == "__main__":
    tray_app = TrayApp()
    sys.exit(tray_app.run())
