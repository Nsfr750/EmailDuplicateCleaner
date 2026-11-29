#!/usr/bin/env python3
"""Duplicate-detection strategy registry for Email Duplicate Cleaner.

This module implements a small plugin system that lets third-party code
register custom strategies for detecting duplicate emails. A strategy is
a callable that receives an :class:`email.message.Message` and returns a
string key: messages producing the same key are considered duplicates.

Built-in strategies (``strict``, ``content``, ``headers`` and
``subject-sender``) are implemented inside
:meth:`email_duplicate_cleaner.DuplicateEmailFinder.compute_email_hash`;
custom strategies registered here take precedence over them when the same
name is used.

Example::

    from struttura.detectors import register_strategy

    def by_subject_only(msg):
        return (msg.get('Subject') or '').strip().lower()

    register_strategy('subject-only', by_subject_only,
                      description='Duplicates share the same subject')

Then run a scan with ``criteria='subject-only'``.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional

#: A detection strategy maps an email.message.Message to a hash key string.
StrategyFunc = Callable[[Any], str]

# Built-in criteria handled natively by DuplicateEmailFinder.compute_email_hash
BUILTIN_STRATEGIES: tuple = ("strict", "content", "headers", "subject-sender")

_REGISTRY: Dict[str, Dict[str, Any]] = {}


class DetectionStrategy:
    """Base class for object-oriented detection strategies.

    Subclass and override :meth:`compute_hash` to implement a custom
    criterion, then register an instance (or the class itself) with
    :func:`register_strategy`::

        class LooseSubject(DetectionStrategy):
            name = 'loose-subject'
            description = 'Normalised subject only'

            def compute_hash(self, msg):
                return ' '.join(
                    (msg.get('Subject') or '').lower().split())

        register_strategy('loose-subject', LooseSubject)
    """

    #: Default strategy name; subclasses may override.
    name: str = ""
    #: Human-readable description; subclasses may override.
    description: str = ""
    #: Optional author attribution; subclasses may override.
    author: str = ""

    def compute_hash(self, msg: Any) -> str:
        """Return the duplicate-detection key for ``msg``.

        Messages returning equal keys are grouped as duplicates.
        """
        raise NotImplementedError

    def __call__(self, msg: Any) -> str:
        """Delegate calls to :meth:`compute_hash`."""
        return self.compute_hash(msg)


def register_strategy(
    name: str = "",
    func: Any = None,
    description: str = "",
    author: str = "",
) -> Any:
    """Register a custom duplicate-detection strategy.

    Args:
        name: Unique strategy name used as the ``criteria``/``hash_method``
            value when scanning.
        func: A callable taking an ``email.message.Message`` and returning
            a string, a ``DetectionStrategy`` instance, or a
            ``DetectionStrategy`` subclass (instantiated automatically).
            Two messages returning the same value are treated as
            duplicates.
        description: Optional human-readable description.
        author: Optional author attribution.

    Returns:
        The registered ``func`` unchanged, so the function can also be
        used as a decorator::

            @register_strategy('my-rule')
            def my_rule(msg): ...

    Raises:
        ValueError: If ``name`` is empty or ``func`` is not callable.
    """
    # Decorator usage: @register_strategy('my-rule')
    if func is None:
        def _decorator(real_func: Any) -> Any:
            return register_strategy(name, real_func, description, author)
        return _decorator

    # Support DetectionStrategy classes and instances
    if isinstance(func, type) and issubclass(func, DetectionStrategy):
        instance = func()
        description = description or instance.description
        author = author or instance.author
        name = name or instance.name
        func = instance
    elif isinstance(func, DetectionStrategy):
        description = description or func.description
        author = author or func.author
        name = name or func.name

    if not name or not isinstance(name, str):
        raise ValueError("Strategy name must be a non-empty string")
    if not callable(func):
        raise ValueError("Strategy must be a callable")

    _REGISTRY[name.strip().lower()] = {
        "func": func,
        "description": description,
        "author": author,
        "builtin": False,
    }
    return func


def unregister_strategy(name: str) -> bool:
    """Remove a previously registered strategy.

    Args:
        name: Strategy name.

    Returns:
        True if a strategy was removed, False if it did not exist.
    """
    return _REGISTRY.pop(name.strip().lower(), None) is not None


def get_strategy(name: str) -> Optional[StrategyFunc]:
    """Return the callable for a registered strategy, or None."""
    entry = _REGISTRY.get(name.strip().lower())
    return entry["func"] if entry else None


def has_strategy(name: str) -> bool:
    """Return True if ``name`` is a known strategy (built-in or custom)."""
    return name in BUILTIN_STRATEGIES or name.strip().lower() in _REGISTRY


def list_strategies() -> Dict[str, Dict[str, str]]:
    """List all available strategies with their metadata.

    Returns:
        Dict mapping strategy name to ``{'description': str,
        'author': str, 'builtin': bool}``.
    """
    strategies: Dict[str, Dict[str, str]] = {
        "strict": {
            "description": "Message-ID + Date + From + Subject + body",
            "author": "built-in",
            "builtin": True,
        },
        "content": {
            "description": "Message body only (ignores headers)",
            "author": "built-in",
            "builtin": True,
        },
        "headers": {
            "description": "Message-ID + Date + From + Subject",
            "author": "built-in",
            "builtin": True,
        },
        "subject-sender": {
            "description": "Subject + From only",
            "author": "built-in",
            "builtin": True,
        },
    }
    for name, entry in _REGISTRY.items():
        strategies[name] = {
            "description": entry["description"],
            "author": entry["author"],
            "builtin": False,
        }
    return strategies
