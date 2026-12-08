import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from rpg_story_adjuster import editorwords  # noqa: E402
from rpg_story_adjuster.printer import print_file  # noqa: E402
import corpus  # noqa: E402

_spec = importlib.util.spec_from_file_location("make_editor_support", ROOT / "scripts" / "make_editor_support.py")
make = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(make)

VOCAB = editorwords.vocabulary()


def printed_lines() -> list:
    """Every printed line except the inside of a `raw list` (its lines are `CODE INDENT [parameters]` or JSON)."""
    lines, inside = [], False
    for name, value in corpus.project_data().items():
        for line in print_file(name, value).splitlines():
            if line.strip() == "end raw list":
                inside = False
            if not inside:
                lines.append(line)
            if line.strip().startswith("raw list"):
                inside = True
    return lines


def _grammar() -> dict:
    return json.loads((ROOT / "editors/vscode/syntaxes/rpgsa.tmLanguage.json").read_text(encoding="utf-8"))


def _is_free_text(line: str) -> bool:
    s = line.strip()
    return s.startswith("#") or (s.startswith("|") and s.endswith("|"))


class GeneratedFiles(unittest.TestCase):
    def test_files_are_up_to_date(self):
        for name, text in make.build().items():
            path = ROOT / "editors" / name
            self.assertTrue(path.is_file(), name)
            self.assertEqual(path.read_text(encoding="utf-8"), text, f"{name} is stale: run scripts/make_editor_support.py")

    def test_json_files_are_valid(self):
        for name in ("package.json", "language-configuration.json", "syntaxes/rpgsa.tmLanguage.json"):
            json.loads((ROOT / "editors/vscode" / name).read_text(encoding="utf-8"))

    def test_patterns_compile(self):
        def walk(node):
            if isinstance(node, dict):
                for key in ("match", "begin", "end"):
                    if key in node:
                        re.compile(node[key])
                for v in node.values():
                    walk(v)
            elif isinstance(node, list):
                for v in node:
                    walk(v)
        walk(_grammar())
        config = json.loads((ROOT / "editors/vscode/language-configuration.json").read_text(encoding="utf-8"))
        for rule in config["indentationRules"].values():
            re.compile(rule)


class Words(unittest.TestCase):
    def test_every_printed_line_starts_with_a_known_word(self):
        unknown = {line.strip() for line in printed_lines()
                   if line.strip() and not line.strip().startswith("#!") and not _is_free_text(line)
                   and editorwords.first_phrase(line, VOCAB) is None}
        self.assertEqual(unknown, set())

    def test_line_start_patterns_match_every_printed_line(self):
        repo = _grammar()["repository"]
        starts = [re.compile(repo[k]["match"]) for k in ("control", "raw", "command")]
        missed = {line.strip() for line in printed_lines()
                  if line.strip() and not line.strip().startswith("#!") and not _is_free_text(line)
                  and not any(p.match(line) for p in starts)}
        self.assertEqual(missed, set())

    def test_documented_syntax_examples_are_known(self):
        text = (ROOT / "docs/technical/syntax.md").read_text(encoding="utf-8")
        unknown = set()
        for block in re.findall(r"```\n(.*?)```", text, re.S):
            for line in block.splitlines():
                if line.strip() and not _is_free_text(line) and not re.match(r"\s*\d+ -?\d+ \[", line) \
                        and not line.lstrip().startswith(("#", "<", "[", "{", "...")) \
                        and editorwords.first_phrase(line, VOCAB) is None:
                    unknown.add(line.strip())
        # prose-like or placeholder lines in a code block are tolerated only if they hold a placeholder
        unknown = {u for u in unknown if not re.search(r"[<>]|\.\.\.", u)}
        self.assertLessEqual(len(unknown), 0, sorted(unknown)[:10])


class Samples(unittest.TestCase):
    def test_text_line_and_message_codes(self):
        repo = _grammar()["repository"]
        m = re.match(repo["textline"]["match"], r"    |Hello \C[2]Bob\C[0]!|")
        self.assertEqual(m.group(3), r"Hello \C[2]Bob\C[0]!")
        codes = re.findall(make.MESSAGE_CODE, m.group(3))
        self.assertEqual(len(codes), 2)

    def test_longest_phrase_wins(self):
        repo = _grammar()["repository"]
        m = re.match(repo["control"]["match"], "  end common event")
        self.assertEqual(m.group(2), "end common event")
        m = re.match(repo["control"]["match"], "  when cancel")
        self.assertEqual(m.group(2), "when cancel")

    def test_indent_rules(self):
        rules = json.loads((ROOT / "editors/vscode/language-configuration.json").read_text(encoding="utf-8"))["indentationRules"]
        up, down = re.compile(rules["increaseIndentPattern"]), re.compile(rules["decreaseIndentPattern"])
        for line in ("if variable 3 >= 10", "loop", "show choices [\"a\"] cancel=none", "set movement route character=-1",
                     "event 1 \"x\"", "page 1", "file \"Map001.json\""):
            self.assertTrue(up.match(line), line)
        for line in ("else", "end if", "when 1", "end page", "end route", "if win"):
            self.assertTrue(down.match(line), line)
        self.assertTrue(up.match("battle troop=21 can_escape=true can_lose=false"))
        self.assertTrue(up.match("battle variable=3 can_escape=false can_lose=true"))
        self.assertFalse(up.match("battle troop=21 can_escape=false can_lose=false"))   # one line, no `end battle`
        self.assertFalse(up.match('battle troop=21 can_escape=false can_lose=false @{"note":"can_lose=true"}'))
        self.assertTrue(up.match('battle troop=21 can_escape=false can_lose=true @{"note":"x"}'))
        self.assertFalse(up.match("set switch 5 = ON"))
        self.assertFalse(down.match("set switch 5 = ON"))


@unittest.skipIf(sys.platform == "win32", "the Vim that Windows runners carry is not run headless here; checked on Linux")
@unittest.skipUnless(shutil.which("vim"), "vim is not installed")
class RealVim(unittest.TestCase):
    def test_syntax_groups(self):
        sample = ('#! rpg-story-text 1\n# note\nfile "Map001.json"\n  event 1 "Guard"\n    page 1\n'
                  '      |Hi \\C[2]Bob|\n      set switch 5 = ON\n      if variable 3 >= 10\n        item 41\n'
                  '      end if\n    end page\n  end event\nend file\n')
        expected = {1: "rpgsaHeader", 2: "rpgsaComment", 3: "rpgsaControl", 5: "rpgsaControl", 6: "rpgsaPipe",
                    7: "rpgsaCommand", 8: "rpgsaControl", 9: "rpgsaCommand", 10: "rpgsaControl"}
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "s.rpgsa").write_text(sample, encoding="utf-8")
            def q(path) -> str:                      # a Vim string literal for a path
                return "'" + str(path).replace("\\", "/").replace("'", "''") + "'"
            script = (f"execute 'set rtp^=' . escape({q(ROOT / 'editors/vim')}, ' ,\\')\nfiletype plugin indent on\nsyntax on\n"
                      f"execute 'edit ' . fnameescape({q(tmp / 's.rpgsa')})\nlet out=[&ft]\n"
                      "for l in range(1,line('$'))\n"
                      "  call add(out, l.' '.synIDattr(synID(l,indent(l)+1,1),'name'))\nendfor\n"
                      "enew\nset filetype=rpgsa\n"
                      "call setline(1,['battle troop=1 can_escape=false can_lose=false','wait 1','battle troop=1 can_escape=true can_lose=true',"
                      "'if win','wait 1','end battle','battle troop=1 can_escape=false can_lose=false @{\"n\":\"can_lose=true\"}','wait 5','if variable 3 >= 1','wait 2','else','wait 3','end if','wait 4'])\n"
                      "normal! gg=G\ncall add(out, 'indent '.join(map(range(1,line('$')), 'indent(v:val)'), ','))\n"
                      f"call writefile(out, {q(tmp / 'out.txt')})\nqa!\n")
            (tmp / "t.vim").write_text(script, encoding="utf-8")
            subprocess.run(["vim", "-es", "-u", "NONE", "-N", "-S", str(tmp / "t.vim")], check=False, timeout=60)
            out = (tmp / "out.txt").read_text(encoding="utf-8").splitlines()
        self.assertEqual(out[0], "rpgsa")
        indents = out.pop()
        got = {int(a): b for a, b in (x.split(" ") for x in out[1:])}
        self.assertEqual(indents, "indent 0,0,0,0,2,0,0,0,0,2,0,2,0,0")
        for line, group in expected.items():
            self.assertEqual(got[line], group, f"line {line}")


if __name__ == "__main__":
    unittest.main()
