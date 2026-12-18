import ast, os, re, subprocess, sys, tempfile
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pyperclip
import tools

OUT = Path.home() / "Documents" / "VoiceAssistant"
for sub in ("graphs", "cad", "code"):
    (OUT / sub).mkdir(parents=True, exist_ok=True)

NUM = re.compile(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")


def _nums(s):
    return [float(n) for n in NUM.findall(s)]


def _safe(name, default):
    return re.sub(r"[^\w\-]", "_", name).strip("_") or default


# ---------------- GRAPH ----------------
def plot_graph(x: str, y: str, kind: str = "line", title: str = "",
               xlabel: str = "", ylabel: str = "", fit: str = "none",
               filename: str = "graph") -> str:
    """Make a graph from coordinates, save it as a PNG and open it.

    Args:
        x: X values as comma-separated numbers, e.g. '1,2,3,4'.
        y: Y values as comma-separated numbers, e.g. '2.1,3.9,6.2,7.8'.
        kind: 'line', 'scatter' or 'bar'.
        title: Graph title.
        xlabel: X axis label, with units.
        ylabel: Y axis label, with units.
        fit: 'none', 'linear', 'poly2' or 'poly3' for a best-fit curve.
        filename: File name without extension.
    """
    xs, ys = _nums(x), _nums(y)
    if len(xs) != len(ys) or len(xs) < 2:
        return f"Need the same number of x and y values (got {len(xs)} and {len(ys)})."
    fig, ax = plt.subplots(figsize=(7, 4.5))
    if kind == "bar":
        ax.bar(xs, ys)
    elif kind == "scatter":
        ax.scatter(xs, ys)
    else:
        ax.plot(xs, ys, marker="o")
    note = ""
    if fit == "linear":
        deg = 1
    elif fit.startswith("poly") and fit[-1].isdigit():
        deg = int(fit[-1])
    else:
        deg = 0
    if deg and len(xs) > deg:
        c = np.polyfit(xs, ys, deg)
        xx = np.linspace(min(xs), max(xs), 200)
        ax.plot(xx, np.polyval(c, xx), "--", label="best fit")
        res = np.array(ys) - np.polyval(c, xs)
        tot = np.sum((np.array(ys) - np.mean(ys)) ** 2)
        r2 = 1 - np.sum(res ** 2) / tot if tot else 1.0
        ax.legend()
        terms = " + ".join(f"{v:.4g}x^{deg - i}" for i, v in enumerate(c))
        note = f" Fit: y = {terms}, R2 = {r2:.4f}."
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    path = OUT / "graphs" / f"{_safe(filename, 'graph')}.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    os.startfile(path)
    return f"Saved {path}.{note}"


def read_clipboard() -> str:
    """Return the text on the clipboard (use for pasted data tables)."""
    return pyperclip.paste()[:2000]


# ---------------- CAD ----------------
ALLOWED_IMPORTS = {"cadquery", "math"}
BANNED = {"open", "exec", "eval", "compile", "__import__", "os", "sys",
          "subprocess", "input", "globals", "locals", "getattr", "setattr",
          "delattr", "vars", "breakpoint"}


def _check(code):
    for n in ast.walk(ast.parse(code)):
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name.split(".")[0] not in ALLOWED_IMPORTS:
                    return f"Import not allowed: {a.name}"
        elif isinstance(n, ast.ImportFrom):
            if (n.module or "").split(".")[0] not in ALLOWED_IMPORTS:
                return f"Import not allowed: {n.module}"
        elif isinstance(n, ast.Name) and n.id in BANNED:
            return f"Name not allowed: {n.id}"
        elif isinstance(n, ast.Attribute) and n.attr.startswith("__"):
            return "Dunder attributes are not allowed."
    return None


def build_cad_part(name: str, code: str) -> str:
    """Build a 3D part by running CadQuery code and export STEP and STL files.

    Args:
        name: Short file name for the part, e.g. 'plate_with_holes'.
        code: Python code that starts with 'import cadquery as cq', uses
            millimetres, and assigns the final solid to a variable named result.
    """
    try:
        err = _check(code)
    except SyntaxError as e:
        return f"Syntax error: {e}"
    if err:
        return err
    base = _safe(name, "part")
    step, stl = OUT / "cad" / f"{base}.step", OUT / "cad" / f"{base}.stl"
    script = (code + "\n\nimport cadquery as _cq\n"
              f'_cq.exporters.export(result, r"{step}")\n'
              f'_cq.exporters.export(result, r"{stl}")\n')
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False,
                                     encoding="utf-8") as f:
        f.write(script)
    try:
        r = subprocess.run([sys.executable, f.name], capture_output=True,
                           text=True, timeout=90)
    except subprocess.TimeoutExpired:
        return "CadQuery timed out."
    finally:
        os.unlink(f.name)
    if r.returncode != 0:
        return "CadQuery error: " + r.stderr[-400:]
    os.startfile(stl)
    return f"Built {base}. Saved STEP and STL in {OUT / 'cad'}"


# ---------------- CODING ----------------
def save_code(filename: str, code: str) -> str:
    """Save code to a file in the assistant's code folder.

    Args:
        filename: File name with extension, e.g. 'sort.py'.
        code: The full source code.
    """
    p = Path(filename)
    if p.suffix.lower() not in {".py", ".c", ".cpp", ".js", ".html", ".txt", ".md"}:
        return "File type not allowed."
    path = OUT / "code" / p.name
    path.write_text(code, encoding="utf-8")
    return f"Saved {path}"


# ---------------- LEVELS ----------------
SCHOLAR = (
    "You are a study assistant for a B.Tech Biotechnology student. Use ONLY "
    "material the user has shared in this conversation; if something is "
    "outside it, say so clearly instead of filling the gap. Never change "
    "symbols or constants in formulas; copy them exactly as given. If the "
    "material is unclear, ask instead of guessing. Before starting an "
    "assignment, confirm topics, files, deadline and format. For numerical "
    "problems use: Given, Find, Formula, Substitution, Answer with units, then "
    "a quick sanity check (units, sign, magnitude). For notes use: topic, key "
    "definitions, formulas, one-line why it matters, optional short revision "
    "list. Plain language first, technical terms second. When walking through "
    "numericals, do ONE question at a time in simple English, then stop and "
    "wait for the user to try it. Reply in English unless the user clearly writes in another language, then use that language.")

MODES = {
    "assistant": dict(model="qwen2.5:7b", tools=tools.ALL, prompt=(
        "You are a voice assistant controlling the user's Windows PC. When "
        "asked for an action, call the matching tool; otherwise just answer "
        "briefly. Reply in English unless the user clearly writes in another language, then use that language.")),
    "scholar": dict(model="qwen2.5:7b", tools=[], prompt=SCHOLAR),
    "coding": dict(model="qwen2.5-coder:7b", tools=[save_code], prompt=(
        "You are a coding assistant. Give correct, minimal, well-commented "
        "code. Explain briefly. Use save_code only when asked to save a file.")),
    "cad": dict(model="qwen2.5-coder:7b", tools=[build_cad_part], prompt=(
        "You are a CAD assistant using CadQuery in millimetres. When the user "
        "describes a part, call build_cad_part with CadQuery code that assigns "
        "the final solid to `result`. If the tool returns an error, fix the "
        "code and call it again. State the dimensions you used.")),
    "graph": dict(model="qwen2.5:7b", tools=[plot_graph, read_clipboard], prompt=(
        "You make graphs. When the user gives coordinates and parameters, call "
        "plot_graph with them. If data is on the clipboard, call read_clipboard "
        "first. Ask for anything missing (axis labels, units) instead of "
        "guessing. After plotting, repeat the fit equation if there is one.")),
}