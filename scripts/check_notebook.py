"""Validate and execute the offline notebook with the installed Python kernel."""

from pathlib import Path

import nbformat
from nbclient import NotebookClient

PATH = Path(__file__).resolve().parents[1] / "notebooks/lab.ipynb"
notebook = nbformat.read(PATH, as_version=4)
nbformat.validate(notebook)
NotebookClient(notebook, timeout=90, kernel_name="python3").execute(cwd=str(PATH.parent))
print(f"Validated and executed {len(notebook.cells)} notebook cells.")
