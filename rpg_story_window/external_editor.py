"""Editing a page's text in the person's own editor (pure: no Qt).

The text is written to a scratch file outside the game folder; the person's editor opens it; the window notices
when it is saved and takes the text back into its own editor, where Preview and Apply work as always. Nothing
here touches the game: the scratch file is not in it, and what comes back is only text, checked by the preview
like any other text. The scratch folder is removed when the session ends."""
from __future__ import annotations

import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from rpg_story_adjuster.project import ProjectError
from rpg_story_adjuster.printout import EXTENSION


def scratch_name(title: str) -> str:
    """A file name for a page title: "Map020.json · event 3 (EV003) · page 1" -> "Map020-event-3-EV003-page-1.rpgsa"."""
    stem = re.sub(r"\.json\b", "", title, flags=re.IGNORECASE)
    stem = re.sub(r"[^A-Za-z0-9]+", "-", stem).strip("-")[:80] or "page"
    return stem + EXTENSION


def editor_problem(editor: str) -> str:
    """Why a chosen program cannot be used (a sentence), or an empty string."""
    if not editor or not editor.strip():
        return "No editor is chosen."
    path = Path(editor)
    if path.suffix.lower() in (".cmd", ".bat"):
        return (f"{path.name} is a script, and a script cannot be started from here. Choose the program itself "
                "(for example Code.exe, not code.cmd).")
    if not path.is_file():
        return f"{editor} is not a program that can be started (the file does not exist)."
    return ""


def known_editors(environ=None, which=shutil.which, is_file=lambda p: Path(p).is_file()) -> list:
    """Editors found on this computer, as (name, path) pairs, the most likely first. Only places where these programs
    are normally installed are looked at, and only programs that can be started directly (not .cmd scripts)."""
    env = os.environ if environ is None else environ
    found, seen = [], set()

    def add(name, path):
        key = os.path.normcase(str(path))
        if path and key not in seen and not str(path).lower().endswith((".cmd", ".bat")) and is_file(path):
            seen.add(key)
            found.append((name, str(path)))

    local, files, files86, root = (env.get(k, "") for k in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)", "SystemRoot"))

    def under(base, *parts):
        return str(Path(base, *parts)) if base else ""

    # Visual Studio Code: the installer's own folders; "code" on the path is a .cmd script, whose program is one level up
    for base in (under(local, "Programs", "Microsoft VS Code"), under(files, "Microsoft VS Code"),
                 under(files86, "Microsoft VS Code")):
        add("Visual Studio Code", under(base, "Code.exe") if base else "")
    script = which("code")
    if script:
        add("Visual Studio Code", str(Path(script).parent.parent / "Code.exe"))
    add("Notepad++", under(files, "Notepad++", "notepad++.exe"))
    add("Notepad++", under(files86, "Notepad++", "notepad++.exe"))
    add("Notepad", under(root, "System32", "notepad.exe"))
    for base in (files, files86):                              # Vim with its own window (a console Vim cannot be started here)
        vim = Path(base, "Vim") if base else None
        if vim is not None:
            try:
                for version in sorted(vim.glob("vim*"), reverse=True):
                    add("Vim (gVim)", str(version / "gvim.exe"))
            except OSError:
                pass
    for name, program in (("gVim", "gvim"), ("Sublime Text", "subl"), ("Kate", "kate"), ("gedit", "gedit"),
                          ("Notepad", "notepad")):
        add(name, which(program) or "")
    return found


def command(editor: str, *scratch) -> list:
    """The program and the file (or files) to open, as a list: nothing goes through a shell."""
    return [str(editor), *(str(path) for path in scratch)]


def read_text(path: Path) -> str:
    """The text an editor saved: UTF-8 (with or without a byte-order mark), line ends turned into \\n."""
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ProjectError("The file you saved is not UTF-8 text. Save it as UTF-8 in your editor (the text is "
                           "read back as UTF-8) and save again.") from None
    return text.replace("\r\n", "\n").replace("\r", "\n")


@dataclass
class Session:
    """One page's text in one scratch file. `poll()` gives the text each time the file was saved with new text."""
    folder: Path
    path: Path
    last: str                                           # the text last written or read: a save of the same is no news
    _stamp: tuple = field(default=(0, 0), repr=False)

    @classmethod
    def start(cls, title: str, text: str, refuse_temp_inside=None) -> "Session":
        """Write `text` to a new scratch file. `refuse_temp_inside` (called first, may raise ProjectError) is the
        check that the temporary folder is not inside the game. Raises ProjectError for anything that goes wrong."""
        if refuse_temp_inside is not None:
            refuse_temp_inside()
        folder = None
        try:
            folder = Path(tempfile.mkdtemp(prefix="rpgsa-"))
            path = folder / scratch_name(title)
            path.write_text(text, encoding="utf-8", newline="")
        except OSError as e:
            if folder is not None:
                shutil.rmtree(folder, ignore_errors=True)         # no Session exists to close it later
            raise ProjectError(f"The text could not be written for your editor ({e.strerror or e}). Check that the "
                               "temporary folder has room, then try again. Your text is still in the editor.") from None
        session = cls(folder, path, text)
        session._stamp = session._stat()
        return session

    def _stat(self) -> tuple:
        try:
            status = self.path.stat()
        except OSError:
            return (0, 0)
        return (status.st_mtime_ns, status.st_size)

    def poll(self, final: bool = False) -> str | None:
        """The new text when the file was saved with text different from the last, else None. Raises ProjectError
        for a file that cannot be read as text (the person is told; the next save is looked at again). `final`
        reads the file even when its time and size look unchanged (coarse file clocks): used before the session
        ends, when nothing may be lost."""
        stamp = self._stat()
        if stamp == (0, 0) or (stamp == self._stamp and not final):
            return None
        try:
            text = read_text(self.path)
        except OSError:
            return None                                  # an editor in the middle of saving: look again next time
        # the stamp is kept only after a good read, so an unreadable save is looked at again (and reported again)
        self._stamp = stamp
        if text == self.last:
            return None
        self.last = text
        return text

    def close(self) -> None:
        shutil.rmtree(self.folder, ignore_errors=True)


@dataclass
class MultiSession:
    """The text of several files, one scratch file each in one scratch folder. `poll()` gives the texts of the files
    that were saved with new text, as {file name: text}."""
    folder: Path
    sessions: dict                                       # {file name: Session} (all in `folder`)

    @property
    def paths(self) -> list:
        """The scratch files, in the order of the tabs: what the person's program is started with."""
        return [session.path for session in self.sessions.values()]

    @classmethod
    def start(cls, texts: dict, refuse_temp_inside=None) -> "MultiSession":
        """Write each text ({file name: text}) to its own scratch file in a new folder. `refuse_temp_inside` is the
        check that the temporary folder is not inside the game. Raises ProjectError for anything that goes wrong."""
        if refuse_temp_inside is not None:
            refuse_temp_inside()
        folder = None
        try:
            folder = Path(tempfile.mkdtemp(prefix="rpgsa-"))
            sessions = {}
            for name, text in texts.items():
                path = folder / scratch_name(name)
                if path.exists():                        # two names that shorten alike must not share a file
                    stem, number = path.stem, 2
                    while (folder / f"{stem}-{number}{path.suffix}").exists():
                        number += 1
                    path = folder / f"{stem}-{number}{path.suffix}"
                path.write_text(text, encoding="utf-8", newline="")
                session = Session(folder, path, text)
                session._stamp = session._stat()
                sessions[name] = session
        except OSError as e:
            if folder is not None:
                shutil.rmtree(folder, ignore_errors=True)
            raise ProjectError(f"The text could not be written for your editor ({e.strerror or e}). Check that the "
                               "temporary folder has room, then try again. Your text is still in the editor.") from None
        return cls(folder, sessions)

    def poll(self, final: bool = False) -> tuple:
        """({file name: new text}, problem): the files saved with text different from the last, and a sentence for
        every file that cannot be read as text (or ""). The good files are given even when another is not, so
        a save is never lost because of its neighbour; the bad one is looked at again at its next save."""
        changed, problems = {}, []
        for name, session in self.sessions.items():
            try:
                text = session.poll(final)
            except ProjectError as e:
                problems.append(f"{session.path.name}: {e}")
                continue
            if text is not None:
                changed[name] = text
        return changed, " ".join(problems)

    def close(self) -> None:
        shutil.rmtree(self.folder, ignore_errors=True)
