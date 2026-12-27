"""Modular deterministic parsers for CDR, IPDR, CAF, BANK, UPI, and TOWER records."""

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from app.services.parsing.normalizer import (
    normalize_amount,
    normalize_coordinate,
    normalize_duration_seconds,
    normalize_identifier,
    normalize_ip,
    normalize_phone,
    normalize_port,
    normalize_timestamp,
)

PARSER_VERSION = "1.0.0"


@dataclass
class ParsedRecord:
    source_row_number: int
    source_page_number: int | None
    source_record_id: str | None
    validation_status: str  # VALID, VALID_WITH_WARNINGS, QUARANTINED
    warning_messages: list[str] = field(default_factory=list)
    validation_errors: list[str] = field(default_factory=list)

    original_timestamp_raw: str | None = None
    original_timezone_raw: str | None = None
    normalized_timestamp_utc: datetime | None = None
    timestamp_uncertain: bool = False
    timezone_assumption: str | None = None

    primary_identifier_raw: str | None = None
    primary_identifier_norm: str | None = None
    secondary_identifier_raw: str | None = None
    secondary_identifier_norm: str | None = None

    amount_raw: str | None = None
    amount_decimal: Decimal | None = None
    currency: str | None = None

    ip_address_raw: str | None = None
    ip_address_norm: str | None = None
    source_port: int | None = None
    dest_ip_norm: str | None = None
    dest_port: int | None = None
    latitude: Decimal | None = None
    longitude: Decimal | None = None

    fingerprint: str = ""
    normalized_payload: dict = field(default_factory=dict)
    original_row_data: dict = field(default_factory=dict)


def _get(row: dict, mapping: dict[str, str], field_name: str) -> object:
    col = mapping.get(field_name)
    if not col:
        return None
    return row.get(col)


def _compute_fingerprint(record_type: str, parts: list[str | None]) -> str:
    joined = "|".join(p or "" for p in [record_type, *parts])
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def parse_row(
    parser_type: str,
    row: dict,
    row_number: int,
    mapping: dict[str, str],
    *,
    default_timezone: str | None = None,
    default_currency: str | None = None,
) -> ParsedRecord:
    page_raw = row.get("__source_page")
    source_page = int(page_raw) if page_raw and str(page_raw).isdigit() else None
    clean_orig = {k: v for k, v in row.items() if k != "__source_page"}

    if parser_type == "CDR":
        return _parse_cdr(clean_orig, row_number, source_page, mapping, default_timezone)
    if parser_type == "IPDR":
        return _parse_ipdr(clean_orig, row_number, source_page, mapping, default_timezone)
    if parser_type == "CAF":
        return _parse_caf(clean_orig, row_number, source_page, mapping, default_timezone)
    if parser_type == "BANK":
        return _parse_bank(clean_orig, row_number, source_page, mapping, default_timezone, default_currency)
    if parser_type == "UPI":
        return _parse_upi(clean_orig, row_number, source_page, mapping, default_timezone, default_currency)
    if parser_type == "TOWER":
        return _parse_tower(clean_orig, row_number, source_page, mapping, default_timezone)
    raise ValueError(f"Unsupported parser type: {parser_type}")


def _finalize(rec: ParsedRecord, fp_parts: list[str | None], record_type: str) -> ParsedRecord:
    rec.fingerprint = _compute_fingerprint(record_type, fp_parts)
    if rec.validation_errors:
        rec.validation_status = "QUARANTINED"
    elif rec.warning_messages:
        rec.validation_status = "VALID_WITH_WARNINGS"
    else:
        rec.validation_status = "VALID"
    return rec


def _parse_cdr(orig: dict, row_num: int, page: int | None, m: dict, tz: str | None) -> ParsedRecord:
    errors: list[str] = []
    warnings: list[str] = []

    p1 = normalize_phone(_get(orig, m, "calling_number"), required=True)
    p2 = normalize_phone(_get(orig, m, "called_number"), required=True)
    if not p1.valid and p1.error:
        errors.append(p1.error)
    if not p2.valid and p2.error:
        errors.append(p2.error)

    _, tz_col = normalize_identifier(_get(orig, m, "timezone"))
    ts = normalize_timestamp(_get(orig, m, "event_time"), explicit_timezone=tz_col, configured_timezone=tz)
    if ts.error:
        errors.append(ts.error)
    elif ts.uncertain:
        warnings.append(ts.assumption or "Ambiguous timezone.")

    dur, dur_err = normalize_duration_seconds(_get(orig, m, "duration"))
    if dur_err:
        errors.append(dur_err)

    _, call_type = normalize_identifier(_get(orig, m, "call_type"))
    _, cell_id = normalize_identifier(_get(orig, m, "cell_id"))
    _, imei = normalize_identifier(_get(orig, m, "imei"))
    _, imsi = normalize_identifier(_get(orig, m, "imsi"))
    _, src_id = normalize_identifier(_get(orig, m, "source_record_id"))

    rec = ParsedRecord(
        source_row_number=row_num,
        source_page_number=page,
        source_record_id=src_id,
        validation_status="VALID",
        warning_messages=warnings,
        validation_errors=errors,
        original_timestamp_raw=ts.raw,
        original_timezone_raw=ts.timezone_raw,
        normalized_timestamp_utc=ts.utc_dt,
        timestamp_uncertain=ts.uncertain,
        timezone_assumption=ts.assumption,
        primary_identifier_raw=p1.raw,
        primary_identifier_norm=p1.normalized,
        secondary_identifier_raw=p2.raw,
        secondary_identifier_norm=p2.normalized,
        normalized_payload={
            "duration_seconds": dur,
            "call_type": call_type,
            "cell_id": cell_id,
            "imei": imei,
            "imsi": imsi,
        },
        original_row_data=orig,
    )
    return _finalize(
        rec,
        [p1.normalized, p2.normalized, ts.utc_dt.isoformat() if ts.utc_dt else ts.raw, str(dur), cell_id],
        "CDR",
    )


def _parse_ipdr(orig: dict, row_num: int, page: int | None, m: dict, tz: str | None) -> ParsedRecord:
    errors: list[str] = []
    warnings: list[str] = []

    sub_raw, sub_norm = normalize_identifier(_get(orig, m, "subscriber_id"))
    if not sub_norm:
        errors.append("Missing subscriber identifier.")

    pub_ip = normalize_ip(_get(orig, m, "public_ip"), required=True)
    if not pub_ip.valid and pub_ip.error:
        errors.append(pub_ip.error)

    priv_ip = normalize_ip(_get(orig, m, "private_ip"), required=False)
    if not priv_ip.valid and priv_ip.error:
        errors.append(priv_ip.error)

    dst_ip = normalize_ip(_get(orig, m, "dest_ip"), required=False)
    if not dst_ip.valid and dst_ip.error:
        errors.append(dst_ip.error)

    src_port, sp_err = normalize_port(_get(orig, m, "source_port"))
    if sp_err:
        errors.append(sp_err)
    elif src_port is None:
        warnings.append("Source port missing; CGNAT single-subscriber attribution cannot be assumed.")

    dst_port, dp_err = normalize_port(_get(orig, m, "dest_port"))
    if dp_err:
        errors.append(dp_err)

    _, tz_col = normalize_identifier(_get(orig, m, "timezone"))
    ts = normalize_timestamp(_get(orig, m, "session_start"), explicit_timezone=tz_col, configured_timezone=tz)
    if ts.error:
        errors.append(ts.error)
    elif ts.uncertain:
        warnings.append(ts.assumption or "Ambiguous timezone.")

    dur, dur_err = normalize_duration_seconds(_get(orig, m, "session_duration"))
    if dur_err:
        errors.append(dur_err)

    _, proto = normalize_identifier(_get(orig, m, "protocol"))
    _, src_id = normalize_identifier(_get(orig, m, "source_record_id"))

    rec = ParsedRecord(
        source_row_number=row_num,
        source_page_number=page,
        source_record_id=src_id,
        validation_status="VALID",
        warning_messages=warnings,
        validation_errors=errors,
        original_timestamp_raw=ts.raw,
        original_timezone_raw=ts.timezone_raw,
        normalized_timestamp_utc=ts.utc_dt,
        timestamp_uncertain=ts.uncertain,
        timezone_assumption=ts.assumption,
        primary_identifier_raw=sub_raw,
        primary_identifier_norm=sub_norm,
        ip_address_raw=pub_ip.raw,
        ip_address_norm=pub_ip.canonical,
        source_port=src_port,
        dest_ip_norm=dst_ip.canonical,
        dest_port=dst_port,
        normalized_payload={
            "private_ip": priv_ip.canonical,
            "protocol": proto,
            "session_duration_seconds": dur,
        },
        original_row_data=orig,
    )
    return _finalize(
        rec,
        [sub_norm, pub_ip.canonical, str(src_port), dst_ip.canonical, ts.utc_dt.isoformat() if ts.utc_dt else ts.raw],
        "IPDR",
    )


def _parse_caf(orig: dict, row_num: int, page: int | None, m: dict, tz: str | None) -> ParsedRecord:
    errors: list[str] = []
    warnings: list[str] = []

    name_raw, name_norm = normalize_identifier(_get(orig, m, "subscriber_name"))
    if not name_norm:
        errors.append("Missing subscriber name.")

    phone = normalize_phone(_get(orig, m, "mobile_number"), required=True)
    if not phone.valid and phone.error:
        errors.append(phone.error)

    _, tz_col = normalize_identifier(_get(orig, m, "timezone"))
    act = normalize_timestamp(
        _get(orig, m, "activation_date"), explicit_timezone=tz_col, configured_timezone=tz, required=False
    )
    deact = normalize_timestamp(
        _get(orig, m, "deactivation_date"), explicit_timezone=tz_col, configured_timezone=tz, required=False
    )
    if act.error:
        errors.append(f"Activation date: {act.error}")
    if deact.error:
        errors.append(f"Deactivation date: {deact.error}")
    if act.uncertain or deact.uncertain:
        warnings.append("CAF validity timestamp timezone is ambiguous.")

    _, sub_id = normalize_identifier(_get(orig, m, "subscriber_id"))
    _, addr = normalize_identifier(_get(orig, m, "address"))
    _, provider = normalize_identifier(_get(orig, m, "provider"))
    _, caf_ref = normalize_identifier(_get(orig, m, "caf_ref"))

    rec = ParsedRecord(
        source_row_number=row_num,
        source_page_number=page,
        source_record_id=caf_ref,
        validation_status="VALID",
        warning_messages=warnings,
        validation_errors=errors,
        original_timestamp_raw=act.raw,
        original_timezone_raw=act.timezone_raw,
        normalized_timestamp_utc=act.utc_dt,
        timestamp_uncertain=act.uncertain,
        timezone_assumption=act.assumption,
        primary_identifier_raw=phone.raw,
        primary_identifier_norm=phone.normalized,
        secondary_identifier_raw=name_raw,
        secondary_identifier_norm=name_norm,
        normalized_payload={
            "subscriber_id": sub_id,
            "address": addr,
            "provider": provider,
            "caf_ref": caf_ref,
            "deactivation_utc": deact.utc_dt.isoformat() if deact.utc_dt else None,
            "deactivation_raw": deact.raw,
        },
        original_row_data=orig,
    )
    return _finalize(rec, [phone.normalized, name_norm, caf_ref, act.raw, deact.raw], "CAF")


def _parse_bank(
    orig: dict, row_num: int, page: int | None, m: dict, tz: str | None, curr: str | None
) -> ParsedRecord:
    errors: list[str] = []
    warnings: list[str] = []

    date_raw, date_norm = normalize_identifier(_get(orig, m, "txn_date"))
    _, time_norm = normalize_identifier(_get(orig, m, "txn_time"))
    combined_ts = f"{date_norm} {time_norm}".strip() if (date_norm and time_norm) else date_norm
    _, tz_col = normalize_identifier(_get(orig, m, "timezone"))
    ts = normalize_timestamp(combined_ts, explicit_timezone=tz_col, configured_timezone=tz, required=True)
    if ts.error:
        errors.append(ts.error)
    elif ts.uncertain:
        warnings.append(ts.assumption or "Ambiguous bank statement timezone.")

    curr_val = _get(orig, m, "currency")
    debit = normalize_amount(_get(orig, m, "debit"), currency_value=curr_val, default_currency=curr)
    credit = normalize_amount(_get(orig, m, "credit"), currency_value=curr_val, default_currency=curr)
    bal = normalize_amount(_get(orig, m, "balance"), currency_value=curr_val, default_currency=curr)
    for amt in (debit, credit, bal):
        if not amt.valid and amt.error:
            errors.append(amt.error)
    if debit.decimal_value is None and credit.decimal_value is None:
        errors.append("Bank row must have either a debit or credit amount.")

    chosen_amt = debit if debit.decimal_value is not None else credit
    direction = "DEBIT" if debit.decimal_value is not None else "CREDIT"
    if chosen_amt.warning:
        warnings.append(chosen_amt.warning)

    acc_raw, acc_norm = normalize_identifier(_get(orig, m, "account_id"))
    _, txn_ref = normalize_identifier(_get(orig, m, "txn_ref"))
    _, narration = normalize_identifier(_get(orig, m, "narration"))
    cp_raw, cp_norm = normalize_identifier(_get(orig, m, "counterparty"))
    if not narration:
        errors.append("Missing transaction narration.")
    if not txn_ref:
        warnings.append("Missing transaction reference / UTR.")

    rec = ParsedRecord(
        source_row_number=row_num,
        source_page_number=page,
        source_record_id=txn_ref,
        validation_status="VALID",
        warning_messages=warnings,
        validation_errors=errors,
        original_timestamp_raw=ts.raw or date_raw,
        original_timezone_raw=ts.timezone_raw,
        normalized_timestamp_utc=ts.utc_dt,
        timestamp_uncertain=ts.uncertain,
        timezone_assumption=ts.assumption,
        primary_identifier_raw=acc_raw,
        primary_identifier_norm=acc_norm,
        secondary_identifier_raw=cp_raw,
        secondary_identifier_norm=cp_norm,
        amount_raw=chosen_amt.raw,
        amount_decimal=chosen_amt.decimal_value,
        currency=chosen_amt.currency,
        normalized_payload={
            "direction": direction,
            "debit": str(debit.decimal_value) if debit.decimal_value is not None else None,
            "credit": str(credit.decimal_value) if credit.decimal_value is not None else None,
            "balance": str(bal.decimal_value) if bal.decimal_value is not None else None,
            "narration": narration,
        },
        original_row_data=orig,
    )
    return _finalize(
        rec,
        [
            acc_norm,
            txn_ref,
            direction,
            str(chosen_amt.decimal_value),
            ts.utc_dt.isoformat() if ts.utc_dt else ts.raw,
            narration,
        ],
        "BANK",
    )


def _parse_upi(
    orig: dict, row_num: int, page: int | None, m: dict, tz: str | None, curr: str | None
) -> ParsedRecord:
    errors: list[str] = []
    warnings: list[str] = []

    _, txn_ref = normalize_identifier(_get(orig, m, "txn_ref"))
    if not txn_ref:
        errors.append("Missing UPI transaction reference.")

    payer_raw, payer_norm = normalize_identifier(_get(orig, m, "payer_upi"))
    payee_raw, payee_norm = normalize_identifier(_get(orig, m, "payee_upi"))
    if not payer_norm or not payee_norm:
        errors.append("Missing payer or payee UPI ID.")

    amt = normalize_amount(
        _get(orig, m, "amount"),
        currency_value=_get(orig, m, "currency"),
        default_currency=curr,
        required=True,
    )
    if not amt.valid and amt.error:
        errors.append(amt.error)
    if amt.warning:
        warnings.append(amt.warning)

    _, tz_col = normalize_identifier(_get(orig, m, "timezone"))
    ts = normalize_timestamp(_get(orig, m, "event_time"), explicit_timezone=tz_col, configured_timezone=tz)
    if ts.error:
        errors.append(ts.error)
    elif ts.uncertain:
        warnings.append(ts.assumption or "Ambiguous UPI timestamp timezone.")

    _, tx_status = normalize_identifier(_get(orig, m, "status"))
    _, bank_ref = normalize_identifier(_get(orig, m, "bank_ref"))

    rec = ParsedRecord(
        source_row_number=row_num,
        source_page_number=page,
        source_record_id=txn_ref,
        validation_status="VALID",
        warning_messages=warnings,
        validation_errors=errors,
        original_timestamp_raw=ts.raw,
        original_timezone_raw=ts.timezone_raw,
        normalized_timestamp_utc=ts.utc_dt,
        timestamp_uncertain=ts.uncertain,
        timezone_assumption=ts.assumption,
        primary_identifier_raw=payer_raw,
        primary_identifier_norm=payer_norm.lower() if payer_norm else None,
        secondary_identifier_raw=payee_raw,
        secondary_identifier_norm=payee_norm.lower() if payee_norm else None,
        amount_raw=amt.raw,
        amount_decimal=amt.decimal_value,
        currency=amt.currency,
        normalized_payload={"status": tx_status, "bank_ref": bank_ref},
        original_row_data=orig,
    )
    return _finalize(
        rec,
        [txn_ref, rec.primary_identifier_norm, rec.secondary_identifier_norm, str(amt.decimal_value)],
        "UPI",
    )


def _parse_tower(orig: dict, row_num: int, page: int | None, m: dict, tz: str | None) -> ParsedRecord:
    errors: list[str] = []
    warnings: list[str] = []

    cell_raw, cell_norm = normalize_identifier(_get(orig, m, "cell_id"))
    if not cell_norm:
        errors.append("Missing Cell ID.")

    lat, lat_err = normalize_coordinate(_get(orig, m, "latitude"), is_lat=True)
    lon, lon_err = normalize_coordinate(_get(orig, m, "longitude"), is_lat=False)
    if lat_err:
        errors.append(lat_err)
    elif lat is None:
        errors.append("Missing latitude.")
    if lon_err:
        errors.append(lon_err)
    elif lon is None:
        errors.append("Missing longitude.")

    _, tower_id = normalize_identifier(_get(orig, m, "tower_id"))
    _, sector_id = normalize_identifier(_get(orig, m, "sector_id"))
    _, loc_desc = normalize_identifier(_get(orig, m, "location_description"))
    _, provider = normalize_identifier(_get(orig, m, "provider"))

    rec = ParsedRecord(
        source_row_number=row_num,
        source_page_number=page,
        source_record_id=cell_norm,
        validation_status="VALID",
        warning_messages=warnings,
        validation_errors=errors,
        primary_identifier_raw=cell_raw,
        primary_identifier_norm=cell_norm,
        secondary_identifier_raw=tower_id,
        secondary_identifier_norm=tower_id,
        latitude=lat,
        longitude=lon,
        normalized_payload={
            "sector_id": sector_id,
            "location_description": loc_desc,
            "provider": provider,
        },
        original_row_data=orig,
    )
    return _finalize(rec, [cell_norm, tower_id, str(lat), str(lon)], "TOWER")
