"""The preview of a change, with the buttons that apply it (needs PySide6). It shows what `viewmodel` gives it and
decides nothing: whether applying is allowed is the plan's answer, carried by the preview."""
from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QLabel, QVBoxLayout

from rpg_story_window import viewmodel
from rpg_story_window.code_edit import CodeEdit
from rpg_story_window.view_bar import ViewController

APPLY_TEXT = "Apply and change the project"


class ChangeDialog(QDialog):
    def __init__(self, preview, parent=None, view=None, on_view=None):
        super().__init__(parent)
        self.preview = preview
        self.setWindowTitle("Preview of the change")
        self.resize(900, 600)
        self.text = CodeEdit(highlight="preview", view=view)       # + and - lines in green and red
        self.text.setReadOnly(True)
        self.look = ViewController(view, on_view, self.text, numbers=False)
        self.text.setPlainText("\n".join(preview.lines))
        self.note = QLabel("Close RPG Maker MZ before applying: it could overwrite the changed files when it saves. "
                           "A backup is made first, and Edit > Undo last change puts everything back.")
        self.note.setWordWrap(True)
        self.confirm = QCheckBox("I have read what stays on the old number, and want to apply anyway")
        self.confirm.setVisible(preview.needs_confirmation)
        self.buttons = QDialogButtonBox()
        self.apply_button = self.buttons.addButton(APPLY_TEXT, QDialogButtonBox.ButtonRole.AcceptRole)
        self.cancel_button = self.buttons.addButton("Close without changing anything",
                                                    QDialogButtonBox.ButtonRole.RejectRole)
        layout = QVBoxLayout(self)
        layout.addWidget(self.look.bar)
        layout.addWidget(self.text)
        layout.addWidget(self.note)
        layout.addWidget(self.confirm)
        layout.addWidget(self.buttons)
        self.confirm.toggled.connect(self._refresh)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self._refresh()

    @property
    def confirmed(self) -> bool:
        return self.confirm.isChecked()

    def _refresh(self, *_) -> None:
        """Apply is possible when the plan can be applied and, if it asks for it, the box is ticked."""
        self.apply_button.setEnabled(viewmodel.apply_enabled(self.preview, self.confirmed))
