"""Dataclasses for protocol response payloads.

Each dataclass corresponds to a schema under ``spec/v1/schemas/`` and
provides a ``.to_dict()`` method emitting a JSON-serializable dict that
validates against the matching schema. Authors construct these directly to
get type-checked response building; the SDK serializes them to JSON Lines.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


def _strip_none(d: dict[str, Any]) -> dict[str, Any]:
    """Remove keys whose value is ``None``. Schemas use ``additionalProperties: false``
    so unset optional fields must not appear in serialized output."""
    return {k: v for k, v in d.items() if v is not None}


@dataclass
class SpecResponse:
    """Response payload for the ``spec`` command.

    Matches ``spec/v1/schemas/spec.schema.json``. Required fields: ``name``,
    ``version``, ``protocolVersion``, ``inputSchema``, ``outputSchema``.
    """

    name: str
    version: str
    protocolVersion: str
    inputSchema: dict[str, Any]
    outputSchema: dict[str, Any]
    description: str | None = None
    author: str | None = None
    license: str | None = None
    supportedExportFormats: list[str] | None = None
    supportedLocales: list[str] | None = None
    ontologyRefs: list[str] | None = None
    kind: str | None = None
    engines: dict[str, str] | None = None

    def to_dict(self) -> dict[str, Any]:
        return _strip_none(asdict(self))


@dataclass
class FieldGroup:
    """A UI group of input fields. Member of :class:`UiResponse.groups`."""

    key: str
    label: str
    fields: list[str]
    description: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return _strip_none(asdict(self))


@dataclass
class UiResponse:
    """Response payload for the ``ui`` command.

    Matches ``spec/v1/schemas/ui.schema.json``. The ``groups`` field is the
    canonical list of input-form groups; each group's ``fields`` paths must
    reference real properties in ``spec.inputSchema``.
    """

    groups: list[FieldGroup]

    def to_dict(self) -> dict[str, Any]:
        return {"groups": [g.to_dict() for g in self.groups]}


@dataclass
class I18nResponse:
    """Response payload for the ``i18n`` command.

    Matches ``spec/v1/schemas/i18n.schema.json``. ``strings`` is a flat
    mapping from string keys to localized values.
    """

    locale: str
    strings: dict[str, str]

    def to_dict(self) -> dict[str, Any]:
        return {"locale": self.locale, "strings": dict(self.strings)}


@dataclass
class ValidationError:
    """A single validation error inside a :class:`ValidateResponse`."""

    path: str
    code: str
    message: str
    severity: str = "error"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ValidateResponse:
    """Response payload for the ``validate`` command and for invalid ``run``/``export`` inputs.

    Matches ``spec/v1/schemas/validate.schema.json``.
    """

    valid: bool
    errors: list[ValidationError] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"valid": self.valid, "errors": [e.to_dict() for e in self.errors]}


@dataclass
class RunProgress:
    """A progress line in the ``run`` JSON-Lines output stream.

    Matches ``spec/v1/schemas/run-progress.schema.json``. The ``type`` field
    is a fixed discriminator ``"progress"``.
    """

    percent: int
    stage: str | None = None
    message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"type": "progress", "percent": self.percent}
        if self.stage is not None:
            out["stage"] = self.stage
        if self.message is not None:
            out["message"] = self.message
        return out


@dataclass
class RunResult:
    """The terminal line in the ``run`` JSON-Lines output stream.

    Matches ``spec/v1/schemas/run-result.schema.json``. The ``type`` field
    is a fixed discriminator ``"result"``.
    """

    data: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {"type": "result", "data": dict(self.data)}


@dataclass
class ExportResponse:
    """Response payload for the ``export`` command.

    Matches ``spec/v1/schemas/export.schema.json``.
    """

    format: str
    outputPath: str
    byteSize: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ProtocolError:
    """A per-message error envelope emitted on STDOUT.

    Matches ``spec/v1/schemas/error.schema.json`` with the additional
    ``type: "error"`` discriminator added by the wire format.
    """

    code: str
    message: str
    details: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"type": "error", "code": self.code, "message": self.message}
        if self.details:
            out["details"] = dict(self.details)
        return out
