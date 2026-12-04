# NextGenFileSystem (SFS)

Fast, local, privacy-first **Visual Semantic Image Search** for Windows using **Apple `MobileCLIP-S0` (ONNX)** and **SQLite + `sqlite-vec`**.

- Pure visual semantic search over local images (no cloud, no GPU required).
- Shared `contents` deduplication (identical copies share one vector).
- Live `watchdog` + Windows NTFS File ID sync (moving/renaming files or folders updates paths with zero re-embedding).
- Includes both a Typer CLI (`sfs`) and a FastAPI local REST API.

## Quick Start

```powershell
# Index a folder of images
.\.venv\Scripts\python.exe -m sfs.cli index "C:\path\to\images"

# Search visually
.\.venv\Scripts\python.exe -m sfs.cli search "a guy in a suit"

# Watch folders in real time
.\.venv\Scripts\python.exe -m sfs.cli watch "C:\path\to\images"

# Start the local FastAPI server
.\.venv\Scripts\python.exe -m sfs.cli serve --port 8765

# Run automated tests
.\.venv\Scripts\python.exe -m pytest -v
```
