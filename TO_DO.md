# ✅ Email Duplicate Cleaner – To-Do List

Tasks and planned improvements for Email Duplicate Cleaner, aligned with the [Roadmap](Docs/ROADMAP.md).
Current version: **2.5.2** — the project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## 🔧 Short term (2.5.x)

### UX improvements

- [ ] Refine error messages and user feedback in the GUI (`email_cleaner_gui.py`)
- [ ] Refine error messages and user feedback in the Web UI (`email_cleaner_web.py`)
- [ ] Improve help texts and translations (IT/EN) in `lang/translations.py`

### Build & packaging

- [ ] Consolidate build scripts for GUI/CLI/Web (`setup/comp.py`, `setup/comp-CLI.py`, `setup/comp-web.py`)
- [ ] Refine the NSIS installer (launcher for all modes where applicable)

### Documentation

- [ ] Add more practical examples to `Docs/USER_GUIDE.md`
- [ ] Add more practical examples to `Docs/API_REFERENCE.md`

## 🎯 Medium term (2.6.x)

### Analysis features

- [ ] Export detailed analysis reports (HTML/PDF)
- [ ] Add advanced filters in GUI/Web for analysis and scan results

### Email client integration

- [ ] Improve auto-detection of email profiles (Thunderbird/Outlook)
- [ ] Add a guided wizard for first-time account setup

### Performance & scalability

- [ ] Optimize scanning for very large mailboxes
- [ ] Improve memory management during long scans

## 🚀 Long term (3.x)

- [ ] Native packaging for multiple OSes (Windows, possible macOS/Linux desktop ports)
- [ ] Stable public API for external integrations
- [ ] Support custom duplicate-detection strategies (plugin system)
- [ ] Automatic scan scheduling (Task Scheduler/cron integrations)

## 📌 Notes

- Completed work is documented in [CHANGELOG.md](CHANGELOG.md).
- This list is indicative and may change based on feedback, priorities, and critical bugs/security issues.
