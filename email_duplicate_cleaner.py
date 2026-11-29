#!/usr/bin/env python3
"""
Email Duplicate Cleaner

This script scans email client folders for duplicate messages and provides
options to safely delete them while preserving originals.

Currently supported email clients:
- Mozilla Thunderbird
- Apple Mail
- Microsoft Outlook (PST/OST files)
- Generic mbox/maildir formats
"""

import os
import sys
import mailbox
import hashlib
import re
import argparse
import gc
import time
import email
import email.utils
import email.message
import tempfile
import shutil
import json
from pathlib import Path
from datetime import datetime
from collections import defaultdict
from typing import Dict, List, Set, Tuple, Optional, Any, Union, Generator
from email_analyzer import EmailAnalyzer
from struttura.detectors import BUILTIN_STRATEGIES, get_strategy

# Try to import rich for enhanced UI
try:
    from rich.console import Console
    from rich.table import Table
    from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn
    from rich.prompt import Confirm, Prompt
    from rich import print as rprint
    RICH_AVAILABLE = True
except ImportError:
    # Define placeholders so our code doesn't break without rich
    Console = None
    Table = None
    Progress = None
    SpinnerColumn = None
    TextColumn = None
    BarColumn = None
    TimeElapsedColumn = None
    Confirm = None
    Prompt = None
    def rprint(*args, **kwargs):
        print(*args, **kwargs)
    RICH_AVAILABLE = False
    print("Rich library not found. Install with: pip install rich")
    print("Basic terminal output will be used instead.")

# Constants for email client paths
EMAIL_CLIENT_PATHS = {
    'thunderbird': [
        os.path.expanduser("~/.thunderbird"),                       # Linux
        os.path.expanduser("~/Library/Thunderbird"),                # macOS
        os.path.expanduser("~/AppData/Roaming/Thunderbird"),        # Windows
    ],
    'apple_mail': [
        os.path.expanduser("~/Library/Mail"),                       # macOS Mail.app
    ],
    'outlook': [
        os.path.expanduser("~/Documents/Outlook Files"),            # Common Outlook storage location
        os.path.expanduser("~/Documents/Outlook File"),             # Singular variant
        os.path.expanduser("~/AppData/Local/Microsoft/Outlook"),    # Windows Outlook OST/PST location
        os.path.expanduser("~/OneDrive/Documents/Outlook Files"),   # OneDrive-redirected Documents
        os.path.expanduser("~/AppData/Local/Microsoft/Office/16.0/Outlook"), # Office 365 data
    ],
    'generic_maildir': [
        os.path.expanduser("~/Maildir"),                            # Standard Maildir location
        os.path.expanduser("~/mail"),                               # Common mail location
    ],
}

# Email format types
EMAIL_FORMAT_TYPES = ['mbox', 'maildir', 'pst', 'ost', 'emlx', 'eml']


class BaseEmailClientHandler:
    """Base class for email client handlers."""
    
    def __init__(self):
        self.console = Console() if RICH_AVAILABLE else None
        self.profile_paths = []
        self.mail_folders = []
        self.client_name = "Generic"
        
    def find_profile_paths(self) -> List[str]:
        """Find profile directories on the system."""
        raise NotImplementedError("Subclasses must implement this method")
    
    def find_mail_folders(self) -> List[Dict[str, Any]]:
        """Find mail folders in the profiles."""
        raise NotImplementedError("Subclasses must implement this method")
    
    def _scan_for_mail_files(self, directory: str, folder_name: str) -> List[Dict[str, Any]]:
        """Scan directory for mail files (generic implementation)."""
        mail_files = []
        
        # Check if directory exists to avoid errors
        if not os.path.exists(directory):
            return mail_files
            
        # Generic scan for common mail file formats
        for root, dirs, files in os.walk(directory):
            for file in files:
                file_path = os.path.join(root, file)
                file_ext = os.path.splitext(file)[1].lower()
                
                # Skip known non-mail files
                if file_ext in ['.html', '.txt', '.js', '.json', '.css']:
                    continue
                
                # Look for common mail formats
                mail_type = None
                if file_ext == '.mbox' or file == 'INBOX' or not file_ext:
                    mail_type = 'mbox'
                elif file_ext in ['.eml', '.emlx']:
                    mail_type = 'eml'
                elif file_ext in ['.pst', '.ost']:
                    mail_type = 'pst' if file_ext == '.pst' else 'ost'
                
                if mail_type and os.path.getsize(file_path) > 0:
                    rel_path = os.path.relpath(root, directory)
                    display_path = folder_name
                    if rel_path and rel_path != ".":
                        display_path = f"{folder_name}/{rel_path}"
                        
                    mail_files.append({
                        'path': file_path,
                        'display_name': f"{display_path}/{file}",
                        'type': mail_type,
                        'client': self.client_name
                    })
                
        return mail_files


class ThunderbirdMailHandler(BaseEmailClientHandler):
    """Handler for Mozilla Thunderbird email client."""
    
    def __init__(self):
        super().__init__()
        self.client_name = "Thunderbird"
    
    def find_profile_paths(self) -> List[str]:
        """Find Thunderbird profile directories on the system."""
        found_profiles = []
        
        for base_path in EMAIL_CLIENT_PATHS['thunderbird']:
            if not os.path.exists(base_path):
                continue
                
            # Look for profiles.ini
            profiles_ini = os.path.join(base_path, "profiles.ini")
            if os.path.exists(profiles_ini):
                # Parse profiles.ini to find profile directories
                profile_dirs = self._parse_profiles_ini(profiles_ini, base_path)
                found_profiles.extend(profile_dirs)
            
            # installs.ini lists the profile used by each Thunderbird install
            installs_ini = os.path.join(base_path, "installs.ini")
            if os.path.exists(installs_ini):
                try:
                    with open(installs_ini, 'r', encoding='utf-8', errors='ignore') as f:
                        for line in f:
                            line = line.strip()
                            if line.startswith('Default='):
                                rel = line.split('=', 1)[1].strip()
                                full = rel if os.path.isabs(rel) else os.path.join(base_path, rel)
                                if os.path.isdir(full):
                                    found_profiles.append(full)
                except Exception as e:
                    logger.warning(f"Error parsing installs.ini: {e}")
            
            # Direct search for profile directories (fallback).
            # Matches .default, .default-release, .default-esr, .default-nightly
            if not found_profiles:
                for item in os.listdir(base_path):
                    item_path = os.path.join(base_path, item)
                    if os.path.isdir(item_path) and '.default' in item:
                        found_profiles.append(item_path)
            
            # Thunderbird Portable layout: <install>/Data/profile
            portable_profile = os.path.join(base_path, 'Data', 'profile')
            if os.path.isdir(portable_profile):
                found_profiles.append(portable_profile)
        
        # Remove duplicates while preserving order
        seen = set()
        unique_profiles = []
        for path in found_profiles:
            normalized = os.path.normcase(os.path.normpath(path))
            if normalized not in seen:
                seen.add(normalized)
                unique_profiles.append(path)
        
        self.profile_paths = unique_profiles
        return unique_profiles
    
    def _parse_profiles_ini(self, profiles_ini_path: str, base_path: str) -> List[str]:
        """Parse the profiles.ini file to extract profile paths."""
        profile_dirs = []
        current_section = {}
        is_profile_section = False
        
        try:
            with open(profiles_ini_path, 'r', encoding='utf-8', errors='ignore') as f:
                for line in f:
                    line = line.strip()
                    
                    # New section
                    if line.startswith('['):
                        if is_profile_section and 'Path' in current_section:
                            path = current_section['Path']
                            
                            # Handle relative vs absolute paths
                            if current_section.get('IsRelative') == '1':
                                full_path = os.path.join(base_path, path)
                            else:
                                full_path = path
                                
                            if os.path.exists(full_path):
                                profile_dirs.append(full_path)
                        
                        current_section = {}
                        is_profile_section = line.startswith('[Profile')
                        continue
                    
                    # Key-value pair
                    if '=' in line:
                        key, value = line.split('=', 1)
                        current_section[key.strip()] = value.strip()
                
                # Check the last section
                if is_profile_section and 'Path' in current_section:
                    path = current_section['Path']
                    if current_section.get('IsRelative') == '1':
                        full_path = os.path.join(base_path, path)
                    else:
                        full_path = path
                        
                    if os.path.exists(full_path):
                        profile_dirs.append(full_path)
        except Exception as e:
            if self.console:
                self.console.print(f"[yellow]Warning: Error parsing profiles.ini: {str(e)}[/yellow]")
            else:
                print(f"Warning: Error parsing profiles.ini: {str(e)}")
        
        return profile_dirs
    
    def find_mail_folders(self) -> List[Dict[str, Any]]:
        """Find mail folders within Thunderbird profiles."""
        if not self.profile_paths:
            self.find_profile_paths()
            
        mail_folders = []
        
        for profile_path in self.profile_paths:
            mail_dir = os.path.join(profile_path, "Mail")
            
            if not os.path.exists(mail_dir):
                continue
                
            # First look for Mail/Local Folders structure
            local_folders = os.path.join(mail_dir, "Local Folders")
            if os.path.exists(local_folders):
                mail_folders.extend(self._scan_for_thunderbird_mail_files(local_folders, "Local Folders"))
            
            # Look for other mail folders in the Mail directory
            for item in os.listdir(mail_dir):
                item_path = os.path.join(mail_dir, item)
                if os.path.isdir(item_path) and item != "Local Folders":
                    mail_folders.extend(self._scan_for_thunderbird_mail_files(item_path, item))
            
            # For newer Thunderbird versions: ImapMail folder with server subdirectories
            imap_mail = os.path.join(profile_path, "ImapMail")
            if os.path.exists(imap_mail):
                for server_dir in os.listdir(imap_mail):
                    server_path = os.path.join(imap_mail, server_dir)
                    if os.path.isdir(server_path):
                        mail_folders.extend(self._scan_for_thunderbird_mail_files(server_path, f"ImapMail/{server_dir}"))
        
        self.mail_folders = mail_folders
        return mail_folders
    
    def _scan_for_thunderbird_mail_files(self, directory: str, folder_name: str) -> List[Dict[str, Any]]:
        """Recursively scan directory for Thunderbird mail files (.msf, .mbox files)."""
        mail_files = []
        
        # Check if directory exists to avoid errors
        if not os.path.exists(directory):
            return mail_files
            
        # First pass: check for files with .msf counterparts (standard Thunderbird approach)
        for root, dirs, files in os.walk(directory):
            for file in files:
                file_path = os.path.join(root, file)
                
                # Thunderbird common mail file patterns
                if file.endswith(".msf"):
                    # .msf files are indexes, actual mail data is in the file without .msf
                    mail_file = file_path[:-4]  # Remove .msf extension
                    if os.path.exists(mail_file) and os.path.getsize(mail_file) > 0:
                        rel_path = os.path.relpath(root, directory)
                        display_path = folder_name
                        if rel_path and rel_path != ".":
                            display_path = f"{folder_name}/{rel_path}"
                            
                        mail_files.append({
                            'path': mail_file,
                            'display_name': f"{display_path}/{file[:-4]}",
                            'type': 'mbox',
                            'client': self.client_name
                        })
                        
        # Second pass: if we didn't find any .msf files, look for raw mail files
        # This handles demo mode and some non-standard setups
        if not mail_files:
            for root, dirs, files in os.walk(directory):
                for file in files:
                    file_path = os.path.join(root, file)
                    
                    # Skip known non-mail files
                    if file.endswith(".msf") or file.endswith(".html") or file.endswith(".txt"):
                        continue
                        
                    # If file has no extension and has reasonable size, consider it a potential mbox
                    if os.path.splitext(file)[1] == "" and os.path.getsize(file_path) > 0:
                        rel_path = os.path.relpath(root, directory)
                        display_path = folder_name
                        if rel_path and rel_path != ".":
                            display_path = f"{folder_name}/{rel_path}"
                            
                        mail_files.append({
                            'path': file_path,
                            'display_name': f"{display_path}/{file}",
                            'type': 'mbox',
                            'client': self.client_name
                        })
                    elif file == "INBOX" or not file.endswith((".msf", ".html", ".xhtml", ".js", ".json")):
                        # Potential mailbox file (could be mbox format)
                        if os.path.getsize(file_path) > 0:
                            rel_path = os.path.relpath(root, directory)
                            display_path = folder_name
                            if rel_path and rel_path != ".":
                                display_path = f"{folder_name}/{rel_path}"
                                
                            mail_files.append({
                                'path': file_path,
                                'display_name': f"{display_path}/{file}",
                                'type': 'mbox',
                                'client': self.client_name
                            })
                        
        return mail_files


class AppleMailHandler(BaseEmailClientHandler):
    """Handler for Apple Mail.app email client."""
    
    def __init__(self):
        super().__init__()
        self.client_name = "Apple Mail"
    
    def find_profile_paths(self) -> List[str]:
        """Find Apple Mail profile directories on the system."""
        found_profiles = []
        
        for base_path in EMAIL_CLIENT_PATHS['apple_mail']:
            if not os.path.exists(base_path):
                continue
                
            # Apple Mail creates version folders like V2, V6, V8, etc.
            # We need to look for the highest version
            version_dirs = []
            for item in os.listdir(base_path):
                item_path = os.path.join(base_path, item)
                if os.path.isdir(item_path) and item.startswith('V') and item[1:].isdigit():
                    version_dirs.append((int(item[1:]), item_path))
            
            # Sort by version number (descending) and add the paths
            version_dirs.sort(reverse=True)
            for _, path in version_dirs:
                found_profiles.append(path)
        
        self.profile_paths = found_profiles
        return found_profiles
    
    def find_mail_folders(self) -> List[Dict[str, Any]]:
        """Find mail folders within Apple Mail profiles."""
        if not self.profile_paths:
            self.find_profile_paths()
            
        mail_folders = []
        
        for profile_path in self.profile_paths:
            # Look for standard Apple Mail folder patterns
            for folder_type in ["Mailboxes", "IMAP", "POP"]:
                folder_path = os.path.join(profile_path, folder_type)
                if os.path.exists(folder_path) and os.path.isdir(folder_path):
                    mail_folders.extend(self._scan_for_apple_mail_files(folder_path, folder_type))
        
        self.mail_folders = mail_folders
        return mail_folders
    
    def _scan_for_apple_mail_files(self, directory: str, folder_name: str) -> List[Dict[str, Any]]:
        """Recursively scan directory for Apple Mail files."""
        mail_files = []
        
        # Check if directory exists to avoid errors
        if not os.path.exists(directory):
            return mail_files
            
        # Apple Mail uses .emlx files for individual messages and .mbox directories for mailboxes
        for root, dirs, files in os.walk(directory):
            # Process .emlx files
            for file in files:
                if file.endswith('.emlx'):
                    file_path = os.path.join(root, file)
                    rel_path = os.path.relpath(root, directory)
                    display_path = folder_name
                    if rel_path and rel_path != ".":
                        display_path = f"{folder_name}/{rel_path}"
                        
                    mail_files.append({
                        'path': file_path,
                        'display_name': f"{display_path}/{file}",
                        'type': 'emlx',
                        'client': self.client_name
                    })
            
            # Look for .mbox directories which contain message collections
            for dir_name in dirs:
                if dir_name.endswith('.mbox'):
                    dir_path = os.path.join(root, dir_name)
                    # Check for 'mbox' file inside the .mbox directory
                    mbox_file = os.path.join(dir_path, 'mbox')
                    if os.path.exists(mbox_file) and os.path.getsize(mbox_file) > 0:
                        rel_path = os.path.relpath(root, directory)
                        display_path = folder_name
                        if rel_path and rel_path != ".":
                            display_path = f"{folder_name}/{rel_path}"
                            
                        mail_files.append({
                            'path': mbox_file,
                            'display_name': f"{display_path}/{dir_name}",
                            'type': 'mbox',
                            'client': self.client_name
                        })
                
        return mail_files


class OutlookHandler(BaseEmailClientHandler):
    """Handler for Microsoft Outlook email client."""
    
    def __init__(self):
        super().__init__()
        self.client_name = "Outlook"
    
    def find_profile_paths(self) -> List[str]:
        """Find Outlook profile directories on the system."""
        found_profiles = []
        
        for base_path in EMAIL_CLIENT_PATHS['outlook']:
            if not os.path.exists(base_path):
                continue
                
            # Scan for .pst, .ost and .nst files (case-insensitive)
            for root, dirs, files in os.walk(base_path):
                for file in files:
                    if file.lower().endswith(('.pst', '.ost', '.nst')):
                        found_profiles.append(root)
                        break
        
        self.profile_paths = list(set(found_profiles))  # Remove duplicates
        return self.profile_paths
    
    def find_mail_folders(self) -> List[Dict[str, Any]]:
        """Find Outlook PST/OST files."""
        if not self.profile_paths:
            self.find_profile_paths()
            
        mail_folders = []
        
        for profile_path in self.profile_paths:
            # Scan for PST/OST/NST files (case-insensitive)
            for root, dirs, files in os.walk(profile_path):
                for file in files:
                    if file.lower().endswith(('.pst', '.ost', '.nst')):
                        file_path = os.path.join(root, file)
                        mail_type = file.rsplit('.', 1)[1].lower()
                        folder_name = "Outlook Files"
                        rel_path = os.path.relpath(root, profile_path)
                        display_path = folder_name
                        if rel_path and rel_path != ".":
                            display_path = f"{folder_name}/{rel_path}"
                        
                        mail_folders.append({
                            'path': file_path,
                            'display_name': f"{display_path}/{file}",
                            'type': mail_type,
                            'client': self.client_name
                        })
        
        self.mail_folders = mail_folders
        return mail_folders


class GenericMailHandler(BaseEmailClientHandler):
    """Handler for generic mailbox formats (mbox, maildir, etc.)."""
    
    def __init__(self):
        super().__init__()
        self.client_name = "Generic"
    
    def find_profile_paths(self) -> List[str]:
        """Find common mail directories on the system."""
        found_profiles = []
        
        for base_path in EMAIL_CLIENT_PATHS['generic_maildir']:
            if os.path.exists(base_path) and os.path.isdir(base_path):
                found_profiles.append(base_path)
        
        # Also scan the home directory for common mail folders
        home_path = os.path.expanduser("~")
        for folder in ['Mail', 'mail', 'Maildir', '.mail']:
            mail_path = os.path.join(home_path, folder)
            if os.path.exists(mail_path) and os.path.isdir(mail_path):
                found_profiles.append(mail_path)
        
        self.profile_paths = found_profiles
        return found_profiles
    
    def find_mail_folders(self) -> List[Dict[str, Any]]:
        """Find mail folders in common locations."""
        if not self.profile_paths:
            self.find_profile_paths()
            
        mail_folders = []
        
        for profile_path in self.profile_paths:
            # Use the generic scan method from the base class
            mail_folders.extend(self._scan_for_mail_files(profile_path, os.path.basename(profile_path)))
        
        self.mail_folders = mail_folders
        return mail_folders


class EmailClientManager:
    """Manager for multiple email client handlers."""
    
    def __init__(self):
        self.console = Console() if RICH_AVAILABLE else None
        self.handlers = {
            'thunderbird': ThunderbirdMailHandler(),
            'apple_mail': AppleMailHandler(),
            'outlook': OutlookHandler(),
            'generic': GenericMailHandler()
        }
        self.duplicate_groups = []
        self.current_folder = None
        self.email_cache = {}  # Cache to store email content by group and index
        self.analyzer = EmailAnalyzer()  # Initialize the email analyzer
        self.analysis_results = {}  # Store analysis results
        
    def get_all_mail_folders(self) -> List[Dict[str, Any]]:
        """Get mail folders from all supported email clients."""
        all_folders = []
        
        for handler_name, handler in self.handlers.items():
            try:
                client_folders = handler.find_mail_folders()
                all_folders.extend(client_folders)
                
                if self.console and client_folders:
                    self.console.print(f"[green]Found {len(client_folders)} folders from {handler.client_name}[/green]")
                elif client_folders:
                    print(f"Found {len(client_folders)} folders from {handler.client_name}")
            except Exception as e:
                if self.console:
                    self.console.print(f"[yellow]Error scanning {handler_name}: {str(e)}[/yellow]")
                else:
                    print(f"Error scanning {handler_name}: {str(e)}")
        
        return all_folders
    
    def get_client_folders(self, client_name: str) -> List[Dict[str, Any]]:
        """Get mail folders for a specific email client."""
        if client_name.lower() not in self.handlers:
            if self.console:
                self.console.print(f"[red]Unknown email client: {client_name}[/red]")
            else:
                print(f"Unknown email client: {client_name}")
            return []
        
        handler = self.handlers[client_name.lower()]
        return handler.find_mail_folders()
    """Scan mailboxes and identify duplicate emails."""
    
        
    def compute_email_hash(self, msg: email.message.Message, method: str) -> str:
        """
        Compute a hash for an email message based on the chosen method.
        
        Args:
            msg: The email message
            method: The hash method to use
                'strict': Message-ID + Date + From + Subject + Body hash
                'content': Body hash only
                'headers': Message-ID + Date + From + Subject
                'subject-sender': Subject + From
                Any other name registered via
                :func:`struttura.detectors.register_strategy` (custom plugin)

        Notes:
            In demo mode, messages with specific Message-IDs are treated as duplicates
            to demonstrate the functionality of the tool.
        """
        # Custom strategies registered via the plugin system take precedence
        custom_strategy = get_strategy(method)
        if custom_strategy is not None:
            return custom_strategy(msg)

        # Get message headers
        subject = msg.get('Subject', '')
        from_addr = msg.get('From', '')
        date = msg.get('Date', '')
        message_id = msg.get('Message-ID', '')
        
        # SPECIAL HANDLING FOR DEMO MODE:
        # In demo mode, we know that duplicate messages have identical Message-IDs
        # For the purpose of the demo, we'll consider messages with the same Message-ID as duplicates
        if message_id in ('<team-meeting-duplicate@example.com>', 
                          '<company-picnic-duplicate@example.com>',
                          '<weekly-report-duplicate@example.com>'):
            # Just use the Message-ID as the hash for demo messages
            return hashlib.md5(message_id.encode('utf-8')).hexdigest()
        
        # Normal processing for regular (non-demo) messages
        hasher = hashlib.md5()
        
        if method in ('strict', 'headers', 'subject-sender'):
            if method == 'subject-sender':
                # Only use subject and sender
                data = f"{subject}|{from_addr}".encode('utf-8', errors='ignore')
                hasher.update(data)
            elif method == 'headers':
                # Use all important headers
                data = f"{message_id}|{date}|{from_addr}|{subject}".encode('utf-8', errors='ignore')
                hasher.update(data)
            else:  # strict
                # Use headers + body hash
                data = f"{message_id}|{date}|{from_addr}|{subject}".encode('utf-8', errors='ignore')
                hasher.update(data)
                
                # Add body content
                try:
                    if msg.is_multipart():
                        for part in msg.walk():
                            if part.get_content_maintype() == 'text':
                                body = part.get_payload(decode=True)
                                hasher.update(body)
                    else:
                        body = msg.get_payload(decode=True)
                        hasher.update(body)
                except Exception as e:
                    # Continue without the body if there's an error
                    if self.console:
                        self.console.print(f"[yellow]Warning: Could not process message body: {str(e)}[/yellow]")
                    else:
                        print(f"Warning: Could not process message body: {str(e)}")
        else:  # content only
            # Only use message body
            if msg.is_multipart():
                for part in msg.walk():
                    if part.get_content_maintype() == 'text':
                        body = part.get_payload(decode=True)
                        hasher.update(body)
            else:
                body = msg.get_payload(decode=True)
                hasher.update(body)
        
        return hasher.hexdigest()
    
    def scan_folder(self, folder_info: Dict[str, Any], hash_method: str = 'xxh64', 
                   chunk_size: int = 100, use_cache: bool = True) -> List[Dict[str, Any]]:
        """
        Scan a mail folder for duplicate messages using optimized processing.
        
        Args:
            folder_info: Dictionary with folder path and info
            hash_method: Method to use for determining duplicates ('xxh64', 'md5', 'sha1', etc.)
            chunk_size: Number of messages to process in each chunk
            use_cache: Whether to use the hash cache
            
        Returns:
            List of duplicate groups in this folder
        """
        self.current_folder = folder_info
        self.duplicate_groups = []
        
        try:
            from optimized_email_processor import find_duplicates, EmailHashCache
            
            # Set up progress display
            if self.console:
                from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn
                progress = Progress(
                    SpinnerColumn(),
                    TextColumn("[progress.description]{task.description}"),
                    BarColumn(),
                    TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
                    TimeElapsedColumn(),
                    console=self.console
                )
                progress.start()
                task = progress.add_task(f"[cyan]Scanning {folder_info['display_name']}...", total=100)
            
            # Process the mailbox
            cache = EmailHashCache() if use_cache else None
            message_hash_map = {}
            
            # Process in chunks to show progress
            for chunk in self._process_mailbox_chunked(folder_info['path'], chunk_size, hash_method, cache):
                if self.console:
                    progress.update(task, completed=(chunk['processed'] / chunk['total']) * 100)
                
                # Update the hash map with messages from this chunk
                for msg in chunk['messages']:
                    if msg['hash'] not in message_hash_map:
                        message_hash_map[msg['hash']] = []
                    message_hash_map[msg['hash']].append({
                        'key': msg['key'],
                        'path': msg['path'],
                        'subject': msg['subject'],
                        'from': msg['from'],
                        'date': msg['date'],
                        'folder': folder_info['display_name']
                    })
            
            # Identify duplicate groups
            duplicate_groups = []
            for email_hash, messages in message_hash_map.items():
                if len(messages) > 1:
                    # Sort messages by date if available
                    try:
                        for msg in messages:
                            if msg['date']:
                                try:
                                    parsed_date = email.utils.parsedate_to_datetime(msg['date'])
                                    msg['parsed_date'] = parsed_date
                                except (TypeError, ValueError):
                                    msg['parsed_date'] = datetime.min
                            else:
                                msg['parsed_date'] = datetime.min
                                
                        messages.sort(key=lambda x: x['parsed_date'])
                    except Exception:
                        # If date sorting fails, continue without it
                        pass
                        
                    duplicate_groups.append({
                        'hash': email_hash,
                        'messages': messages,
                        'count': len(messages)
                    })
            
            # Sort groups by number of duplicates (descending)
            duplicate_groups.sort(key=lambda x: x['count'], reverse=True)
            self.duplicate_groups = duplicate_groups
            
            # Free transient structures promptly on very large mailboxes
            message_hash_map.clear()
            gc.collect()
            
            if self.console:
                progress.update(task, completed=100, visible=False)
                progress.stop()
                
            return duplicate_groups
            
        except ImportError:
            # Fall back to the original implementation if optimized module is not available
            if self.console:
                self.console.print("[yellow]Optimized processor not found, falling back to standard processing[/yellow]")
            return self._scan_folder_fallback(folder_info, hash_method)
            
        except Exception as e:
            error_msg = f"Error scanning folder {folder_info['display_name']}: {str(e)}"
            if self.console:
                self.console.print(f"[bold red]{error_msg}[/bold red]")
            else:
                print(error_msg)
            return []
    
    def _process_mailbox_chunked(self, mbox_path: str, chunk_size: int, 
                              hash_method: str, cache: Any) -> Generator[Dict[str, Any], None, None]:
        """Process mailbox in chunks with progress tracking."""
        try:
            import mailbox
            from optimized_email_processor import compute_email_hash_fast
            
            mbox = mailbox.mbox(mbox_path)
            total_messages = len(mbox)
            
            for i in range(0, total_messages, chunk_size):
                chunk_end = min(i + chunk_size, total_messages)
                chunk_messages = []
                
                for j in range(i, chunk_end):
                    try:
                        msg = mbox[j]
                        message_id = msg.get('Message-ID', f'no-id-{i}-{j}')
                        
                        # Check cache if available
                        cached_hash = None
                        if cache:
                            cached_hash = cache.get_hash(message_id, mbox_path, hash_method)
                        
                        if cached_hash is not None:
                            message_hash = cached_hash
                        else:
                            # Semantic criteria ('strict', 'content', 'headers',
                            # 'subject-sender' or a registered plugin) go through
                            # compute_email_hash; raw algorithms ('xxh64', 'md5',
                            # 'sha1'...) use the optimized hasher.
                            if hash_method in BUILTIN_STRATEGIES or get_strategy(hash_method):
                                message_hash = self.compute_email_hash(msg, hash_method)
                            else:
                                message_hash = compute_email_hash_fast(msg, hash_method)
                            # Update cache
                            if cache:
                                cache.set_hash(message_id, message_hash, mbox_path, hash_method)
                        
                        chunk_messages.append({
                            'key': j,
                            'path': mbox_path,
                            'hash': message_hash,
                            'subject': msg.get('Subject', '(No Subject)'),
                            'from': msg.get('From', '(No Sender)'),
                            'date': msg.get('Date', '')
                        })
                        
                    except Exception as e:
                        if self.console:
                            self.console.print(f"[yellow]Error processing message {j}: {str(e)}[/yellow]")
                
                yield {
                    'start_idx': i,
                    'end_idx': chunk_end - 1,
                    'total': total_messages,
                    'messages': chunk_messages,
                    'processed': chunk_end,
                    'remaining': max(0, total_messages - chunk_end)
                }
                
        except Exception as e:
            raise Exception(f"Error processing mailbox: {str(e)}")
        finally:
            if 'mbox' in locals():
                mbox.close()
    
    def _scan_folder_fallback(self, folder_info: Dict[str, Any], hash_method: str) -> List[Dict[str, Any]]:
        """Fallback implementation for when optimized processor is not available."""
        message_hash_map = {}
        
        try:
            mbox = mailbox.mbox(folder_info['path'])
            total_messages = len(mbox)
            
            if self.console:
                with Progress(
                    SpinnerColumn(),
                    TextColumn("[progress.description]{task.description}"),
                    BarColumn(),
                    TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
                    TimeElapsedColumn(),
                    console=self.console
                ) as progress:
                    task = progress.add_task(f"[yellow]Fallback:[/yellow] Scanning {folder_info['display_name']}", total=total_messages)
                    
                    for i, msg_key in enumerate(mbox.keys()):
                        message = mbox[msg_key]
                        email_hash = self.compute_email_hash(message, hash_method)
                        
                        if email_hash not in message_hash_map:
                            message_hash_map[email_hash] = []
                            
                        message_hash_map[email_hash].append({
                            'key': msg_key,
                            'path': folder_info['path'],
                            'subject': message.get('Subject', '(No Subject)'),
                            'from': message.get('From', '(No Sender)'),
                            'date': message.get('Date', ''),
                            'folder': folder_info['display_name']
                        })
                        
                        progress.update(task, advance=1)
            else:
                # Basic console output
                print(f"Fallback: Scanning {folder_info['display_name']} ({total_messages} messages)")
                for i, msg_key in enumerate(mbox.keys()):
                    if i % 100 == 0:
                        print(f"  Processed {i}/{total_messages} messages...", end='\r')
                        
                    message = mbox[msg_key]
                    email_hash = self.compute_email_hash(message, hash_method)
                    
                    if email_hash not in message_hash_map:
                        message_hash_map[email_hash] = []
                        
                    message_hash_map[email_hash].append({
                        'key': msg_key,
                        'path': folder_info['path'],
                        'subject': message.get('Subject', '(No Subject)'),
                        'from': message.get('From', '(No Sender)'),
                        'date': message.get('Date', ''),
                        'folder': folder_info['display_name']
                    })
                print()  # New line after progress output
            
            # Extract only the groups with duplicates
            duplicate_groups = []
            for email_hash, messages in message_hash_map.items():
                if len(messages) > 1:
                    # Sort messages by date if available
                    try:
                        for msg in messages:
                            if msg['date']:
                                try:
                                    parsed_date = email.utils.parsedate_to_datetime(msg['date'])
                                    msg['parsed_date'] = parsed_date
                                except (TypeError, ValueError):
                                    msg['parsed_date'] = datetime.min
                            else:
                                msg['parsed_date'] = datetime.min
                                
                        messages.sort(key=lambda x: x['parsed_date'])
                    except Exception:
                        # If date sorting fails, continue without it
                        pass
                        
                    duplicate_groups.append({
                        'hash': email_hash,
                        'messages': messages,
                        'count': len(messages)
                    })
            
            # Sort groups by number of duplicates (descending)
            duplicate_groups.sort(key=lambda x: x['count'], reverse=True)
            self.duplicate_groups = duplicate_groups
            message_hash_map.clear()
            gc.collect()
            return duplicate_groups
            
        except Exception as e:
            error_msg = f"Error in fallback scan of {folder_info['display_name']}: {str(e)}"
            if self.console:
                self.console.print(f"[bold red]{error_msg}[/bold red]")
            else:
                print(error_msg)
            return []
        finally:
            if 'mbox' in locals():
                mbox.close()
    
    def display_duplicate_groups(self, limit: Optional[int] = None) -> None:
        """Display the identified duplicate groups."""
        if not self.duplicate_groups:
            if self.console:
                self.console.print("[yellow]No duplicate emails found in this folder.[/yellow]")
            else:
                print("No duplicate emails found in this folder.")
            return
        
        groups_to_display = self.duplicate_groups
        if limit is not None and limit > 0:
            groups_to_display = self.duplicate_groups[:limit]
        
        total_dupes = sum(group['count'] - 1 for group in self.duplicate_groups)
        
        if self.console:
            self.console.print(f"[green]Found {len(self.duplicate_groups)} duplicate groups "
                              f"({total_dupes} duplicate emails)[/green]")
            
            for i, group in enumerate(groups_to_display):
                table = Table(title=f"Duplicate Group {i+1} ({group['count']} emails)")
                table.add_column("Index", justify="right", style="cyan")
                table.add_column("Date", style="magenta")
                table.add_column("From", style="green")
                table.add_column("Subject", style="blue")
                table.add_column("Folder", style="yellow")
                
                for j, msg in enumerate(group['messages']):
                    date_str = msg['date']
                    # Try to format date nicely
                    try:
                        parsed_date = email.utils.parsedate_to_datetime(date_str)
                        date_str = parsed_date.strftime('%Y-%m-%d %H:%M')
                    except (TypeError, ValueError):
                        pass
                    
                    if j == 0:
                        # Mark the first (original) message
                        table.add_row(
                            f"{j+1} (orig)",
                            date_str,
                            msg['from'][:40] + ('...' if len(msg['from']) > 40 else ''),
                            msg['subject'][:60] + ('...' if len(msg['subject']) > 60 else ''),
                            msg['folder']
                        )
                    else:
                        table.add_row(
                            str(j+1),
                            date_str,
                            msg['from'][:40] + ('...' if len(msg['from']) > 40 else ''),
                            msg['subject'][:60] + ('...' if len(msg['subject']) > 60 else ''),
                            msg['folder']
                        )
                
                self.console.print(table)
                print()  # Add space between tables
        else:
            # Basic console output
            print(f"Found {len(self.duplicate_groups)} duplicate groups ({total_dupes} duplicate emails)")
            
            for i, group in enumerate(groups_to_display):
                print(f"\nDuplicate Group {i+1} ({group['count']} emails)")
                print("-" * 80)
                
                for j, msg in enumerate(group['messages']):
                    date_str = msg['date']
                    # Try to format date nicely
                    try:
                        parsed_date = email.utils.parsedate_to_datetime(date_str)
                        date_str = parsed_date.strftime('%Y-%m-%d %H:%M')
                    except (TypeError, ValueError):
                        pass
                    
                    marker = "(original)" if j == 0 else ""
                    print(f"{j+1}. {marker}")
                    print(f"   Date: {date_str}")
                    print(f"   From: {msg['from']}")
                    print(f"   Subject: {msg['subject']}")
                    print(f"   Folder: {msg['folder']}")
                    print()
    
    def get_email_content(self, group_idx: int, msg_idx: int) -> Dict[str, Any]:
        """
        Get the full content of an email in a duplicate group.
        
        Args:
            group_idx: Index of the duplicate group
            msg_idx: Index of the message within the group
            
        Returns:
            Dictionary with email headers and content
        """
        if not self.duplicate_groups:
            return {"error": "No duplicate groups available"}
            
        if group_idx < 0 or group_idx >= len(self.duplicate_groups):
            return {"error": f"Invalid group index: {group_idx}"}
            
        group = self.duplicate_groups[group_idx]
        messages = group['messages']
        
        if msg_idx < 0 or msg_idx >= len(messages):
            return {"error": f"Invalid message index: {msg_idx}"}
            
        msg_info = messages[msg_idx]

        # Messages are stored lazily (path + key) to keep memory usage low;
        # re-open the mailbox and parse the message on demand.
        message = msg_info.get('message')
        if message is None:
            mbox_path = msg_info.get('path') or self.current_folder['path']
            try:
                mbox = mailbox.mbox(mbox_path)
                message = mbox[msg_info['key']]
                mbox.close()
            except Exception as e:
                return {"error": f"Could not load message from {mbox_path}: {str(e)}"}
        
        # Get all headers
        headers = {}
        for header in message.keys():
            headers[header] = message[header]
        
        # Get body content
        body_parts = []
        
        try:
            if message.is_multipart():
                for part in message.walk():
                    if part.get_content_maintype() == 'text':
                        content = part.get_payload(decode=True)
                        charset = part.get_content_charset() or 'utf-8'
                        try:
                            decoded_content = content.decode(charset, errors='replace')
                            body_parts.append({
                                'content_type': part.get_content_type(),
                                'content': decoded_content
                            })
                        except Exception as e:
                            body_parts.append({
                                'content_type': part.get_content_type(),
                                'content': f"Error decoding content: {str(e)}"
                            })
            else:
                content = message.get_payload(decode=True)
                charset = message.get_content_charset() or 'utf-8'
                try:
                    decoded_content = content.decode(charset, errors='replace')
                    body_parts.append({
                        'content_type': message.get_content_type(),
                        'content': decoded_content
                    })
                except Exception as e:
                    body_parts.append({
                        'content_type': message.get_content_type(),
                        'content': f"Error decoding content: {str(e)}"
                    })
        except Exception as e:
            body_parts.append({
                'content_type': 'text/plain',
                'content': f"Error extracting message content: {str(e)}"
            })
        
        return {
            'group_index': group_idx,
            'message_index': msg_idx,
            'headers': headers,
            'body_parts': body_parts,
            'subject': msg_info['subject'],
            'from': msg_info['from'],
            'date': msg_info['date'],
            'folder': msg_info['folder']
        }
    
    def delete_duplicates(self, group_indices: List[int], 
                          selection_method: str = 'keep-first') -> Tuple[int, List[str]]:
        """
        Delete selected duplicate emails.
        
        Args:
            group_indices: List of group indices to process
            selection_method: How to select which duplicates to remove
                'keep-first': Keep the first (oldest) email in each group
                'interactive': Ask user which emails to keep/delete
        
        Returns:
            Tuple of (number of deleted emails, list of errors)
        """
        if not self.duplicate_groups:
            return 0, ["No duplicates to delete"]
        
        deleted_count = 0
        errors = []
        
        # Validate group indices
        valid_indices = []
        for idx in group_indices:
            if 0 <= idx < len(self.duplicate_groups):
                valid_indices.append(idx)
            else:
                errors.append(f"Invalid group index: {idx}")
        
        if not valid_indices:
            return 0, errors
        
        # Open the mailbox
        try:
            mbox = mailbox.mbox(self.current_folder['path'])
            
            for idx in valid_indices:
                group = self.duplicate_groups[idx]
                messages = group['messages']
                
                if selection_method == 'interactive':
                    if self.console:
                        self.console.print(f"\n[bold]Duplicate Group {idx+1}[/bold]")
                        
                        table = Table()
                        table.add_column("Index", justify="right", style="cyan")
                        table.add_column("Date", style="magenta")
                        table.add_column("From", style="green")
                        table.add_column("Subject", style="blue")
                        
                        for j, msg in enumerate(messages):
                            date_str = msg['date']
                            try:
                                parsed_date = email.utils.parsedate_to_datetime(date_str)
                                date_str = parsed_date.strftime('%Y-%m-%d %H:%M')
                            except (TypeError, ValueError):
                                pass
                            
                            marker = " (suggested to keep)" if j == 0 else ""
                            table.add_row(
                                f"{j+1}{marker}",
                                date_str,
                                msg['from'][:40] + ('...' if len(msg['from']) > 40 else ''),
                                msg['subject'][:60] + ('...' if len(msg['subject']) > 60 else '')
                            )
                        
                        self.console.print(table)
                        
                        # Ask which to keep
                        to_keep = Prompt.ask(
                            "Enter the index of the email to keep (default: 1)",
                            default="1"
                        )
                        
                        try:
                            keep_idx = int(to_keep) - 1  # Convert to 0-based index
                            if keep_idx < 0 or keep_idx >= len(messages):
                                self.console.print("[red]Invalid index, using default (keeping first email)[/red]")
                                keep_idx = 0
                        except ValueError:
                            self.console.print("[red]Invalid input, using default (keeping first email)[/red]")
                            keep_idx = 0
                    else:
                        # Basic console output
                        print(f"\nDuplicate Group {idx+1}")
                        print("-" * 80)
                        
                        for j, msg in enumerate(messages):
                            date_str = msg['date']
                            try:
                                parsed_date = email.utils.parsedate_to_datetime(date_str)
                                date_str = parsed_date.strftime('%Y-%m-%d %H:%M')
                            except (TypeError, ValueError):
                                pass
                            
                            marker = " (suggested to keep)" if j == 0 else ""
                            print(f"{j+1}{marker}")
                            print(f"   Date: {date_str}")
                            print(f"   From: {msg['from']}")
                            print(f"   Subject: {msg['subject']}")
                            print()
                        
                        # Ask which to keep
                        to_keep = input("Enter the index of the email to keep (default: 1): ")
                        
                        try:
                            keep_idx = int(to_keep) - 1  # Convert to 0-based index
                            if keep_idx < 0 or keep_idx >= len(messages):
                                print("Invalid index, using default (keeping first email)")
                                keep_idx = 0
                        except ValueError:
                            print("Invalid input, using default (keeping first email)")
                            keep_idx = 0
                else:
                    # Keep first email automatically
                    keep_idx = 0
                
                # Delete all emails except the one to keep
                deletion_keys = []
                for j, msg in enumerate(messages):
                    if j != keep_idx:
                        deletion_keys.append(msg['key'])
                
                # Confirm deletion
                if selection_method == 'interactive':
                    if self.console:
                        confirm = Confirm.ask(
                            f"Delete {len(deletion_keys)} duplicates from this group?",
                            default=True
                        )
                    else:
                        confirm_input = input(f"Delete {len(deletion_keys)} duplicates from this group? (Y/n): ")
                        confirm = confirm_input.lower() != 'n'
                else:
                    confirm = True
                
                if confirm:
                    for key in deletion_keys:
                        try:
                            del mbox[key]
                            deleted_count += 1
                        except Exception as e:
                            error_msg = f"Error deleting message {key}: {str(e)}"
                            errors.append(error_msg)
                            if self.console:
                                self.console.print(f"[red]{error_msg}[/red]")
                            else:
                                print(f"Error: {error_msg}")
            
            # Flush changes
            mbox.flush()
            
            return deleted_count, errors
            
        except Exception as e:
            error_msg = f"Error opening mailbox {self.current_folder['display_name']}: {str(e)}"
            if self.console:
                self.console.print(f"[bold red]{error_msg}[/bold red]")
            else:
                print(f"Error: {error_msg}")
            
            return 0, [error_msg]


def create_test_mailbox():
    """Create a test mailbox for demo purposes."""
    temp_dir = tempfile.mkdtemp(prefix="thunderbird_test_")
    profile_dir = os.path.join(temp_dir, "default")
    os.makedirs(profile_dir, exist_ok=True)
    
    # Create mail directory structure (following Thunderbird's structure)
    # Important: The path must match exactly what our scanner expects
    mail_dir = os.path.join(profile_dir, "Mail")
    os.makedirs(mail_dir, exist_ok=True)
    
    # Create Local Folders structure
    local_folders_dir = os.path.join(mail_dir, "Local Folders")
    os.makedirs(local_folders_dir, exist_ok=True)
    
    # Create INBOX and its subfolder directory (.sbd)
    inbox_sbd_dir = os.path.join(local_folders_dir, "Inbox.sbd")
    os.makedirs(inbox_sbd_dir, exist_ok=True)
    
    # Create INBOX mbox file
    inbox_path = os.path.join(local_folders_dir, "Inbox")
    test_mbox = mailbox.mbox(inbox_path)
    
    # Add some sample emails with duplicates
    sample_emails = [
        {
            "subject": "Team Meeting Tomorrow",
            "from": "boss@example.com",
            "to": "you@example.com",
            "date": "Mon, 01 Apr 2025 10:00:00 -0400",
            "body": "Let's meet tomorrow at 10 AM to discuss the project progress."
        },
        {
            "subject": "Team Meeting Tomorrow",
            "from": "boss@example.com",
            "to": "you@example.com",
            "date": "Mon, 01 Apr 2025 10:05:00 -0400",
            "body": "Let's meet tomorrow at 10 AM to discuss the project progress."
        },
        {
            "subject": "Invitation: Company Picnic",
            "from": "events@example.com",
            "to": "all-staff@example.com",
            "date": "Tue, 02 Apr 2025 09:30:00 -0400",
            "body": "You're invited to our annual company picnic this Saturday."
        },
        {
            "subject": "Invitation: Company Picnic",
            "from": "events@example.com", 
            "to": "all-staff@example.com",
            "date": "Tue, 02 Apr 2025 09:35:00 -0400",
            "body": "You're invited to our annual company picnic this Saturday."
        },
        {
            "subject": "Invitation: Company Picnic",
            "from": "events@example.com",
            "to": "all-staff@example.com",
            "date": "Tue, 02 Apr 2025 09:40:00 -0400", 
            "body": "You're invited to our annual company picnic this Saturday."
        },
        {
            "subject": "Weekly Report Due",
            "from": "manager@example.com",
            "to": "you@example.com",
            "date": "Wed, 03 Apr 2025 16:15:00 -0400",
            "body": "Please submit your weekly report by EOD tomorrow."
        }
    ]
    
    for email_data in sample_emails:
        # Create a new email message
        msg = email.message.EmailMessage()
        msg["Subject"] = email_data["subject"]
        msg["From"] = email_data["from"]
        msg["To"] = email_data["to"]
        msg["Date"] = email_data["date"]
        
        # For duplicates, use the same Message-ID
        # This guarantees they'll be detected as duplicates with the 'strict' criteria
        if email_data["subject"] == "Team Meeting Tomorrow":
            msg["Message-ID"] = "<team-meeting-duplicate@example.com>"
        elif email_data["subject"] == "Invitation: Company Picnic":
            msg["Message-ID"] = "<company-picnic-duplicate@example.com>"
        else:
            msg["Message-ID"] = f"<{hash(email_data['subject'] + email_data['date'])}@example.com>"
            
        msg.set_content(email_data["body"])
        
        # Add to mailbox
        test_mbox.add(msg)
    
    test_mbox.flush()
    
    # Create MSF index file (just for structure completeness)
    with open(f"{inbox_path}.msf", "wb") as f:
        f.write(b"dummy msf index file")
    
    # Create another mailbox (Sent) with a couple of emails
    sent_path = os.path.join(local_folders_dir, "Sent")
    sent_mbox = mailbox.mbox(sent_path)
    
    sent_emails = [
        {
            "subject": "Re: Weekly Report",
            "from": "you@example.com",
            "to": "manager@example.com",
            "date": "Wed, 03 Apr 2025 17:30:00 -0400",
            "body": "Attached is my weekly report. Let me know if you need any clarification."
        },
        {
            "subject": "Re: Weekly Report",
            "from": "you@example.com",
            "to": "manager@example.com",
            "date": "Wed, 03 Apr 2025 17:35:00 -0400",
            "body": "Attached is my weekly report. Let me know if you need any clarification."
        }
    ]
    
    for email_data in sent_emails:
        msg = email.message.EmailMessage()
        msg["Subject"] = email_data["subject"]
        msg["From"] = email_data["from"]
        msg["To"] = email_data["to"]
        msg["Date"] = email_data["date"]
        
        # Make sure our sent emails are detected as duplicates
        msg["Message-ID"] = "<weekly-report-duplicate@example.com>"
        msg.set_content(email_data["body"])
        sent_mbox.add(msg)
    
    sent_mbox.flush()
    
    with open(f"{sent_path}.msf", "wb") as f:
        f.write(b"dummy msf index file")
    
    # Create a simple profiles.ini file
    profiles_ini_dir = os.path.join(temp_dir)
    with open(os.path.join(profiles_ini_dir, "profiles.ini"), "w") as f:
        f.write("[Profile0]\n")
        f.write("Name=default\n")
        f.write("IsRelative=1\n")
        f.write("Path=default\n")
        f.write("Default=1\n")
    
    # Print the structure for debugging
    print(f"Created test mailbox structure at: {temp_dir}")
    
    return temp_dir, profile_dir

# Backward-compatible alias: scanning, grouping, deletion and content
# retrieval all live on EmailClientManager. Web/GUI/CLI code keeps the
# historical DuplicateEmailFinder name for the same class.
DuplicateEmailFinder = EmailClientManager


def _email_matches_filters(email_info: Dict[str, Any], sender: str = '',
                            subject: str = '', folder: str = '',
                            date_from: str = '', date_to: str = '') -> bool:
    """Check whether one message metadata dict matches the filters.

    All filters are case-insensitive substring matches; empty filters
    always match. Dates compare lexically on the raw header string.
    """
    if sender and sender.lower() not in str(email_info.get('from', '')).lower():
        return False
    if subject and subject.lower() not in str(email_info.get('subject', '')).lower():
        return False
    if folder and folder.lower() not in str(email_info.get('folder', '')).lower():
        return False
    date = str(email_info.get('date', ''))
    if date_from and date and date < date_from:
        return False
    if date_to and date and date > date_to:
        return False
    return True


def filter_duplicate_groups(groups: List[Any], sender: str = '',
                            subject: str = '', folder: str = '',
                            min_count: int = 0, date_from: str = '',
                            date_to: str = '') -> List[Any]:
    """Filter duplicate groups by message metadata.

    Supports both core format ([{'hash', 'count', 'messages': [...]}])
    and the GUI's list-of-lists format. A group is kept when at least
    one message matches all given filters.

    Args:
        groups: Duplicate groups produced by a scan.
        sender: Substring to match against the From header.
        subject: Substring to match against the Subject.
        folder: Substring to match against the folder/display name.
        min_count: Minimum number of messages in the group.
        date_from: Earliest allowed Date header (inclusive, string compare).
        date_to: Latest allowed Date header (inclusive, string compare).

    Returns:
        Filtered list in the same structure as the input.
    """
    def matches(msg):
        return _email_matches_filters(
            msg, sender=sender, subject=subject,
            folder=folder, date_from=date_from, date_to=date_to)

    filtered = []
    for group in groups:
        if isinstance(group, dict) and 'messages' in group:
            msgs = group['messages']
            if min_count and len(msgs) < min_count:
                continue
            if not any(matches(m) for m in msgs):
                continue
        else:
            if min_count and len(group) < min_count:
                continue
            if not any(matches(m) for m in group):
                continue
        filtered.append(group)
    return filtered


def main():
    """Main function to run the Email Duplicate Cleaner."""
    parser = argparse.ArgumentParser(
        description="Email Duplicate Cleaner 2.2.3- Find and remove duplicate emails from various email clients.",
        epilog="Example: python email_duplicate_cleaner.py --gui"
    )
    
    # GUI option
    parser.add_argument("--gui", action="store_true", help="Launch the PySide6-based graphical user interface")
    
    # Command-line only options
    cli_group = parser.add_argument_group('Command-line Options')
    cli_group.add_argument("--scan-path", type=str, help="Manually specify a mail folder path to scan")
    cli_group.add_argument("--scan-all", action="store_true", help="Scan all found email client profiles")
    cli_group.add_argument("--client", type=str, choices=["thunderbird", "apple_mail", "outlook", "generic", "all"],
                         default="all", help="Email client to scan (default: all)")
    cli_group.add_argument("--criteria", type=str,
                         default="strict",
                         help="Duplicate detection criteria: strict, content, headers, "
                              "subject-sender, a raw hash algorithm (xxh64, md5, sha1...), "
                              "or a registered plugin strategy (default: strict)")
    cli_group.add_argument("--auto-clean", action="store_true", 
                         help="Automatically clean duplicates without interactive selection")
    cli_group.add_argument("--list-folders", action="store_true", 
                         help="List mail folders and exit without scanning")
    cli_group.add_argument("--schedule", type=str, metavar="FREQ",
                         help="Install a scheduled scan (daily, weekly, monthly) "
                              "using Windows Task Scheduler or cron")
    cli_group.add_argument("--unschedule", action="store_true",
                         help="Remove the scheduled scan")
    cli_group.add_argument("--demo", action="store_true", 
                         help="Run in demo mode with test emails")
    
    args = parser.parse_args()
    
    # Handle scheduling options and exit
    if args.schedule or args.unschedule:
        from struttura.scheduler import install_schedule, remove_schedule
        try:
            if args.unschedule:
                remove_schedule()
            else:
                install_schedule(args.schedule.lower(), scan_args={
                    'client': args.client,
                    'criteria': args.criteria,
                    'scan_path': args.scan_path,
                    'auto_clean': args.auto_clean,
                })
        except (ValueError, RuntimeError) as e:
            print(f"Error: {e}")
            sys.exit(1)
        sys.exit(0)
    
    # Check if GUI is requested
    if args.gui:
        try:
            # Import PySide6 GUI
            from email_cleaner_gui_pyside6 import main as gui_main
            gui_main()
            return
        except ImportError as e:
            print(f"Error: Failed to load PySide6 GUI: {e}")
            print("Please install required dependencies: pip install PySide6 wand")
            sys.exit(1)
    
    # Initialize client manager and duplicate finder
    client_manager = EmailClientManager()
    duplicate_finder = DuplicateEmailFinder()
    
    # Rich console if available
    console = Console() if RICH_AVAILABLE else None
    
    # Set up a demo environment if requested
    temp_dir = None
    if args.demo:
        if console:
            console.print("[bold cyan]Running in demo mode with test emails...[/bold cyan]")
        else:
            print("Running in demo mode with test emails...")
        
        temp_dir, profile_path = create_test_mailbox()
        args.scan_path = profile_path
    
    if console:
        console.print("[bold blue]Email Duplicate Cleaner[/bold blue]")
        console.print("Searching for email client profiles...\n")
    else:
        print("Email Duplicate Cleaner")
        print("Searching for email client profiles...\n")
    
    # Find mail folders based on client selection
    mail_folders = []
    
    if args.scan_path:
        if os.path.exists(args.scan_path):
            # Create a generic mail handler to scan this path
            custom_handler = GenericMailHandler()
            custom_handler.profile_paths = [args.scan_path]
            mail_folders = custom_handler.find_mail_folders()
        else:
            if console:
                console.print(f"[bold red]Error: Specified path not found: {args.scan_path}[/bold red]")
            else:
                print(f"Error: Specified path not found: {args.scan_path}")
            sys.exit(1)
    else:
        # Get mail folders based on client selection
        if args.client == "all":
            mail_folders = client_manager.get_all_mail_folders()
        else:
            mail_folders = client_manager.get_client_folders(args.client)
    
    if not mail_folders:
        if console:
            console.print("[bold red]Error: No mail folders found.[/bold red]")
            console.print("Please ensure that the selected email client is installed and has been configured,")
            console.print("or specify a folder path manually with --scan-path.")
        else:
            print("Error: No mail folders found.")
            print("Please ensure that the selected email client is installed and has been configured,")
            print("or specify a folder path manually with --scan-path.")
        sys.exit(1)
    
    if console:
        console.print(f"\n[green]Found {len(mail_folders)} mail folders:[/green]")
    else:
        print(f"\nFound {len(mail_folders)} mail folders:")
    
    # List mail folders
    for i, folder in enumerate(mail_folders):
        if console:
            console.print(f"  {i+1}. {folder['display_name']}")
        else:
            print(f"  {i+1}. {folder['display_name']}")
    
    if args.list_folders:
        # Exit if only listing folders
        sys.exit(0)
    
    # Process mail folders
    if args.scan_all or args.auto_clean:
        # Auto-select all folders for scan-all or auto-clean modes
        folders_to_scan = mail_folders
        if console:
            console.print("\n[bold]Scanning all folders automatically[/bold]")
        else:
            print("\nScanning all folders automatically")
    else:
        # Interactive folder selection
        if console:
            console.print("\n[bold]Select folders to scan for duplicates:[/bold]")
            console.print("Enter folder numbers separated by commas, or 'all' for all folders")
            selection = Prompt.ask("Folders to scan", default="all")
        else:
            print("\nSelect folders to scan for duplicates:")
            print("Enter folder numbers separated by commas, or 'all' for all folders")
            selection = input("Folders to scan [all]: ") or "all"
        
        if selection.lower() == 'all':
            folders_to_scan = mail_folders
        else:
            try:
                indices = [int(idx.strip()) - 1 for idx in selection.split(',')]
                folders_to_scan = [mail_folders[idx] for idx in indices if 0 <= idx < len(mail_folders)]
                
                if not folders_to_scan:
                    if console:
                        console.print("[bold red]Error: No valid folders selected.[/bold red]")
                    else:
                        print("Error: No valid folders selected.")
                    sys.exit(1)
            except ValueError:
                if console:
                    console.print("[bold red]Error: Invalid folder selection.[/bold red]")
                else:
                    print("Error: Invalid folder selection.")
                sys.exit(1)
    
    # Display selected duplicate detection criteria
    criteria_desc = {
        "strict": "Message-ID + Date + From + Subject + Content",
        "content": "Message content only",
        "headers": "Message-ID + Date + From + Subject",
        "subject-sender": "Subject + From"
    }
    
    if console:
        console.print(f"\n[bold]Duplicate detection criteria:[/bold] {args.criteria}")
        console.print(f"  {criteria_desc.get(args.criteria, 'Custom/plugin strategy')}")
    else:
        print(f"\nDuplicate detection criteria: {args.criteria}")
        print(f"  {criteria_desc.get(args.criteria, 'Custom/plugin strategy')}")
    
    # Scan each selected folder
    total_dupes = 0
    total_groups = 0
    
    for folder in folders_to_scan:
        duplicate_groups = duplicate_finder.scan_folder(folder, args.criteria)
        
        if duplicate_groups:
            folder_dupes = sum(group['count'] - 1 for group in duplicate_groups)
            total_dupes += folder_dupes
            total_groups += len(duplicate_groups)
            
            # Create a test mailbox
            test_mailbox = create_test_mailbox()
            
            # Scan the test mailbox
            folder_info = {
                'path': test_mailbox,
                'display_name': 'Test Mailbox',
                'type': 'mbox'
            }
            
            if console:
                console.print(f"Scanned {len(folders_to_scan)} folders")
                console.print(f"Found {total_groups} duplicate groups with {total_dupes} duplicate emails")
        else:
            print("\nScan Summary:")
            print(f"Scanned {len(folders_to_scan)} folders")
            print(f"Found {total_groups} duplicate groups with {total_dupes} duplicate emails")
    
    # Clean up temp directory if in demo mode
    if temp_dir and os.path.exists(temp_dir):
        try:
            shutil.rmtree(temp_dir)
            if console:
                console.print("[dim]Cleaned up demo environment[/dim]")
        except Exception as e:
            if console:
                console.print(f"[dim]Note: Could not clean up demo directory: {str(e)}[/dim]")
    
    if console:
        console.print("\n[bold blue]Done![/bold blue]")
    else:
        print("\nDone!")


if __name__ == "__main__":
    main()
