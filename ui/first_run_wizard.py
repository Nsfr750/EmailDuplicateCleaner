#!/usr/bin/env python3
"""
First-run setup wizard for Email Duplicate Cleaner 2.6.0.

Shown once (tracked via QSettings 'firstRunCompleted') to guide new
users through choosing their email client and verifying that mail
profiles were detected correctly.

Copyright (C) 2024-2026 Nsfr750 - All rights reserved.
Licensed under GPLv3. See LICENSE for details.
"""

from typing import Optional

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import (
    QLabel, QListWidget, QRadioButton, QVBoxLayout, QWizard, QWizardPage,
)

from ..email_duplicate_cleaner import EmailClientManager
from ..lang.lang_manager import get_string

_CLIENTS = [
    ('all', 'Detect all supported clients'),
    ('thunderbird', 'Mozilla Thunderbird'),
    ('apple_mail', 'Apple Mail'),
    ('outlook', 'Microsoft Outlook'),
    ('generic', 'Generic mbox folder'),
]


class _IntroPage(QWizardPage):
    """Welcome page explaining what the wizard does."""

    def __init__(self) -> None:
        """Create the intro page."""
        super().__init__()
        self.setTitle('Welcome to Email Duplicate Cleaner')
        label = QLabel(
            'This short wizard will help you configure the application '
            'for first use:\n\n'
            '  1. Choose the email client you want to scan\n'
            '  2. Verify that your mail profile was detected\n\n'
            'You can change these settings at any time from the '
            'Scan tab.')
        label.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addWidget(label)


class _ClientPage(QWizardPage):
    """Page for selecting the default email client."""

    def __init__(self) -> None:
        """Create the client selection page."""
        super().__init__()
        self.setTitle('Select your email client')
        layout = QVBoxLayout(self)
        self.radios = []
        for value, text in _CLIENTS:
            radio = QRadioButton(text)
            radio.setProperty('client', value)
            layout.addWidget(radio)
            self.radios.append(radio)
        self.radios[0].setChecked(True)

    def selected_client(self) -> str:
        """Return the client key selected by the user."""
        for radio in self.radios:
            if radio.isChecked():
                return radio.property('client')
        return 'all'


class _DetectPage(QWizardPage):
    """Page that auto-detects mail profiles and lists them."""

    def __init__(self, client_page: _ClientPage) -> None:
        """Create the detection results page.

        Args:
            client_page: The client selection page to read the choice from.
        """
        super().__init__()
        self.setTitle('Detecting mail profiles')
        self._client_page = client_page
        layout = QVBoxLayout(self)
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.list_widget = QListWidget()
        layout.addWidget(self.status_label)
        layout.addWidget(self.list_widget)

    def initializePage(self) -> None:
        """Run profile detection when the page is shown."""
        client = self._client_page.selected_client()
        self.list_widget.clear()
        if client == 'all':
            manager = EmailClientManager('thunderbird')
            paths = manager.detect_profiles()
            for other in ('apple_mail', 'outlook'):
                paths += EmailClientManager(other).detect_profiles()
        else:
            paths = EmailClientManager(client).detect_profiles()
        if paths:
            self.status_label.setText(
                f'Found {len(paths)} profile(s):')
            for path in paths:
                self.list_widget.addItem(path)
        else:
            self.status_label.setText(
                'No profiles were detected automatically.\n'
                'You can browse for a mail folder manually later '
                'using "Generic mbox folder".')


class FirstRunWizard(QWizard):
    """Guided first-time configuration wizard."""

    def __init__(self, parent: Optional[object] = None) -> None:
        """Create the wizard and its pages."""
        super().__init__(parent)
        self.setWindowTitle(get_string('app_title'))
        self.setWizardStyle(QWizard.ModernStyle)
        self.resize(560, 420)

        self.client_page = _ClientPage()
        self.addPage(_IntroPage())
        self.addPage(self.client_page)
        self.addPage(_DetectPage(self.client_page))

        self.setOption(QWizard.NoBackButtonOnStartPage)

    def selected_client(self) -> str:
        """Return the client chosen in the wizard."""
        return self.client_page.selected_client()


def run_first_run_wizard(parent: Optional[object] = None) -> Optional[str]:
    """Show the wizard if this is the first run.

    Args:
        parent: Parent widget for the wizard dialog.

    Returns:
        The selected client key if the wizard was completed, None if it
        was skipped or cancelled.
    """
    settings = QSettings('EmailDuplicateCleaner', 'EmailDuplicateCleaner')
    if settings.value('firstRunCompleted', False, type=bool):
        return None
    wizard = FirstRunWizard(parent)
    if wizard.exec() == QWizard.Accepted:
        settings.setValue('firstRunCompleted', True)
        settings.setValue('defaultClient', wizard.selected_client())
        return wizard.selected_client()
    return None
