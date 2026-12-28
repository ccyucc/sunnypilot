#!/usr/bin/env python3
"""Put the Traditional Chinese translation and font into a sunnypilot release tree.

usage: apply.py RELEASE_TREE REPORT.md CHANGED.txt
Exit code 0: tree is safe to publish. Any error: do not publish.
Strings without a translation stay English and are listed in the report.
"""
import ast
import json
import re
import shutil
import string
import sys
from pathlib import Path

from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
UI = "openpilot/selfdrive/ui"
PO = f"{UI}/translations/app_zh-CHT.po"
FONT = "openpilot/selfdrive/assets/fonts/NotoSansCJKtc-Regular.otf"
MULTILANG = "openpilot/system/ui/lib/multilang.py"
SOURCES = ["openpilot/system/ui", UI]
TR = ("tr", "trn", "tr_noop")


def device_loader(tree: Path):
  """The .po parser that the device itself runs, taken from the release."""
  ns = {"re": re}
  mod = ast.parse((tree / MULTILANG).read_text(encoding="utf-8"))
  wanted = [n for n in mod.body if isinstance(n, ast.FunctionDef) and n.name in ("_parse_quoted", "load_translations")]
  if len(wanted) != 2:
    raise SystemExit("ERROR: the release loads translations in a new way, apply.py needs an update")
  exec(compile(ast.Module(wanted, []), MULTILANG, "exec"), ns)
  return ns["load_translations"]


def fold(node):
  if isinstance(node, ast.Constant) and isinstance(node.value, str):
    return node.value
  if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
    a, b = fold(node.left), fold(node.right)
    return None if a is None or b is None else a + b
  return None


def fstring(node):
  """Text of an f-string with every value shown as {}, or None"""
  if isinstance(node, ast.JoinedStr):
    return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
  if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
    a, b = (fstring(x) if fold(x) is None else fold(x) for x in (node.left, node.right))
    return None if a is None or b is None else a + b
  return None


def extract(tree: Path):
  """Texts used by the comma 3X interface: {msgid: file}, and f-strings: {text: file}"""
  texts, fstrings = {}, {}
  for base in SOURCES:
    for path in sorted((tree / base).rglob("*.py")):
      rel = path.relative_to(tree).as_posix()
      if "/tests/" in rel or "mici" in rel:  # mici is the comma four interface
        continue
      for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", None)) in TR and n.args:
          s = fold(n.args[0])
          if s:
            texts.setdefault(s, rel)
          elif f := fstring(n.args[0]):
            fstrings.setdefault(f, rel)
  return texts, fstrings


def shape(text):
  fields = [f"{{{a}:{b}!{c}}}" for _, a, b, c in string.Formatter().parse(text) if a is not None]
  return sorted(fields + re.findall(r"%(?:n|\d+)", text) + re.findall(r"<[^>]+>", text)) + [text.count("\n")]


def quote(s):
  return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\t", "\\t").replace("\n", "\\n") + '"'


def patch(tree: Path):
  """Wrap a few interface texts that sunnypilot forgot to translate in tr(). Returns (changed files, skipped notes)"""
  changed, skipped = [], []
  for p in json.loads((HERE / "patches.json").read_text(encoding="utf-8")):
    path = tree / p["file"]
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    if any(text.count(old) != 1 for old, _ in p["edits"]):
      skipped.append(f"{p['why']} ({p['file']})")
      continue
    for old, new in p["edits"]:
      text = text.replace(old, new)
    names = {a.asname or a.name for n in ast.walk(ast.parse(text)) if isinstance(n, ast.ImportFrom) for a in n.names}
    if "tr" not in names:
      skipped.append(f"{p['why']} ({p['file']})")
      continue
    path.write_text(text, encoding="utf-8")
    changed.append(p["file"])
  return changed, skipped


def main(tree: Path, report: Path, changed_list: Path):
  for f in (PO, FONT, MULTILANG):
    if not (tree / f).is_file():
      raise SystemExit(f"ERROR: {f} is missing in the release")
  load = device_loader(tree)
  ours = json.loads((HERE / "translations.json").read_text(encoding="utf-8"))
  official, official_plurals = load(tree / PO)
  strings = {**official, **ours["strings"]}
  plurals = {**{k: {"plural": k, "forms": v} for k, v in official_plurals.items()}, **ours["plurals"]}
  cmap = TTFont(HERE / "NotoSansCJKtc-Regular.otf").getBestCmap()
  old_cmap = TTFont(tree / FONT).getBestCmap()

  dropped = []
  for k, v in list(strings.items()):
    if shape(k) != shape(v) or any(ord(c) > 31 and ord(c) not in cmap for c in v):
      if k in ours["strings"]:
        raise SystemExit(f"ERROR: bad translation for {k!r}")
      dropped.append(k)
      del strings[k]
  for k, p in plurals.items():
    if any(ord(c) not in cmap for f in p["forms"] for c in f):
      raise SystemExit(f"ERROR: plural translation needs a glyph the font lacks: {k!r}")

  out = ['msgid ""', 'msgstr ""', '"Content-Type: text/plain; charset=UTF-8\\n"', '"Language: zh-CHT\\n"',
         '"Plural-Forms: nplurals=1; plural=0;\\n"', ""]
  for k in sorted(strings):
    out += [f"msgid {quote(k)}", f"msgstr {quote(strings[k])}", ""]
  for k in sorted(plurals):
    out += [f"msgid {quote(k)}", f"msgid_plural {quote(plurals[k]['plural'])}"]
    out += [f"msgstr[{i}] {quote(f)}" for i, f in enumerate(plurals[k]["forms"])] + [""]
  (tree / PO).write_text("\n".join(out), encoding="utf-8")
  shutil.copyfile(HERE / "NotoSansCJKtc-Regular.otf", tree / FONT)

  # read it back the way the device does
  got, got_plurals = load(tree / PO)
  if got != strings or {k: p["forms"] for k, p in plurals.items()} != got_plurals:
    raise SystemExit("ERROR: the device would read the translation file differently")

  patched, skipped = patch(tree)
  changed_list.write_text("\n".join(sorted([PO, FONT, *patched])) + "\n", encoding="utf-8")

  texts, fstrings = extract(tree)
  if len(texts) < 400:
    raise SystemExit(f"ERROR: only {len(texts)} interface texts found, the release layout has changed")
  missing = {t: f for t, f in texts.items() if t not in strings and t not in plurals}
  new_f = {t: f for t, f in fstrings.items() if t not in ours["fstrings"]}

  lines = [f"介面文字 {len(texts)} 條，已翻譯 {len(texts) - len(missing)} 條。"]
  if missing or new_f or dropped:
    lines += ["", "以下文字還沒有中文，會顯示英文，不影響功能：", ""]
    lines += [f"- `{json.dumps(t, ensure_ascii=False)}` ({f})" for t, f in {**missing, **new_f}.items()]
    lines += [f"- `{json.dumps(t, ensure_ascii=False)}` (官方翻譯格式或字型有問題，已略過)" for t in dropped if t not in missing]
  if skipped:
    lines += ["", "以下介面修正無法套用（官方程式已改變），相關文字可能顯示英文：", ""]
    lines += [f"- {x}" for x in skipped]
  if not set(old_cmap) <= set(cmap):
    lines += ["", "注意：官方字型新增了本套件字型沒有的字。"]
  report.write_text("\n".join(lines) + "\n", encoding="utf-8")
  print("\n".join(lines))
  print(f"UNTRANSLATED={len(missing) + len(new_f)}")


if __name__ == "__main__":
  main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]), Path(sys.argv[3]))
