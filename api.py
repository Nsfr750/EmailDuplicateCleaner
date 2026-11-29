#!/usr/bin/env python3
"""
Public API for Email Duplicate Cleaner 2.6.0.

Stable, documented interface for external integrations. Internal module
layout may change between releases; symbols re-exported here are kept
backward-compatible within the 2.x series.

Basic usage::

    from api import EmailCleanerAPI

    cleaner = EmailCleanerAPI('thunderbird')
    profiles = cleaner.detect_profiles()       # verify profile detection
    folders = cleaner.list_folders()           # discover mail folders
    groups = cleaner.scan(folders[0])          # scan one folder
    deleted, errors = cleaner.delete_duplicates()
    content = cleaner.get_email_content(0, 0)  # inspect a message

Copyright (C) 2024-2026 Nsfr750 - All rights reserved.
Licensed under GPLv3. See LICENSE for details.
"""

import logging
import os
import mailbox
from typing import Any, Callable, Dict, List, Optional

from email_duplicate_cleaner import (
    EmailClientManager,
    DuplicateEmailFinder,
    filter_duplicate_groups,
)
from struttura.detectors import (
    DetectionStrategy,
    get_strategy,
    list_strategies,
    register_strategy,
)
from struttura.version import __version__

__all__ = [
    'EmailCleanerAPI',
    'DetectionStrategy',
    'register_strategy',
    'get_strategy',
    'list_strategies',
    'filter_duplicate_groups',
    'DuplicateEmailFinder',
    'EmailClientManager',
    '__version__',
]

logger = logging.getLogger(__name__)


class EmailCleanerAPI:
    """High-level facade over the duplicate-scanning pipeline.

    Wraps EmailClientManager (profile discovery, folder enumeration,
    hashing, grouping, deletion and content access) behind a small
    stable surface suitable for scripts and external integrations.
    """

    def __init__(self, client_type: str = 'all') -> None:
        """Create the API facade.

        Args:
            client_type: Mail client to use ('thunderbird', 'apple_mail',
                'outlook', 'generic', 'all').
        """
        self.client_type = client_type
        self.manager = EmailClientManager()

    # ------------------------------------------------------------------
    # Profile / folder discovery
    # ------------------------------------------------------------------
    def detect_profiles(self,
                        client_type: Optional[str] = None) -> List[str]:
        """Detect mail client profile directories.

        Args:
            client_type: Client to detect ('thunderbird', 'apple_mail',
                'outlook', 'generic'); defaults to the client given at
                construction. 'all' aggregates every handler.

        Returns:
            List of profile directory paths.
        """
        client = client_type or self.client_type
        if client == 'all':
            paths = []
            for handler in self.manager.handlers.values():
                paths.extend(handler.find_profile_paths())
            return paths
        if client not in self.manager.handlers:
            raise ValueError(f'Unknown client type: {client}')
        return self.manager.handlers[client].find_profile_paths()

    def list_folders(self,
                     client_type: Optional[str] = None) -> List[Dict[str, Any]]:
        """Return discovered mail folders.

        Each entry is a dict with at least 'path', 'type',
        'display_name' and 'client' keys.

        Args:
            client_type: Restrict discovery to one client; defaults to
                the client given at construction ('all' = every client).
        """
        client = client_type or self.client_type
        if client == 'all':
            return self.manager.get_all_mail_folders()
        return self.manager.get_client_folders(client)

    # ------------------------------------------------------------------
    # Scanning
    # ------------------------------------------------------------------
    def scan(self, folder_info: Dict[str, Any], criteria: str = 'strict',
             use_cache: bool = True,
             chunk_size: int = 100) -> List[Dict[str, Any]]:
        """Scan one mail folder for duplicate messages.

        Args:
            folder_info: Entry returned by list_folders() (needs 'path'
                and 'type'); a plain {'path': ..., 'type': 'mbox'} dict
                also works.
            criteria: Built-in criterion ('strict', 'content',
                'headers', 'subject-sender'), a raw hash algorithm
                ('xxh64', 'md5', 'sha1'...), or a strategy name
                registered via register_strategy().
            use_cache: Reuse the persistent hash cache when available.
            chunk_size: Messages processed per chunk (memory control).

        Returns:
            List of duplicate groups; each group is a dict with 'hash',
            'count' and 'messages' (list of message metadata dicts).
        """
        return self.manager.scan_folder(
            folder_info, hash_method=criteria,
            chunk_size=chunk_size, use_cache=use_cache)

    def scan_all(self, criteria: str = 'strict',
                 use_cache: bool = True) -> Dict[str, List[Dict[str, Any]]]:
        """Scan every discovered folder of the selected client.

        Returns:
            Dict mapping each folder's display_name to its duplicate
            groups.
        """
        results = {}
        for folder in self.list_folders():
            groups = self.scan(folder, criteria=criteria,
                               use_cache=use_cache)
            if groups:
                results[folder.get('display_name',
                                   folder.get('path', '?'))] = groups
        return results

    # ------------------------------------------------------------------
    # Deletion & content access
    # ------------------------------------------------------------------
    def delete_duplicates(
            self, group_indices: Optional[List[int]] = None,
            keep: str = 'first') -> tuple:
        """Delete duplicates found by the last scan.

        Args:
            group_indices: Groups to clean; None cleans all of them.
            keep: 'first' keeps the oldest copy, 'last' keeps the
                newest, 'interactive' prompts per group.

        Returns:
            Tuple of (number of deleted emails, list of error strings).
        """
        if group_indices is None:
            group_indices = list(range(len(self.manager.duplicate_groups)))
        return self.manager.delete_duplicates(
            group_indices, selection_method=f'keep-{keep}')

    def get_email_content(self, group_index: int,
                          message_index: int) -> Dict[str, Any]:
        """Return full content of one message in a duplicate group.

        Messages are stored lazily; this re-parses the mailbox entry on
        demand.
        """
        return self.manager.get_email_content(group_index, message_index)

    # ------------------------------------------------------------------
    # Result filtering & plugins
    # ------------------------------------------------------------------
    def filter_groups(self, **filters: Any) -> List[Dict[str, Any]]:
        """Filter the last scan's groups.

        Accepts the keyword arguments of filter_duplicate_groups():
        sender, subject, folder, min_count, date_from, date_to.
        """
        return filter_duplicate_groups(
            self.manager.duplicate_groups, **filters)

    @staticmethod
    def register_detection_strategy(
            name: str, func: Callable[[Any], str]) -> None:
        """Register a custom duplicate-detection strategy.

        Convenience wrapper around struttura.detectors.register_strategy.
        The callable receives a parsed email.message.Message and must
        return a hash string; messages with equal hashes are grouped as
        duplicates. The strategy can then be used via scan(criteria=name).
        """
        register_strategy(name, func)

    # ------------------------------------------------------------------
    # Convenience helpers for external callers
    # ------------------------------------------------------------------
    @staticmethod
    def read_mbox(path: str) -> mailbox.mbox:
        """Open an mbox file directly (helper for custom pipelines)."""
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        return mailbox.mbox(path)
