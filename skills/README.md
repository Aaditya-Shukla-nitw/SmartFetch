# Local Reference Skills (`skills/`)

This folder holds local copies of the Qt and PySide6 reference skills used when designing, building, auditing, and testing the SmartVault desktop UI. Read the relevant `SKILL.md` (and its sub-skills or references) before making non-trivial Qt/PySide6 changes.

| Folder | Focus | When to read it | Upstream source |
|---|---|---|---|
| [`pyqt/`](./pyqt/SKILL.md) | Core PyQt6/PySide6 architecture, signals/slots, widgets, threading, dialogs, QSS styling, testing | Whenever working on Qt architecture, `QThread`/`QThreadPool` lifecycles, item views, dialogs, QSS, or Qt tests | [CodeAtCode/oss-ai-skills (`frameworks/pyqt`)](https://github.com/CodeAtCode/oss-ai-skills/tree/master/frameworks/pyqt) (see `pyqt/UPSTREAM_LICENSE.txt`) |
| [`qt-ui-design/`](./qt-ui-design/SKILL.md) | Official Qt UI design principles, hierarchy, layout rhythm, and desktop polish | Whenever redesigning screens, spacing, typography, or layout responsiveness | [TheQtCompanyRnD/agent-skills (`skills/qt-ui-design`)](https://github.com/TheQtCompanyRnD/agent-skills/tree/main/skills/qt-ui-design) (see `qt-ui-design/LICENSE.txt`) |
| [`py-side6-gui-design/`](./py-side6-gui-design/SKILL.md) | PySide6 desktop GUI patterns, accessibility guide, interaction patterns, performance checklist, and UI audit script | Whenever auditing or polishing accessibility, focus states, interaction feedback, or UI performance | [Joey-1123/opencode-v2-skills (`skills/py-side6-gui-design`)](https://github.com/Joey-1123/opencode-v2-skills/tree/main/skills/py-side6-gui-design) (see `py-side6-gui-design/UPSTREAM_LICENSE.txt`) |
| [`microsoft-store-publisher/`](./microsoft-store-publisher/SKILL.md) | Microsoft Store MSIX packaging, Partner Center identity, WACK validation (`inspect-msix.ps1`, `invoke-wack.ps1`), and submission checklists | Whenever building, validating, or submitting an MSIX package to the Microsoft Store | [github/awesome-copilot (`skills/microsoft-store-publisher`)](https://github.com/github/awesome-copilot/tree/main/skills/microsoft-store-publisher) |
| [`package-python-exe/`](./package-python-exe/SKILL.md) | Packaging Python desktop apps into Windows `.exe` + Inno Setup installers cleanly (AV hygiene, CWD tests, version metadata) | Whenever packaging, troubleshooting frozen builds, or updating Inno Setup installers | [AhmedMedani01/package-python-exe (`skills/package-python-exe`)](https://github.com/AhmedMedani01/package-python-exe/blob/main/skills/package-python-exe/SKILL.md) |
| [`app-distribution-template/`](./app-distribution-template/README.md) | Single-config GitHub Actions build & release workflow, hidden-import diagnostics, and unsigned first-launch guidance | Whenever updating CI release workflows or diagnosing frozen hidden imports | [joshlee84/app-distribution-template](https://github.com/joshlee84/app-distribution-template) |

## Quick routing inside `skills/pyqt/`

- **Signals, slots, timers, settings:** [`pyqt/core/SKILL.md`](./pyqt/core/SKILL.md)
- **Widgets, layouts, item views, event filters:** [`pyqt/widgets/SKILL.md`](./pyqt/widgets/SKILL.md)
- **Worker threads, `QThreadPool`, safe shutdown:** [`pyqt/threading/SKILL.md`](./pyqt/threading/SKILL.md)
- **Dialogs & confirmations:** [`pyqt/dialogs/SKILL.md`](./pyqt/dialogs/SKILL.md)
- **QSS styling & themes:** [`pyqt/styling/SKILL.md`](./pyqt/styling/SKILL.md)
- **Qt testing patterns:** [`pyqt/testing/SKILL.md`](./pyqt/testing/SKILL.md)

> Note: Keep project rules in [`AGENTS.md`](../AGENTS.md) as the top authority whenever a generic skill conflicts with a SmartVault-specific guardrail (for example, Windows OLE drag-in deferral or ONNX memory hygiene).
