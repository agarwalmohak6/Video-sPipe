"""
Assembles the 5 clean cells into whatif_shorts_v3.ipynb
Run: python3 build_notebook.py
"""
import json, os

CELLS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cells")

cell_files = [
    "cell1_setup.py",
    "cell2_script.py",
    "cell3_audio.py",
    "cell4_toon_render.py",
    "cell5_assemble.py",
]

cell_ids = [
    "cell-setup",
    "cell-script",
    "cell-audio",
    "cell-toon-render",
    "cell-assemble",
]

cells = []
for fname, cell_id in zip(cell_files, cell_ids):
    path = os.path.join(CELLS_DIR, fname)
    with open(path, "r") as f:
        source = f.read()
    lines = source.splitlines(keepends=True)
    if lines and lines[-1].endswith("\n"):
        lines[-1] = lines[-1][:-1]
    cells.append({
        "cell_type": "code",
        "execution_count": None,
        "id": cell_id,
        "metadata": {},
        "outputs": [],
        "source": lines,
    })

notebook = {
    "metadata": {
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python", "version": "3.10.0"},
        "kaggle": {
            "accelerator": "nvidiaTeslaT4",
            "dataSources": [],
            "isInternetEnabled": True,
            "language": "python",
            "sourceType": "notebook",
            "isGpuEnabled": True,
        },
    },
    "nbformat": 4,
    "nbformat_minor": 5,
    "cells": cells,
}

out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "whatif_shorts_v3.ipynb")
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(notebook, f, indent=1, ensure_ascii=False)

print(f"Notebook written -> {out_path}")
for i, (fname, c) in enumerate(zip(cell_files, cells)):
    print(f"  Cell {i+1}: {fname} ({len(c['source'])} lines)")
