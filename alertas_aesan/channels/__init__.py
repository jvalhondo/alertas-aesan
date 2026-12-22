"""Adaptadores de canal. Añadir un canal = escribir una clase con `name` y `send(alert)`."""

from .base import Channel
from .ntfy import NtfyChannel
from .telegram import TelegramChannel

__all__ = ["Channel", "NtfyChannel", "TelegramChannel"]
