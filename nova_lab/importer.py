"""Bounded, in-memory CSV/XLSX imports and safe spreadsheet downloads."""

import csv
import gc
import hashlib
import re
from contextlib import contextmanager
from dataclasses import dataclass
from io import BytesIO, StringIO
from pathlib import PurePosixPath
from threading import BoundedSemaphore
from time import monotonic
from zipfile import BadZipFile, ZipFile, is_zipfile

import pandas as pd
import xlsxwriter
from defusedxml.common import DefusedXmlException
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from nova_lab.data import REQUIRED
from nova_lab.retail import EXTRA, profile_retail
from nova_lab.runtime import GATE, PROCESS, env_int

FILE_MB = 12
FILE_BYTES = FILE_MB * 1024**2
ROW_LIMIT = 60_000
COLUMN_LIMIT = 24
CELL_LIMIT = 256
INFLATED_LIMIT = 55 * 1024**2
IMPORT_SLOT = BoundedSemaphore(1)
TIME_LIMIT = 35
IMPORT_RSS = env_int("NOVA_IMPORT_RSS_MB", 560, 128, 4096) * 1024**2
FORMULA = re.compile(r"^[\s\ufeff]*[=+@-]")
ALIASES = {
    "mã đơn": "order_id", "ngày": "date", "vùng": "region", "danh mục": "category",
    "số lượng": "units", "giá bán": "price", "giá vốn": "unit_cost", "hàng trả": "returned",
    "chi nhánh": "branch", "phân khúc": "segment", "kênh": "channel",
    "chiết khấu": "discount", "chi phí logistics": "logistics_cost",
}


class ImportIssue(ValueError):
    """A safe message that can be shown to the user."""


@contextmanager
def import_slot():
    if not IMPORT_SLOT.acquire(blocking=False):
        raise ImportIssue("Máy chủ đang xử lý một tệp khác. Hãy thử lại sau.")
    try:
        if GATE.check_memory() >= IMPORT_RSS:
            gc.collect()
            if GATE.check_memory() >= IMPORT_RSS:
                raise ImportIssue("Máy chủ gần giới hạn RAM. Hãy thử lại sau hoặc dùng bản offline.")
        yield monotonic() + TIME_LIMIT
    finally:
        IMPORT_SLOT.release()


def check_deadline(deadline):
    if monotonic() >= deadline:
        raise ImportIssue("Hết thời gian đọc tệp. Hãy thử bộ mẫu hoặc chạy bản offline.")


@dataclass
class Candidate:
    raw: pd.DataFrame
    fingerprint: str
    detected: tuple
    missing: tuple
    unsupported: tuple
    metrics: dict
    types: dict
    affected: tuple


def identify(payload, name):
    if not payload:
        raise ImportIssue("Tệp rỗng. Hãy chọn tệp có dòng tiêu đề và dữ liệu.")
    if len(payload) > FILE_BYTES:
        raise ImportIssue(f"Tệp vượt quá {FILE_MB} MiB.")
    extension = PurePosixPath(name.replace("\\", "/")).suffix.lower()
    if extension not in {".csv", ".xlsx"} or (extension == ".xlsx") != is_zipfile(BytesIO(payload)):
        raise ImportIssue("Định dạng không khớp. Chọn CSV UTF-8 hoặc workbook .xlsx.")
    return extension[1:]


@contextmanager
def workbook(payload, deadline):
    try:
        with ZipFile(BytesIO(payload)) as archive:
            members = archive.infolist()
            names = [part.filename for part in members]
            if (len(members) > 100 or sum(part.file_size for part in members) > INFLATED_LIMIT
                    or len(names) != len(set(names))):
                raise ImportIssue("Workbook có cấu trúc quá lớn hoặc có thành phần trùng.")
            for part in members:
                name = part.filename
                path = PurePosixPath(name)
                if (path.is_absolute() or ".." in path.parts or ":" in name or "\\" in name
                        or part.flag_bits & 1 or any(mark in name.lower() for mark in (
                            "vbaproject", "externallink", "activex", "embeddings", "macrosheets",
                        ))):
                    raise ImportIssue("Workbook chứa macro, liên kết ngoài hoặc thành phần không được hỗ trợ.")
            mime = archive.read("[Content_Types].xml") if "[Content_Types].xml" in names else b""
            if b"spreadsheetml.sheet.main+xml" not in mime or b"macroEnabled" in mime or "xl/workbook.xml" not in names:
                raise ImportIssue("Tệp ZIP không phải workbook XLSX hợp lệ.")
        check_deadline(deadline)
        book = load_workbook(BytesIO(payload), read_only=True, data_only=False, keep_links=False)
        try:
            if len(book.sheetnames) > 12:
                raise ImportIssue("Workbook vượt quá 12 sheet.")
            yield book
        finally:
            book.close()
    except (BadZipFile, KeyError, OSError, ValueError, IndexError, OverflowError, InvalidFileException, NotImplementedError,
            DefusedXmlException, SyntaxError) as exc:
        if isinstance(exc, ImportIssue):
            raise
        raise ImportIssue("Không đọc được workbook. Hãy mở và lưu lại dưới dạng XLSX.") from exc


def sheet_names(payload):
    with import_slot() as deadline, workbook(payload, deadline) as book:
        return tuple(book.sheetnames)


def xlsx_rows(payload, sheet, deadline):
    with workbook(payload, deadline) as book:
        if sheet not in book.sheetnames:
            raise ImportIssue("Hãy chọn sheet chứa giao dịch.")
        page = book[sheet]
        if (page.max_column or 0) > COLUMN_LIMIT or (page.max_row or 0) > ROW_LIMIT + 1:
            raise ImportIssue(f"Sheet vượt quá {ROW_LIMIT:,} dòng hoặc {COLUMN_LIMIT} cột.")
        # An inaccurate dimension may otherwise silently hide valid rows.
        page.reset_dimensions()
        for row in page.rows:
            if any(cell.data_type in {"f", "e"} for cell in row):
                raise ImportIssue("Sheet chứa công thức hoặc lỗi Excel. Hãy dán dưới dạng giá trị rồi lưu lại.")
            yield tuple(cell.value for cell in row)


def csv_rows(payload):
    try:
        # Use the same record parser for structured header and body. Preserve the source cells.
        sample = payload[:4096].decode("utf-8-sig", errors="ignore")
        if "\x00" in sample:
            raise ImportIssue("CSV cần được lưu dưới dạng UTF-8.")
        stream = StringIO(payload.decode("utf-8-sig"), newline="")
        header = stream.readline()
        stream.seek(0)
        delimiter = max((",", ";", "\t"), key=header.count)
        yield from csv.reader(stream, delimiter=delimiter, strict=True)
    except (UnicodeError, csv.Error) as exc:
        raise ImportIssue("CSV không đọc được. Hãy lưu UTF-8 và kiểm tra dấu phân tách.") from exc


def read_candidate(payload, name, sheet=None, mapping=None):
    kind = identify(payload, name)
    with import_slot() as deadline:
        rows = iter(xlsx_rows(payload, sheet, deadline) if kind == "xlsx" else csv_rows(payload))
        raw_header = next(rows, ())
        detected = tuple(str(value).strip() if value is not None else "" for value in raw_header)
        if not detected or len(detected) > COLUMN_LIMIT or any(not item or len(item) > 100 for item in detected):
            raise ImportIssue(f"Dòng đầu cần tiêu đề cho mọi cột, tối đa {COLUMN_LIMIT} cột.")
        names = tuple((mapping or {}).get(name, ALIASES.get(name.casefold(), name.casefold())) for name in detected)
        if len(set(names)) != len(names):
            raise ImportIssue("Tiêu đề trùng sau khi ánh xạ. Hãy giữ một cột cho mỗi trường.")
        available = [index for index, field in enumerate(names) if field in (*REQUIRED, *EXTRA)]
        records = []
        for index, row in enumerate(rows):
            if index % 256 == 0:
                check_deadline(deadline)
            if index % 4096 == 0 and PROCESS.memory_info().rss >= IMPORT_RSS:
                raise ImportIssue("Máy chủ gần giới hạn RAM. Hãy thử bộ mẫu hoặc bản offline.")
            if index >= ROW_LIMIT:
                raise ImportIssue(f"Tệp vượt quá {ROW_LIMIT:,} dòng giao dịch.")
            if not any(item is not None and item != "" for item in row):
                continue
            if (len(row) > len(names) and any(item is not None and item != "" for item in row[len(names):])
                    or (kind == "csv" and len(row) != len(names))):
                raise ImportIssue(f"Dòng {index + 2} không khớp số cột ở tiêu đề.")
            if any(isinstance(item, str) and (len(item) > CELL_LIMIT or "\x00" in item) for item in row):
                raise ImportIssue(f"Dòng {index + 2} chứa ô vượt quá {CELL_LIMIT} ký tự hoặc ký tự không hợp lệ.")
            records.append([row[col] if col < len(row) and row[col] != "" else None for col in available])
        if not records:
            raise ImportIssue("Tệp không có giao dịch bên dưới dòng tiêu đề.")
        selected = [names[index] for index in available]
        frame = pd.DataFrame.from_records(records, columns=selected)
        missing = tuple(field for field in REQUIRED if field not in selected)
        unsupported = tuple(detected[index] for index in range(len(names)) if index not in available)
        metrics, types, affected = ({}, {}, ())
        if not missing:
            metrics, types, mask = profile_retail(frame)
            affected = tuple(frame.index[mask][:500])
        check_deadline(deadline)
        fingerprint = hashlib.sha256(payload).hexdigest()
        fingerprint = hashlib.sha256(f"{fingerprint}:{sheet}:{names!r}".encode()).hexdigest()
        return Candidate(frame, fingerprint, detected, missing, unsupported, metrics, types, affected)


def safe_csv(frame):
    safe = frame.copy()
    for name in safe.select_dtypes(exclude=["number", "datetime", "bool"]):
        safe[name] = safe[name].map(lambda item: "'" + item if isinstance(item, str) and (
            FORMULA.match(item) or item.startswith(("\t", "\r", "\n"))
        ) else item)
    return safe.to_csv(index=False).encode("utf-8-sig")


def xlsx_export(frame):
    with import_slot() as deadline:
        data = BytesIO()
        with xlsxwriter.Workbook(data, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False}) as book:
            page = book.add_worksheet("Transactions")
            header = book.add_format({"bold": True, "font_color": "white", "bg_color": "#103B38"})
            page.write_row(0, 0, list(frame.columns), header)
            page.freeze_panes(1, 0)
            page.autofilter(0, 0, len(frame), len(frame.columns) - 1)
            page.set_column(0, len(frame.columns) - 1, 16)
            for index, row in enumerate(frame.itertuples(index=False, name=None), start=1):
                if index % 512 == 0:
                    check_deadline(deadline)
                page.write_row(index, 0, [
                    None if pd.isna(value) else value.strftime("%Y-%m-%d") if isinstance(value, pd.Timestamp) else value
                    for value in row
                ])
        return data.getvalue()
