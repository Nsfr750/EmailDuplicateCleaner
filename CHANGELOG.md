# 📋 Changelog

All notable changes to Email Duplicate Cleaner will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## 🚧 [Unreleased] — 2.6.0

### 🛠 Fixed

- **Core**: fixed `_process_mailbox_chunked` passing semantic criteria (e.g. `strict`) to `hashlib.new()`, which silently produced zero duplicates on the optimized scan path; semantic criteria now go through `compute_email_hash` and raw algorithms through `compute_email_hash_fast`
- **Core**: fixed the `DuplicateEmailFinder` name imported by the Web UI and CLI but never defined — it is now an alias of `EmailClientManager`, which owns scanning/grouping/deletion
- **Web UI**: fixed `/api/scan_folders` calling the non-existent `scan_folders_for_duplicates` function and removed unreachable dead code
- **Web UI**: fixed `request.json` being accessed from the scan thread outside the Flask request context, which aborted scans before history was recorded
- **Web UI**: fixed `/api/clean_all_groups` calling `api_clean_groups` with an ignored `json=` keyword; cleaning logic extracted into `start_cleaning_thread`
- **Web UI**: fixed demo temp directory and stdout capture being torn down after every request (`teardown_appcontext` replaced with an `atexit` handler)
- **Web UI**: added missing `POST` method to the "Clean All" request and escaped email/folder fields injected into the DOM (`static/js/script.js`)
- **Web UI**: added the missing `get_help_content()` in `struttura/help.py` (shared with the GUI help dialog) that prevented the web app from starting
- **GUI**: fixed wrong translation keys (`app.title`, `status.ready`, `status.language_changed`, `error.language_change_failed`) and wrong tab indices in `retranslate_ui`
- **GUI**: translated previously hardcoded messages (warnings, dialogs, toolbar, status bar) and removed duplicated startup logging
- **Build**: fixed null byte in `setup/update_installer_version.py`; updated copyright text to 2024-2026
- **Installer**: removed duplicated `WriteUninstaller`, fixed `README.md` references, and fixed shortcuts/finish page for the multi-mode installer (`setup/big-installer.nsi`)
- **Packaged GUI (Nuitka onefile)**: fixed the exe silently dying at startup — PySide6's `shibokensupport` feature hook calls `inspect.getsource()` on every imported module and crashed with `AttributeError: '_SixMetaPathImporter' object has no attribute '_path'` on `six.moves` modules pulled in by `urllib3` 1.26 (`import requests`); upgraded to `urllib3` 2.x and made the `requests` import lazy in `struttura/updates.py`
- **Packaged GUI**: guarded the module-level `import markdown` in `struttura/help.py` and `import send2trash` in `struttura/view_log.py` — both are optional with fallbacks and a missing package killed the exe during imports
- **Packaged GUI**: `ThreadSafeLogger` created a `QTimer` before `QApplication` existed; the daily-rotation timer now uses `threading.Timer`
- **Packaged GUI**: `sys.stdout`/`sys.stderr` are `None` in windowed builds — stdout now routes to `os.devnull` and stderr to `logs/stderr.log` so startup errors are captured instead of aborting silently; `main()`'s `input()` prompt is guarded for `sys.stdin is None`
- **GUI**: fixed `HelpDialog.closeEvent` ignoring the close event and calling `close()` again on animation finish — an infinite loop that made the dialog flash instead of closing; a `_closing` flag now accepts the event on the second pass
- **GUI**: fixed `SponsorDialog` `NameError` in the no-QR fallback branch (`github_label`/`paypal_label` → `github_button`/`paypal_button`) and the Monero field showing `XMR XMR ...` placeholder text instead of the real address
- **GUI**: deleting the currently active log file failed with `WinError 32` — `LogViewer.delete_log` now releases the matching `FileHandler` first and recreates it afterwards so logging continues to a fresh file
- **GUI**: `show_traceback` no longer opens the error dialog for `KeyboardInterrupt`/`SystemExit` (delegates to `sys.__excepthook__`) and the `QApplication` cleanup check now actually fires
- **Build scripts**: `gui.bat`/`cli.bat` had wrong paths (`github\EmailDuplicateCleaner` missing the `Python\` segment) and `--plugin-enable=tk-inter`; both now delegate to `python setup/comp.py`
- `setup/update_installer_version.py` now updates both `installer.nsi` and `big-installer.nsi` and writes `LegalCopyright` matching the `${PUBLISHER}` convention

### 🆕 Added

- `api.py`: stable public API (`EmailCleanerAPI`) for external integrations — profile detection, folder listing, scanning, deletion, content access and result filtering
- `struttura/detectors.py`: plugin system for custom duplicate-detection strategies — function callables, `DetectionStrategy` subclasses, and decorator registration; usable via `--criteria` and `scan()`
- `struttura/scheduler.py` + `--schedule daily|weekly|monthly` / `--unschedule` CLI options: automatic scan scheduling via Windows Task Scheduler or cron
- `ui/first_run_wizard.py`: guided first-run wizard (client selection + profile auto-detection check), shown once and persisted via `QSettings`
- `EmailAnalyzer.export_report('pdf')`: PDF reports via reportlab, and a detailed styled HTML report with per-section tables
- Advanced result filters (sender/subject/folder/min count/date range): shared `filter_duplicate_groups()` helper, a filter bar in the GUI Results tab, and a `/api/filter_results` endpoint + filter form in the Web UI
- Red "Quit"/"Esci" exit button at the bottom-right of the main window — closes via `closeEvent` so settings are saved, and retranslates on language change
- `setup/build_common.py`: shared Nuitka build logic (version parsing, cleanup, base arguments, runner)
- `setup/comp.py`: unified build driver (`--target gui|cli|web|all`, `--clean`, `--debug`)
- ~75 missing translation keys added to `lang/en.json` and `lang/it.json`; completed untranslated Italian strings
- Practical examples in `Docs/USER_GUIDE.md` and a real-endpoint `Docs/API_REFERENCE.md`

### 🔄 Changed

- Message objects are no longer kept in memory after scanning: duplicate groups store `path`+`key` and `get_email_content()` re-parses messages lazily; `gc.collect()` runs after each scan (large-mailbox memory usage)
- Thunderbird auto-detection now reads `installs.ini`, matches `.default-release`/`.default-esr`/`.default-nightly` profiles and the Thunderbird Portable `Data/profile` layout; Outlook detection is case-insensitive, covers `.nst` files and more install paths
- CLI `--criteria` is no longer restricted to the built-in values so plugin strategies and raw hash algorithms can be used
- `setup/comp-GUI.py`, `setup/comp-CLI.py` and `setup/comp-web.py` now share the common build logic in `build_common.py`
- The startup splash screen was removed — the main window now appears immediately
- `requirements.txt`: added missing `markdown` dependency (used by `struttura/help.py`) and `reportlab` for PDF report export

## 🚀 [2.5.2] - 2025-08-18

### 🛠 Fixed

- Updated version information in all relevant files
- Fixed version number display in the about dialog
- Updated documentation to reflect the latest changes

## 🚀 [2.5.1] - 2025-08-17

### 🛠 Fixed

- Fixed QAction import error in PySide6 GUI implementation
- Updated language files with complete English translations
- Added missing GPL-3.0 license file
- Fixed version number in various UI elements

### 🔄 Changed

- Improved error handling in GUI initialization
- Updated dependencies in requirements.txt

## 🚀 [2.5.0] - 2025-06-27

### 🆕 Added

- ✨ **Email Analysis Features**:
  - Added comprehensive email analysis capabilities
  - New Analysis tab in the UI with multiple analysis types:
    - Sender analysis (top senders and domains)
    - Timeline analysis (email patterns over time)
    - Attachment analysis (file types, sizes, frequencies)
    - Thread analysis (conversation threads)
    - Duplicate analysis (detailed insights)
  - Export analysis reports in multiple formats (Text, HTML, JSON)
  - Support for both English and Italian languages

### 🔧 Changed

- ⬆️ Updated version to 2.5.0
- 🌐 Added new UI strings for the analysis features
- 📊 Enhanced README with new analysis capabilities

## 🚀 [2.4.0] - 2025-06-18

### 🐛 Fixed

- 🌐 Web Interface:
  - Resolved critical routing errors by adding missing `@app.route` decorators to all API endpoints
  - Corrected a JavaScript typo (`hystoryTab` -> `historyTab`) that prevented the history tab from functioning
  - Improved template handling to prevent unnecessary file operations
  - Strengthened error handling within API endpoints to provide clearer feedback
  - Ensured proper database session management to prevent resource leaks

## 🚀 [2.3.0] - 2025-05-20 (Stable)

### 🆕 Added

- 🌐 Modern Web Interface:
  - Fully responsive web interface built with Flask
  - Dark/light mode toggle
  - Real-time updates and interactive previews
- 📚 Comprehensive Help System:
  - Dynamic help content with multiple sections
  - Integrated into GUI menu
  - Detailed documentation for all features
- 🛠️ Development Tools:
  - Enhanced testing framework
  - Improved code formatting tools
  - Better type checking

### 🔧 Changed

- 🏗️ Architecture:
  - Complete rewrite of web interface
  - Improved database management with SQLAlchemy
  - Enhanced error handling throughout the application
- 📦 Dependencies:
  - Updated Flask and related packages
  - Added new development tools
  - Improved package management

### 🐛 Fixed

- 🔍 Web Interface:
  - Resolved routing issues
  - Fixed template rendering problems
  - Improved state management
- 🖥️ UI/UX:
  - Enhanced dark mode implementation
  - Fixed layout inconsistencies
  - Improved form handling

### 🔬 Technical Enhancements

- Performance improvements
- Better memory management
- Enhanced logging system
- Improved test coverage

## 🚀 [2.2.4] - 2025-05-15 (Beta)

### 🆕 Added

- 📄 Separate modular components:
  - `about.py`: Dedicated About dialog module
  - `sponsor.py`: Comprehensive sponsor information module
  - `version.py`: Advanced version management system
- 🌐 Enhanced documentation
  - Improved README with detailed project information
  - Added badges and shields

### 🔧 Changed

- 🏗️ Architectural Improvements:
  - Refactored GUI code for better modularity
  - Improved code organization
  - Enhanced separation of concerns
- 📊 Version management:
  - Updated to version 2.2.4
  - Implemented more robust version compatibility checks

### 🐛 Fixed

- 🔍 Version Management:
  - Resolved syntax errors in version compatibility functions
  - Improved error handling mechanisms
- 🖥️ UI Stability:
  - Minor bug fixes in GUI components
  - Enhanced error reporting

### 🔬 Technical Enhancements

- Improved type hinting
- Enhanced logging capabilities
- Optimized import structures

## 🌟 [2.2.3] - 2025-05-10

### 🆕 Added

- 🚀 Initial release of Email Duplicate Cleaner
- 📧 Core Functionality:
  - Email scanning engine
  - Duplicate removal capabilities
- 🌐 Multi-client Support:
  - Thunderbird
  - Apple Mail
  - Microsoft Outlook
  - Generic mbox/maildir formats

## 🔧 [2.2.2] - 2025-05-05

### 🆕 Added

- 🌓 Dark mode support
- 🐞 Enhanced debugging capabilities
- 🚀 Performance optimizations

### 🔧 Changed

- 🎨 Improved user interface
- 📊 Refined duplicate detection algorithms

## 🐞 [2.2.1] - 2025-04-25

### 🔧 Fixed

- 🐛 Minor bug fixes
- 🚀 Performance improvements
- 🔍 Stability enhancements

## 🎉 [2.2.0] - 2025-04-15

### 🆕 Added

- 🚀 Initial beta release
- 🔍 Core duplicate detection functionality
- 🌐 Basic multi-interface support

### 🔬 Notes

- 🧪 Experimental features
- 🚧 Ongoing development

---

🔍 **Legend**:

- 🆕 Added
- 🔧 Changed
- 🐛 Fixed
- 🚀 New Feature
- 🌐 Improvement

## [1.2.0-rc] - 2025-06-19

### Added

- **GUI**: Added multi-selection of mailboxes and folders using `Shift+Arrow Keys` and `Ctrl+Arrow Keys` for a more efficient workflow.

### Fixed

- **GUI**: Fixed a `_tkinter.TclError` crash caused by mixing `pack` and `grid` geometry managers within the same frame.
- **GUI**: Fixed an `AttributeError` on startup by ensuring event bindings are set only after the corresponding widgets have been created.
- **GUI**: Restored automatic scrolling to ensure the active item is always visible when navigating lists with the keyboard.
- **GUI**: Corrected an `IndentationError` that prevented the application from starting.

## [1.1.0]

### Added

- New `AppMenu` class in `struttura/menu.py` to handle menu creation and management.
- Dynamic language switching for all menu and UI elements.

### Changed

- **Refactored** GUI menu creation by detaching it from `email_cleaner_gui.py` and moving it to `struttura/menu.py`.
- Updated all auxiliary windows (`About`, `Help`, `Sponsor`) to be Toplevel subclasses with static `show` methods.
- Replaced local frames with `LabelFrame` widgets in the Scan tab for better UI organization.

### Fixed

- `NameError` in `struttura/menu.py` caused by incorrect variable scope.
- `AttributeError` in `email_cleaner_gui.py` during language switching due to typos and incorrect widget references.
- `TabError` in `struttura/menu.py` due to inconsistent indentation.
- `SyntaxError` in `struttura/about.py`.
- Missing and incorrect translation keys in `lang/lang.py`.

## [1.0.0] - 2025-04-25

### Fixed

- Minor bug fixes
- Performance improvements

## [0.5.0] - 2025-04-15

### Added

- Initial beta release
- Core email duplicate detection functionality
