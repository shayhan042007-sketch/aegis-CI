"""Safe, bounded-memory file readers for CSV, XLSX, JSON, and structured PDF."""

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import pdfplumber
from fastapi import HTTPException, status

MAX_ROWS = 100_000
MAX_COLUMNS = 100


@dataclass
class ReadResult:
    headers: list[str]
    rows: list[dict]
    format_name: str
    requires_ocr_review: bool = False
    page_count: int | None = None


def read_evidence_table(file_path: Path, ext: str) -> ReadResult:
    """Read structured evidence from a working copy or read-only vault stream."""
    ext = ext.lower()

    if ext in {".csv", ".tsv"}:
        sep = "\t" if ext == ".tsv" else ","
        try:
            df = pd.read_csv(
                file_path,
                sep=sep,
                dtype=str,
                keep_default_na=False,
                nrows=MAX_ROWS + 1,
                encoding="utf-8-sig",
            )
        except UnicodeDecodeError:
            df = pd.read_csv(
                file_path,
                sep=sep,
                dtype=str,
                keep_default_na=False,
                nrows=MAX_ROWS + 1,
                encoding="latin-1",
            )
        return _df_to_result(df, "CSV" if ext == ".csv" else "TSV")

    if ext == ".xlsx":
        df = pd.read_excel(
            file_path, engine="openpyxl", dtype=str, keep_default_na=False, nrows=MAX_ROWS + 1
        )
        return _df_to_result(df, "XLSX")

    if ext == ".json":
        raw = json.loads(file_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            for key in ("records", "data", "rows", "items"):
                if isinstance(raw.get(key), list):
                    raw = raw[key]
                    break
        if not isinstance(raw, list):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="JSON evidence must contain a list of record objects.",
            )
        if len(raw) > MAX_ROWS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"JSON record count exceeds maximum limit of {MAX_ROWS} rows.",
            )
        df = pd.DataFrame(raw, dtype=str).fillna("")
        return _df_to_result(df, "JSON")

    if ext == ".pdf":
        extracted_rows: list[dict] = []
        headers: list[str] = []
        text_chars = 0
        with pdfplumber.open(file_path) as pdf:
            page_count = len(pdf.pages)
            for page_idx, page in enumerate(pdf.pages, start=1):
                text = page.extract_text() or ""
                text_chars += len(text.strip())
                tables = page.extract_tables() or []
                for table in tables:
                    if not table or len(table) < 2:
                        continue
                    t_headers = [str(h or f"col_{i}").strip() for i, h in enumerate(table[0])]
                    if not headers:
                        headers = t_headers
                    for r in table[1:]:
                        row_dict = {
                            t_headers[i]: str(r[i] or "").strip() if i < len(r) else ""
                            for i in range(len(t_headers))
                        }
                        row_dict["__source_page"] = str(page_idx)
                        extracted_rows.append(row_dict)
                        if len(extracted_rows) > MAX_ROWS:
                            raise HTTPException(
                                status_code=400,
                                detail=f"PDF table rows exceed {MAX_ROWS} limit.",
                            )

        if text_chars < 20 and not extracted_rows:
            return ReadResult(
                headers=[],
                rows=[],
                format_name="PDF_SCANNED",
                requires_ocr_review=True,
                page_count=page_count,
            )
        if not extracted_rows:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="PDF contains text but no extractable structured tables.",
            )
        return ReadResult(
            headers=headers,
            rows=extracted_rows,
            format_name="PDF_STRUCTURED",
            requires_ocr_review=False,
            page_count=page_count,
        )

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"Format '{ext}' is not supported by structured parsers.",
    )


def _df_to_result(df: pd.DataFrame, format_name: str) -> ReadResult:
    if len(df) > MAX_ROWS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File exceeds maximum allowed row limit ({MAX_ROWS}).",
        )
    if len(df.columns) > MAX_COLUMNS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File exceeds maximum allowed column limit ({MAX_COLUMNS}).",
        )
    headers = [str(c).strip() for c in df.columns]
    df.columns = headers
    rows = df.to_dict(orient="records")
    return ReadResult(headers=headers, rows=rows, format_name=format_name)
