"""
Errors for what was removed in version 0.7.

Everything here only tells users of an earlier version what to use instead, and
can be deleted once nobody is expected to upgrade from one.
"""

import functools
import typing as t

MIGRATION_PAGE = "https://docs.geoparser.app/en/latest/migration.html"


def removed(name: str, instead: str) -> str:
    """
    Return the message for something that was removed.

    Args:
        name: What was removed
        instead: What to use instead, as a sentence

    Returns:
        Message that also refers to the migration page
    """
    return f"{name} was removed in geoparser 0.7. {instead} See {MIGRATION_PAGE}"


def removed_argument(name: str, instead: str) -> t.Callable[[t.Callable], t.Callable]:
    """
    Create a decorator that reports the use of a removed keyword argument.

    Args:
        name: Name of the argument
        instead: What to use instead, as a sentence. ``{value!r}`` stands for the
            value that was passed.

    Returns:
        Decorator for the function that no longer has the argument
    """

    def decorator(function: t.Callable) -> t.Callable:
        @functools.wraps(function)
        def wrapper(*args, **kwargs):
            if name in kwargs:
                message = instead.format(value=kwargs[name])
                raise TypeError(removed(f"The argument '{name}'", message))
            return function(*args, **kwargs)

        return wrapper

    return decorator
