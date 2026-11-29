# ✅ Email Duplicate Cleaner – To-Do List

Tasks and planned improvements for Email Duplicate Cleaner, aligned with the [Roadmap](Docs/ROADMAP.md).
Current version: **2.6.0** — the project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## 🔧 Short term (2.5.x)

### UX improvements

- [x] Refine error messages and user feedback in the GUI (`email_cleaner_gui.py`)
- [x] Refine error messages and user feedback in the Web UI (`email_cleaner_web.py`)
- [x] Improve help texts and translations (IT/EN) in `lang/en.json` and `lang/it.json`

### Build & packaging

- [x] Consolidate build scripts for GUI/CLI/Web (`setup/build_common.py`, `setup/comp.py`, `setup/comp-GUI.py`, `setup/comp-CLI.py`, `setup/comp-web.py`)
- [x] Refine the NSIS installer (launchers for all modes in `setup/big-installer.nsi`, fixes in `setup/installer.nsi`)

### Documentation

- [x] Add more practical examples to `Docs/USER_GUIDE.md`
- [x] Add more practical examples to `Docs/API_REFERENCE.md`

## 🎯 Medium term (2.6.x)

### Analysis features

- [x] Change version to 2.6.0
- [x] Export detailed analysis reports (HTML/PDF)
- [x] Add advanced filters in GUI/Web for analysis and scan results

### Email client integration

- [x] Improve auto-detection of email profiles (Thunderbird/Outlook)
- [x] Add a guided wizard for first-time account setup

### Performance & scalability

- [x] Optimize scanning for very large mailboxes
- [x] Improve memory management during long scans
- [x] Stable public API for external integrations
- [x] Support custom duplicate-detection strategies (plugin system)
- [x] Automatic scan scheduling (Task Scheduler/cron integrations)

## 🚀 Long term (3.x)

- [ ] Native packaging for multiple OSes (Windows, possible macOS/Linux desktop ports)

## 📌 Notes

- Completed work is documented in [CHANGELOG.md](CHANGELOG.md).
- This list is indicative and may change based on feedback, priorities, and critical bugs/security issues.
