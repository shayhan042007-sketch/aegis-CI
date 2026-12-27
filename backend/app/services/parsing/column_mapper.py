"""Configurable column alias matching and ambiguity detection."""

import re
from dataclasses import dataclass

CANONICAL_FIELDS: dict[str, dict] = {
    "CDR": {
        "required": ["calling_number", "called_number", "event_time"],
        "aliases": {
            "calling_number": ["calling_number", "msisdn", "a_party", "caller", "calling_no", "from_number", "a_number"],
            "called_number": ["called_number", "b_party", "callee", "called_no", "destination_number", "to_number", "b_number"],
            "event_time": ["event_time", "call_start", "call_start_time", "start_time", "timestamp", "call_date", "call_time", "date_time"],
            "timezone": ["timezone", "tz", "time_zone"],
            "duration": ["duration", "call_duration", "duration_sec", "dur"],
            "call_type": ["call_type", "type", "service_type"],
            "cell_id": ["cell_id", "tower_id", "cgi", "first_cell_id"],
            "imei": ["imei", "handset_imei"],
            "imsi": ["imsi", "sim_imsi"],
            "source_record_id": ["source_record_id", "record_id", "cdr_id", "seq_no"],
        },
    },
    "IPDR": {
        "required": ["subscriber_id", "public_ip", "session_start"],
        "aliases": {
            "subscriber_id": ["subscriber_id", "msisdn", "user_id", "customer_id"],
            "public_ip": ["public_ip", "nat_ip", "translated_ip", "src_ip", "ip_address"],
            "private_ip": ["private_ip", "internal_ip", "local_ip"],
            "source_port": ["source_port", "src_port", "translated_port", "nat_port"],
            "dest_ip": ["dest_ip", "destination_ip", "dst_ip"],
            "dest_port": ["dest_port", "destination_port", "dst_port"],
            "protocol": ["protocol", "proto"],
            "session_start": ["session_start", "start_time", "event_time", "timestamp"],
            "session_end": ["session_end", "end_time"],
            "session_duration": ["session_duration", "duration", "duration_sec"],
            "timezone": ["timezone", "tz"],
            "source_record_id": ["source_record_id", "session_id", "record_id"],
        },
    },
    "CAF": {
        "required": ["subscriber_name", "mobile_number"],
        "aliases": {
            "subscriber_name": ["subscriber_name", "name", "customer_name", "holder_name"],
            "mobile_number": ["mobile_number", "msisdn", "phone", "phone_number"],
            "subscriber_id": ["subscriber_id", "customer_id", "id_number"],
            "address": ["address", "subscriber_address", "postal_address"],
            "activation_date": ["activation_date", "valid_from", "start_date"],
            "deactivation_date": ["deactivation_date", "valid_to", "end_date"],
            "provider": ["provider", "operator", "tsp"],
            "caf_ref": ["caf_ref", "caf_reference", "caf_no", "reference_number"],
            "timezone": ["timezone", "tz"],
        },
    },
    "BANK": {
        "required": ["txn_date", "narration"],
        "aliases": {
            "account_id": ["account_id", "account_no", "account_number", "acct_no"],
            "txn_date": ["txn_date", "transaction_date", "tran_date", "date", "value_date", "event_time"],
            "txn_time": ["txn_time", "transaction_time", "time"],
            "timezone": ["timezone", "tz"],
            "txn_ref": ["txn_ref", "utr", "transaction_id", "bank_reference", "ref_no", "chq_no"],
            "debit": ["debit", "debit_amount", "withdrawal", "withdrawal_amt", "dr"],
            "credit": ["credit", "credit_amount", "deposit", "deposit_amt", "cr"],
            "balance": ["balance", "closing_balance", "closing_bal", "running_balance"],
            "currency": ["currency", "curr", "ccy"],
            "narration": ["narration", "description", "particulars", "remarks"],
            "counterparty": ["counterparty", "counterparty_account", "upi_id", "beneficiary"],
        },
    },
    "UPI": {
        "required": ["txn_ref", "payer_upi", "payee_upi", "amount", "event_time"],
        "aliases": {
            "txn_ref": ["txn_ref", "transaction_reference", "upi_ref", "utr", "rrn"],
            "payer_upi": ["payer_upi", "payer_vpa", "from_upi", "sender_upi"],
            "payee_upi": ["payee_upi", "payee_vpa", "to_upi", "receiver_upi"],
            "amount": ["amount", "txn_amount", "value"],
            "currency": ["currency", "curr"],
            "status": ["status", "txn_status", "transaction_status"],
            "event_time": ["event_time", "timestamp", "txn_time", "transaction_date"],
            "timezone": ["timezone", "tz"],
            "bank_ref": ["bank_ref", "bank_reference"],
            "source_record_id": ["source_record_id", "record_id"],
        },
    },
    "TOWER": {
        "required": ["cell_id", "latitude", "longitude"],
        "aliases": {
            "cell_id": ["cell_id", "cgi", "ecgi"],
            "tower_id": ["tower_id", "site_id", "bts_id"],
            "latitude": ["latitude", "lat"],
            "longitude": ["longitude", "lon", "lng", "long"],
            "sector_id": ["sector_id", "sector"],
            "location_description": ["location_description", "address", "location", "site_name"],
            "provider": ["provider", "operator", "tsp"],
            "valid_from": ["valid_from", "validity_start", "effective_from"],
            "valid_to": ["valid_to", "validity_end", "effective_to"],
        },
    },
}


def _norm_header(header: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", header.strip().lower()).strip("_")


@dataclass
class MappingPreview:
    parser_type: str
    source_headers: list[str]
    proposed_mapping: dict[str, str]
    ambiguous_fields: dict[str, list[str]]
    missing_required_fields: list[str]
    is_ready: bool


def build_column_mapping_preview(
    parser_type: str,
    source_headers: list[str],
    manual_mapping: dict[str, str] | None = None,
) -> MappingPreview:
    spec = CANONICAL_FIELDS[parser_type]
    aliases: dict[str, list[str]] = spec["aliases"]
    required: list[str] = spec["required"]

    norm_to_orig: dict[str, str] = {_norm_header(h): h for h in source_headers}
    proposed: dict[str, str] = {}
    ambiguous: dict[str, list[str]] = {}

    for canonical, alias_list in aliases.items():
        if manual_mapping and canonical in manual_mapping and manual_mapping[canonical] in source_headers:
            proposed[canonical] = manual_mapping[canonical]
            continue

        matches = []
        for norm_h, orig_h in norm_to_orig.items():
            if norm_h in alias_list:
                matches.append(orig_h)

        if len(matches) == 1:
            proposed[canonical] = matches[0]
        elif len(matches) > 1:
            # Never silently map two ambiguous columns
            ambiguous[canonical] = matches

    missing_req = [f for f in required if f not in proposed]
    is_ready = len(ambiguous) == 0 and len(missing_req) == 0

    return MappingPreview(
        parser_type=parser_type,
        source_headers=source_headers,
        proposed_mapping=proposed,
        ambiguous_fields=ambiguous,
        missing_required_fields=missing_req,
        is_ready=is_ready,
    )


def detect_best_parser_type(
    source_headers: list[str],
    preferred_type: str | None = None,
) -> str:
    """Auto-detect the best matching parser type from actual file headers."""
    best_type = preferred_type if preferred_type in CANONICAL_FIELDS else "CDR"
    best_score = (-1, -1)

    for p_type in CANONICAL_FIELDS:
        prev = build_column_mapping_preview(p_type, source_headers)
        req_count = len(CANONICAL_FIELDS[p_type]["required"])
        matched_req = req_count - len(prev.missing_required_fields)
        score = (
            1 if prev.is_ready else 0,
            matched_req * 10 + len(prev.proposed_mapping),
        )
        if p_type == preferred_type and prev.is_ready:
            return p_type
        if score > best_score:
            best_score = score
            best_type = p_type

    return best_type
