#!/usr/bin/env python3
"""
Scheduled scan management for Email Duplicate Cleaner 2.6.0.

Installs/removes a recurring scan using the platform's native scheduler:
- Windows: Task Scheduler (schtasks.exe)
- Linux/macOS: cron (crontab)

Copyright (C) 2024-2026 Nsfr750 - All rights reserved.
Licensed under GPLv3. See LICENSE for details.
"""

import os
import sys
import subprocess
import platform
from typing import Any, Dict, Optional

TASK_NAME = 'EmailDuplicateCleanerScan'
CRON_MARKER = '# EmailDuplicateCleaner scheduled scan'
VALID_FREQUENCIES = ('daily', 'weekly', 'monthly')

_CRON_SCHEDULE = {
    'daily': '0 6 * * *',
    'weekly': '0 6 * * 0',
    'monthly': '0 6 1 * *',
}

_SCHTASKS_SCHEDULE = {
    'daily': 'DAILY',
    'weekly': 'WEEKLY',
    'monthly': 'MONTHLY',
}


def _scan_command(scan_args: Optional[Dict[str, Any]] = None) -> str:
    """Build the command line that runs a non-interactive scan."""
    parts = [sys.executable,
             os.path.abspath('email_duplicate_cleaner.py'),
             '--scan-all', '--auto-clean']
    if scan_args:
        if scan_args.get('client') and scan_args['client'] != 'all':
            parts += ['--client', scan_args['client']]
        if scan_args.get('criteria') and scan_args['criteria'] != 'strict':
            parts += ['--criteria', scan_args['criteria']]
        if scan_args.get('scan_path'):
            parts += ['--scan-path', scan_args['scan_path']]
    return subprocess.list2cmdline(parts)


def install_schedule(frequency: str,
                     scan_args: Optional[Dict[str, Any]] = None) -> None:
    """Install a scheduled duplicate scan.

    Args:
        frequency: One of 'daily', 'weekly', 'monthly'.
        scan_args: Optional dict with 'client', 'criteria', 'scan_path',
            'auto_clean' keys forwarded to the scheduled command.

    Raises:
        ValueError: If frequency is not supported.
        RuntimeError: If the platform scheduler call fails.
    """
    if frequency not in VALID_FREQUENCIES:
        raise ValueError(
            f'Invalid frequency "{frequency}". '
            f'Valid values: {", ".join(VALID_FREQUENCIES)}')

    command = _scan_command(scan_args)

    if platform.system() == 'Windows':
        _install_windows_task(frequency, command)
    else:
        _install_cron(frequency, command)


def remove_schedule() -> None:
    """Remove the scheduled scan from the platform scheduler."""
    if platform.system() == 'Windows':
        result = subprocess.run(
            ['schtasks', '/Delete', '/TN', TASK_NAME, '/F'],
            capture_output=True, text=True)
        if result.returncode != 0 and 'cannot find' not in result.stderr.lower():
            raise RuntimeError(
                f'Failed to remove scheduled task: {result.stderr.strip()}')
        print(f'Removed scheduled task "{TASK_NAME}".')
    else:
        _remove_cron()


def is_scheduled() -> bool:
    """Return True if a scheduled scan is currently installed."""
    if platform.system() == 'Windows':
        result = subprocess.run(
            ['schtasks', '/Query', '/TN', TASK_NAME],
            capture_output=True, text=True)
        return result.returncode == 0
    return _cron_has_entry()


def _install_windows_task(frequency: str, command: str) -> None:
    """Create/update a Windows Task Scheduler entry."""
    result = subprocess.run(
        ['schtasks', '/Create', '/TN', TASK_NAME,
         '/SC', _SCHTASKS_SCHEDULE[frequency],
         '/ST', '06:00',
         '/TR', command, '/F'],
        capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(
            f'schtasks failed: {result.stderr.strip() or result.stdout.strip()}')
    print(f'Scheduled {frequency} scan via Task Scheduler '
          f'(task "{TASK_NAME}", runs at 06:00).')


def _install_cron(frequency: str, command: str) -> None:
    """Add a crontab entry marked for later removal."""
    existing = _read_crontab()
    lines = [ln for ln in existing.splitlines()
             if CRON_MARKER not in ln]
    lines.append(f'{_CRON_SCHEDULE[frequency]} {command} {CRON_MARKER}')
    _write_crontab('\n'.join(lines) + '\n')
    print(f'Scheduled {frequency} scan via cron '
          f'({_CRON_SCHEDULE[frequency]}).')


def _remove_cron() -> None:
    """Remove any marked crontab entries."""
    existing = _read_crontab()
    lines = [ln for ln in existing.splitlines() if CRON_MARKER not in ln]
    _write_crontab('\n'.join(lines) + ('\n' if lines else ''))
    print('Removed scheduled scan from crontab.')


def _cron_has_entry() -> bool:
    """Check whether the crontab contains our marker."""
    return CRON_MARKER in _read_crontab()


def _read_crontab() -> str:
    """Return the current user crontab (empty string if none)."""
    result = subprocess.run(['crontab', '-l'],
                            capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else ''


def _write_crontab(content: str) -> None:
    """Replace the user crontab with the given content."""
    result = subprocess.run(['crontab', '-'], input=content,
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(
            f'crontab update failed: {result.stderr.strip()}')
