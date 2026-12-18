"""Errors of data sources; messages never carry passwords or tokens."""


class SourceError(Exception):
    """The source cannot get data right now: connection lost, server refused, timeout."""


class SourceAuthError(SourceError):
    """The server rejected the credentials; retrying with the same ones is pointless."""


class CommandNotAllowedError(SourceError):
    """A command outside the read-only whitelist was about to be sent."""


class SourceEndedError(SourceError):
    """A recording has no more frames; the stream ended normally."""
