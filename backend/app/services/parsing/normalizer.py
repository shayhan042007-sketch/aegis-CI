"""Shared deterministic normalisation engine with source provenance."""

import ipaddress
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


@dataclass
class NormalizedTimestamp:
    raw: str | None
    timezone_raw: str | None
    utc_dt: datetime | None
    uncertain: bool
    assumption: str | None
    error: str | None = None


@dataclass
class NormalizedPhone:
    raw: str | None
    normalized: str | None
    valid: bool
    warning: str | None = None
    error: str | None = None


@dataclass
class NormalizedAmount:
    raw: str | None
    decimal_value: Decimal | None
    currency: str | None
    valid: bool
    warning: str | None = None
    error: str | None = None


@dataclass
class NormalizedIP:
    raw: str | None
    canonical: str | None
    valid: bool
    error: str | None = None


def normalize_identifier(value: object) -> tuple[str | None, str | None]:
    """Preserve original value (including leading zeros) and normalize whitespace."""
    if value is None:
        return None, None
    raw = str(value)
    stripped = raw.strip()
    if not stripped or stripped.lower() in {"nan", "none", "null", "na"}:
        return None, None
    norm = re.sub(r"\s+", " ", stripped)
    return raw, norm


def normalize_phone(value: object, *, required: bool = False) -> NormalizedPhone:
    """Normalise Indian/international phone numbers while preserving raw text."""
    raw, norm = normalize_identifier(value)
    if norm is None:
        if required:
            return NormalizedPhone(raw=None, normalized=None, valid=False, error="Missing phone number.")
        return NormalizedPhone(raw=None, normalized=None, valid=True)

    cleaned = re.sub(r"[\s\-\(\)]", "", norm)
    if cleaned.startswith("+91"):
        digits = cleaned[3:]
        if len(digits) == 10 and digits.isdigit() and digits[0] in "6789":
            return NormalizedPhone(raw=raw, normalized=f"+91{digits}", valid=True)
    elif cleaned.startswith("91") and len(cleaned) == 12 and cleaned[2:].isdigit():
        if cleaned[2] in "6789":
            return NormalizedPhone(raw=raw, normalized=f"+91{cleaned[2:]}", valid=True)
    elif cleaned.startswith("0") and len(cleaned) == 11 and cleaned[1:].isdigit():
        if cleaned[1] in "6789":
            return NormalizedPhone(raw=raw, normalized=f"+91{cleaned[1:]}", valid=True)
    elif len(cleaned) == 10 and cleaned.isdigit() and cleaned[0] in "6789":
        return NormalizedPhone(raw=raw, normalized=f"+91{cleaned}", valid=True)
    elif cleaned.startswith("+") and cleaned[1:].isdigit() and 8 <= len(cleaned[1:]) <= 15:
        return NormalizedPhone(raw=raw, normalized=cleaned, valid=True)

    return NormalizedPhone(
        raw=raw,
        normalized=None,
        valid=False,
        error=f"Invalid phone number format: '{raw}'.",
    )


def normalize_timestamp(
    value: object,
    *,
    explicit_timezone: str | None = None,
    configured_timezone: str | None = None,
    required: bool = True,
) -> NormalizedTimestamp:
    """Parse timestamp without silently assuming UTC or IST when timezone is missing."""
    raw, norm = normalize_identifier(value)
    if norm is None:
        if required:
            return NormalizedTimestamp(
                raw=None,
                timezone_raw=None,
                utc_dt=None,
                uncertain=True,
                assumption=None,
                error="Missing required timestamp.",
            )
        return NormalizedTimestamp(
            raw=None,
            timezone_raw=None,
            utc_dt=None,
            uncertain=False,
            assumption=None,
        )

    tz_raw = explicit_timezone.strip() if explicit_timezone and explicit_timezone.strip() else None

    # Handle trailing IST/UTC labels in string
    working = norm
    if working.upper().endswith(" IST"):
        tz_raw = tz_raw or "Asia/Kolkata"
        working = working[:-4].strip()
    elif working.upper().endswith(" UTC"):
        tz_raw = tz_raw or "UTC"
        working = working[:-4].strip()

    parsed: datetime | None = None
    try:
        iso_candidate = working.replace("Z", "+00:00") if working.endswith("Z") else working
        parsed = datetime.fromisoformat(iso_candidate)
    except ValueError:
        for fmt in (
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%d-%m-%Y %H:%M:%S",
            "%d/%m/%Y %H:%M:%S",
            "%d-%m-%Y %H:%M",
            "%d/%m/%Y %H:%M",
            "%Y-%m-%d",
            "%d-%m-%Y",
            "%d/%m/%Y",
        ):
            try:
                parsed = datetime.strptime(working, fmt)
                break
            except ValueError:
                continue

    if parsed is None:
        return NormalizedTimestamp(
            raw=raw,
            timezone_raw=tz_raw,
            utc_dt=None,
            uncertain=True,
            assumption=None,
            error=f"Unrecognised timestamp format: '{raw}'.",
        )

    if parsed.tzinfo is not None:
        return NormalizedTimestamp(
            raw=raw,
            timezone_raw=str(parsed.tzinfo),
            utc_dt=parsed.astimezone(timezone.utc),
            uncertain=False,
            assumption="Embedded timezone offset in source value",
        )

    tz_name = tz_raw or configured_timezone
    if tz_name:
        try:
            mapped = "Asia/Kolkata" if tz_name.upper() == "IST" else tz_name
            tz_obj = ZoneInfo(mapped)
            localized = parsed.replace(tzinfo=tz_obj)
            source_note = (
                f"Source timezone column '{tz_raw}'"
                if tz_raw
                else f"Parser configuration default_timezone='{configured_timezone}'"
            )
            return NormalizedTimestamp(
                raw=raw,
                timezone_raw=tz_raw,
                utc_dt=localized.astimezone(timezone.utc),
                uncertain=False,
                assumption=source_note,
            )
        except ZoneInfoNotFoundError:
            pass

    # Timezone missing/ambiguous: retain original and mark uncertain; never silently assume UTC or IST
    return NormalizedTimestamp(
        raw=raw,
        timezone_raw=tz_raw,
        utc_dt=None,
        uncertain=True,
        assumption="Timezone missing or ambiguous; UTC conversion withheld",
    )


def normalize_amount(
    value: object,
    *,
    currency_value: object = None,
    default_currency: str | None = None,
    required: bool = False,
) -> NormalizedAmount:
    """Parse financial amounts using Decimal (never binary float)."""
    raw, norm = normalize_identifier(value)
    _, curr_norm = normalize_identifier(currency_value)
    currency = curr_norm.upper() if curr_norm else (default_currency.upper() if default_currency else None)

    if norm is None:
        if required:
            return NormalizedAmount(
                raw=None,
                decimal_value=None,
                currency=currency,
                valid=False,
                error="Missing required financial amount.",
            )
        return NormalizedAmount(raw=None, decimal_value=None, currency=currency, valid=True)

    cleaned = norm.replace(",", "").strip()
    for sym, sym_curr in (("₹", "INR"), ("Rs.", "INR"), ("Rs", "INR"), ("$", "USD")):
        if cleaned.startswith(sym):
            cleaned = cleaned[len(sym) :].strip()
            if currency is None:
                currency = sym_curr

    try:
        dec = Decimal(cleaned)
    except InvalidOperation:
        return NormalizedAmount(
            raw=raw,
            decimal_value=None,
            currency=currency,
            valid=False,
            error=f"Malformed financial amount: '{raw}'.",
        )

    if dec < 0:
        return NormalizedAmount(
            raw=raw,
            decimal_value=None,
            currency=currency,
            valid=False,
            error=f"Negative amount not permitted in unsigned field: '{raw}'.",
        )

    warning = None
    if currency is None:
        warning = "Currency missing in source record and not inferred."
    return NormalizedAmount(
        raw=raw,
        decimal_value=dec.quantize(Decimal("0.01")),
        currency=currency,
        valid=True,
        warning=warning,
    )


def normalize_ip(value: object, *, required: bool = False) -> NormalizedIP:
    raw, norm = normalize_identifier(value)
    if norm is None:
        if required:
            return NormalizedIP(raw=None, canonical=None, valid=False, error="Missing IP address.")
        return NormalizedIP(raw=None, canonical=None, valid=True)
    try:
        ip_obj = ipaddress.ip_address(norm)
        return NormalizedIP(raw=raw, canonical=str(ip_obj), valid=True)
    except ValueError:
        return NormalizedIP(raw=raw, canonical=None, valid=False, error=f"Invalid IP address: '{raw}'.")


def normalize_port(value: object) -> tuple[int | None, str | None]:
    _, norm = normalize_identifier(value)
    if norm is None:
        return None, None
    try:
        port = int(float(norm)) if "." in norm and norm.endswith(".0") else int(norm)
    except ValueError:
        return None, f"Invalid port number: '{norm}'."
    if not (0 <= port <= 65535):
        return None, f"Port out of range (0-65535): {port}."
    return port, None


def normalize_duration_seconds(value: object) -> tuple[int | None, str | None]:
    _, norm = normalize_identifier(value)
    if norm is None:
        return None, None
    try:
        val = int(norm)
    except ValueError:
        return None, f"Invalid duration value: '{norm}'."
    if val < 0:
        return None, f"Negative duration not permitted: {val}."
    return val, None


def normalize_coordinate(value: object, *, is_lat: bool) -> tuple[Decimal | None, str | None]:
    _, norm = normalize_identifier(value)
    if norm is None:
        return None, None
    try:
        dec = Decimal(norm)
    except InvalidOperation:
        return None, f"Invalid coordinate: '{norm}'."
    limit = Decimal("90") if is_lat else Decimal("180")
    if dec < -limit or dec > limit:
        return None, f"Coordinate out of range: {dec}."
    return dec.quantize(Decimal("0.0000001")), None
