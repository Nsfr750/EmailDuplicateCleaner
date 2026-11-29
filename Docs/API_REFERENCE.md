# API Reference

This document provides detailed information about the EmailDuplicateCleaner API for developers and integrators.

## Table of Contents

1. [Core Modules](#core-modules)
2. [Email Analysis](#email-analysis)
3. [Storage](#storage)
4. [Utilities](#utilities)
5. [Web API](#web-api)
6. [Usage Examples](#usage-examples)

## Core Modules

### `api.py` (public facade — recommended)

Stable entry point for external integrations; internal module names may
change, these symbols are kept compatible within 2.x.

```python
from api import EmailCleanerAPI

cleaner = EmailCleanerAPI('thunderbird')
profiles = cleaner.detect_profiles()
folders = cleaner.list_folders()
groups = cleaner.scan(folders[0], criteria='strict')
deleted, errors = cleaner.delete_duplicates(keep='first')
content = cleaner.get_email_content(0, 0)
filtered = cleaner.filter_groups(sender='boss@corp.com')
```

| Method | Description |
| ------ | ----------- |
| `detect_profiles(client_type=None)` | Profile directories for the selected client |
| `list_folders(client_type=None)` | Discovered mail folders (`path`, `type`, `display_name`, `client`) |
| `scan(folder_info, criteria='strict', use_cache=True, chunk_size=100)` | Scan one folder, returns duplicate groups |
| `scan_all(criteria='strict', use_cache=True)` | Scan every folder, returns `{display_name: groups}` |
| `delete_duplicates(group_indices=None, keep='first')` | Returns `(deleted_count, errors)`; `keep` = `first`/`last`/`interactive` |
| `get_email_content(group_index, message_index)` | Full content of one message (lazy-loads from the mailbox) |
| `filter_groups(**filters)` | Filter last scan (`sender`, `subject`, `folder`, `min_count`, `date_from`, `date_to`) |
| `register_detection_strategy(name, func)` | Register a plugin criterion usable via `criteria=name` |
| `read_mbox(path)` | Open an mbox file directly |

Also re-exported: `DuplicateEmailFinder`, `EmailClientManager`,
`DetectionStrategy`, `register_strategy`, `get_strategy`,
`list_strategies`, `filter_duplicate_groups`, `__version__`.

### `struttura/detectors.py` (plugin system)

Custom duplicate-detection strategies. A strategy maps an
`email.message.Message` to a key string; equal keys = duplicates.

```python
from struttura.detectors import register_strategy, DetectionStrategy

@register_strategy('subject-only')
def by_subject(msg):
    return (msg.get('Subject') or '').strip().lower()

class LooseSubject(DetectionStrategy):
    name = 'loose-subject'
    def compute_hash(self, msg):
        return ' '.join((msg.get('Subject') or '').lower().split())

register_strategy('loose-subject', LooseSubject)
```

Registered names work wherever a criterion is accepted (`--criteria`,
`scan()`, `EmailCleanerAPI.scan`) and take precedence over the built-in
`strict`/`content`/`headers`/`subject-sender`.

### `struttura/scheduler.py` (automatic scans)

- `install_schedule(frequency, scan_args=None)`: install a recurring scan (`daily`, `weekly`, `monthly`) via Task Scheduler (Windows) or cron (Linux/macOS)
- `remove_schedule()`: remove the scheduled scan
- `is_scheduled() -> bool`: whether a scheduled scan exists

CLI equivalent: `python email_duplicate_cleaner.py --schedule weekly` / `--unschedule`.

### `email_duplicate_cleaner.py`

Main entry point (CLI) and core duplicate-detection engine.

**Client handler classes** (all derive from `BaseEmailClientHandler`):

- `BaseEmailClientHandler`
  - `find_profile_paths() -> List[str]`: Locate profile directories for the client
  - `find_mail_folders() -> List[Dict[str, Any]]`: Find mail folders inside the profiles
- `ThunderbirdMailHandler`: Mozilla Thunderbird profiles (`profiles.ini` aware)
- `AppleMailHandler`: Apple Mail mailboxes
- `OutlookHandler`: Microsoft Outlook stores
- `GenericMailHandler`: Generic MBOX/EML directories

**`EmailClientManager`** — aggregates the handlers:

- `get_all_mail_folders() -> List[Dict[str, Any]]`: Folders from every detected client
- `get_client_folders(client_name: str) -> List[Dict[str, Any]]`: Folders for one client

  (`"thunderbird"`, `"apple_mail"`, `"outlook"`, `"generic"`)

**`DuplicateEmailFinder`** — duplicate detection and removal:

- `compute_email_hash(msg, method: str) -> str`: Hash a message; `method` is one of `strict` (Message-ID + Date + From + Subject + body), `content` (body only), `headers` (headers only) or `subject-sender`
- `scan_folder(folder_info, hash_method='xxh64', chunk_size=100, use_cache=True) -> List[Dict[str, Any]]`: Scan a folder and return duplicate groups; `hash_method` accepts the detection criteria above (the CLI passes `--criteria` here)
- `display_duplicate_groups(limit: int | None)`: Print groups to the console
- `get_email_content(group_idx: int, msg_idx: int) -> Dict[str, Any]`: Full content of one email in a group
- `delete_duplicates(group_indices: List[int], selection_method: str = 'keep-first') -> Tuple[int, List[str]]`: Delete duplicates, returns `(deleted_count, errors)`

**Module functions:**

- `create_test_mailbox() -> Tuple[str, str]`: Build a temporary demo mailbox, returns `(temp_dir, profile_path)`
- `main()`: CLI entry point (`--gui`, `--scan-path`, `--scan-all`, `--client`, `--criteria`, `--auto-clean`, `--list-folders`, `--schedule`, `--unschedule`, `--demo`)

## Email Analysis

### `email_analyzer.py`

Statistical analysis over scanned emails.

**`EmailAnalyzer`**:

- `__init__(duplicate_finder=None)`: Optionally reuse a `DuplicateEmailFinder`
- `analyze_senders(messages) -> Dict[str, Any]`: Top senders and domains
- `analyze_timeline(messages) -> Dict[str, Any]`: Email volume over time
- `analyze_attachments(messages) -> Dict[str, Any]`: Attachment types, sizes, frequencies
- `analyze_threads(messages) -> Dict[str, Any]`: Conversation threads
- `analyze_duplicates(messages, ...) -> Dict[str, Any]`: Detailed duplicate insights
- `generate_report(messages, ...)`: Build the full analysis report
- `export_report(output_format: str = 'json', output_file: str = None) -> str`: Export as `json`, `csv`, `html` or `pdf` (PDF requires `reportlab`)

## Storage

### `models.py` / `db_init.py`

Flask-SQLAlchemy models used by the web interface history and settings.

**Models:**

- `ScanHistory`: One row per scan (client, folders, criteria, totals)
- `EmailCleanRecord`: One row per cleaning operation
- `UserSettings`: Persisted user preferences
- `FilterSettings`, `EmailStatistics`, `CleaningStatistics`

**`db_init.py` functions:**

- `create_app() -> Flask`: App factory with database setup
- `init_db()`: Create tables
- `add_scan_history(...) -> int`: Store a scan, returns its id
- `add_clean_record(...)`: Store a cleaning operation
- `get_scan_history(limit: int = ...)`: Recent scans
- `get_user_settings()` / `update_user_settings(settings_dict)`

## Utilities

- `struttura/logger.py`: Centralized logging (`logger`, `setup_logging`, `ThreadSafeLogger`)
- `struttura/version.py`: `get_version()`, `get_version_info()`, `check_version_compatibility()`
- `struttura/updates.py`: `UpdateChecker` for GitHub release checks
- `struttura/help.py`: `Help.show_help(parent)` dialog and `get_help_content()` for the web UI
- `lang/lang_manager.py`: `language_manager.get(key, **kwargs)` / `get_string(key, ...)`

## Web API

`email_cleaner_web.py` exposes a JSON API on `http://localhost:5000`. All endpoints return `{"success": bool, ...}`; failures always include a `"message"` field. There is no authentication — bind it to localhost for anything other than local use.

### Endpoints

| Method | Path | Description |
| ------ | ---- | ----------- |
| `POST` | `/api/find_folders` | Find mail folders (`{"client": "all"}` or a client id) |
| `POST` | `/api/scan_custom_folder` | Scan an absolute custom path (`{"folder_path": "..."}`) |
| `GET` | `/api/run_demo` | Create a demo mailbox and list its folders |
| `POST` | `/api/scan_folders` | Start a background scan (`{"folder_indices": [int], "criteria": "strict", "auto_clean": false, "client": "all"}`) |
| `GET` | `/api/get_results` | Current duplicate groups |
| `GET` | `/api/view_email/<group_index>/<email_index>` | Full content of one email |
| `POST` | `/api/clean_groups` | Clean specific groups (`{"group_indices": [int]}`) |
| `POST` | `/api/clean_all_groups` | Clean every duplicate group |
| `GET` | `/api/get_logs` | Console output, current `status` and `scan_complete` flag |

Pages: `/` (scan UI), `/results`, `/history`, `/settings`, `/help`.

### Examples

Find all mail folders:

```bash
curl -X POST http://localhost:5000/api/find_folders \
     -H "Content-Type: application/json" \
     -d '{"client": "all"}'
```

```json
{"success": true, "folders": [{"display_name": "Inbox"}, ...]}
```

Start a scan of folders 0 and 2 using the `content` criterion:

```bash
curl -X POST http://localhost:5000/api/scan_folders \
     -H "Content-Type: application/json" \
     -d '{"folder_indices": [0, 2], "criteria": "content"}'
```

Poll status and logs while the background scan runs:

```bash
curl http://localhost:5000/api/get_logs
```

```json
{"logs": "Scanning 2 folders...", "status": "Scanning in progress...", "scan_complete": false}
```

Fetch results and clean group 0:

```bash
curl http://localhost:5000/api/get_results
curl -X POST http://localhost:5000/api/clean_groups \
     -H "Content-Type: application/json" \
     -d '{"group_indices": [0]}'
```

### Error Responses

Errors are returned as JSON with HTTP 200:

```json
{"success": false, "message": "No folders selected"}
```

Common messages: `No folders selected`, `Invalid folder selection`, `A scan is already in progress`, `A cleaning operation is already in progress`, `No duplicate groups to clean`, `Invalid group index: N`.

## Usage Examples

### Scan a folder programmatically

```python
from email_duplicate_cleaner import EmailClientManager, DuplicateEmailFinder

manager = EmailClientManager()
folders = manager.get_client_folders("thunderbird")

finder = DuplicateEmailFinder()
for folder in folders:
    groups = finder.scan_folder(folder, "strict")
    print(f"{folder['display_name']}: {len(groups)} duplicate groups")
```

### Delete duplicates, keeping the first occurrence

```python
deleted, errors = finder.delete_duplicates(
    group_indices=[0, 1, 2],
    selection_method="keep-first",
)
print(f"Deleted {deleted} emails, {len(errors)} errors")
```

### Generate an analysis report

```python
from email_analyzer import EmailAnalyzer

analyzer = EmailAnalyzer(finder)
messages = [m for g in finder.duplicate_groups for m in g["messages"]]
report = analyzer.generate_report(messages)
analyzer.export_report(output_format="json", output_file="report.json")
```
