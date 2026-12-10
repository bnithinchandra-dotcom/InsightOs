import csv
import json
import os
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime, time
from io import TextIOWrapper
from typing import BinaryIO
from xml.parsers.expat import ExpatError

from defusedxml import ElementTree as SafeElementTree
from defusedxml.common import DefusedXmlException
from openpyxl import load_workbook
from openpyxl.styles.numbers import is_datetime
from openpyxl.utils.exceptions import InvalidFileException
import pyarrow as pa
import pyarrow.parquet as pq
from xml.etree.ElementTree import ParseError

from app.profiling import DatasetProfiler, MISSING


FORMAT_BY_EXTENSION = {
    ".csv": "csv",
    ".tsv": "tsv",
    ".xlsx": "xlsx",
    ".json": "json",
    ".parquet": "parquet",
    ".xml": "xml",
}
LARGE_INTEGER_PARQUET_PROFILE_ROWS = 1_000_000


class ParsingError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class ParserConfigurationError(Exception):
    pass


@dataclass(frozen=True)
class ParseLimits:
    max_rows: int
    max_columns: int
    max_xlsx_uncompressed_bytes: int
    max_xlsx_entries: int
    max_parquet_row_groups: int
    max_xml_file_bytes: int
    max_xml_depth: int
    max_xml_elements: int
    max_json_depth: int
    max_json_decoded_bytes: int
    max_profile_distinct_values: int
    max_profile_numeric_values: int
    max_profile_duplicate_rows: int


@dataclass
class ParseResult:
    detected_format: str
    columns: list[dict]
    row_count: int
    metadata: dict
    profile_result: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "detected_format": self.detected_format,
            "columns": self.columns,
            "row_count": self.row_count,
            "metadata": self.metadata,
        }


@dataclass
class _ColumnStats:
    name: str
    position: int
    observed_types: set[str] = field(default_factory=set)
    missing_values: int = 0
    empty_values: int = 0

    def observe(self, value, type_name: str | None = None) -> None:
        if value is None:
            self.missing_values += 1
            return
        if value == "":
            self.empty_values += 1
        self.observed_types.add(type_name or _json_physical_type(value))

    def as_dict(self) -> dict:
        types = sorted(self.observed_types)
        physical_type = types[0] if len(types) == 1 else ("mixed" if types else "unknown")
        return {
            "name": self.name,
            "position": self.position,
            "physical_type": physical_type,
            "physical_types": types,
            "missing_values": self.missing_values,
            "empty_values": self.empty_values,
        }


def _positive_limit(name: str, default: int) -> int:
    supplied = os.getenv(name)
    try:
        value = int(supplied) if supplied is not None else default
    except ValueError:
        raise ParserConfigurationError(f"{name} must be a positive integer.") from None
    if value <= 0:
        raise ParserConfigurationError(f"{name} must be a positive integer.")
    return value


def get_parse_limits() -> ParseLimits:
    return ParseLimits(
        max_rows=_positive_limit("MAX_DATASET_ROWS", 1_000_000),
        max_columns=_positive_limit("MAX_DATASET_COLUMNS", 10_000),
        max_xlsx_uncompressed_bytes=_positive_limit(
            "MAX_XLSX_UNCOMPRESSED_MB", 512
        )
        * 1024
        * 1024,
        max_xlsx_entries=_positive_limit("MAX_XLSX_ENTRIES", 100_000),
        max_parquet_row_groups=_positive_limit("MAX_PARQUET_ROW_GROUPS", 100_000),
        max_xml_file_bytes=_positive_limit("MAX_XML_SIZE_MB", 50) * 1024 * 1024,
        max_xml_depth=_positive_limit("MAX_XML_DEPTH", 64),
        max_xml_elements=_positive_limit("MAX_XML_ELEMENTS", 100_000),
        max_json_depth=_positive_limit("MAX_JSON_DEPTH", 64),
        max_json_decoded_bytes=(
            _positive_limit("MAX_JSON_ESTIMATED_DECODED_MB", 256)
            * 1024
            * 1024
        ),
        max_profile_distinct_values=_positive_limit(
            "MAX_PROFILE_DISTINCT_VALUES", 100_000
        ),
        max_profile_numeric_values=_positive_limit(
            "MAX_PROFILE_NUMERIC_VALUES", 250_000
        ),
        max_profile_duplicate_rows=_positive_limit(
            "MAX_PROFILE_DUPLICATE_ROWS", 250_000
        ),
    )


def _profile_for_format(detected_format: str, limits: ParseLimits) -> DatasetProfiler:
    return DatasetProfiler(
        detected_format,
        limits.max_profile_distinct_values,
        limits.max_profile_numeric_values,
        limits.max_profile_duplicate_rows,
    )


def _fail(code: str, message: str) -> None:
    raise ParsingError(code, message)


def _check_size(file_size: int) -> None:
    if file_size == 0:
        _fail("empty_file", "The uploaded file is empty.")


def _json_physical_type(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, dict):
        return "object"
    if isinstance(value, list):
        return "array"
    return "unknown"


def _merge_json_type(stats: _ColumnStats, value) -> None:
    stats.observed_types.add(_json_physical_type(value))


def _read_json(
    stream: BinaryIO,
    file_size: int,
    limits: ParseLimits,
) -> ParseResult:
    max_source_bytes = limits.max_json_decoded_bytes // 64
    if max_source_bytes <= 0:
        raise ParserConfigurationError(
            "MAX_JSON_ESTIMATED_DECODED_MB is too small for JSON parsing."
        )
    if file_size > max_source_bytes:
        _fail(
            "resource_limit",
            "The JSON document exceeds the configured decoded-memory estimate.",
        )
    try:
        stream.seek(0)
        encoded = stream.read(max_source_bytes + 1)
        if len(encoded) > max_source_bytes:
            _fail(
                "resource_limit",
                "The JSON document exceeds the configured decoded-memory estimate.",
            )
        _check_json_source_depth(encoded, limits.max_json_depth)
        text = encoded.decode("utf-8-sig")
        del encoded
        if not text.strip():
            _fail("empty_file", "The uploaded JSON file is empty.")

        def object_without_duplicate_keys(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    _fail(
                        "malformed_json",
                        "The JSON document contains a duplicate object key.",
                    )
                result[key] = value
            return result

        document = json.loads(
            text,
            object_pairs_hook=object_without_duplicate_keys,
            parse_constant=lambda _value: _fail(
                "malformed_json",
                "The JSON document contains a non-standard numeric value.",
            ),
        )
        del text
    except ParsingError:
        raise
    except UnicodeDecodeError:
        _fail("malformed_json", "The JSON file must use UTF-8 encoding.")
    except (json.JSONDecodeError, RecursionError):
        _fail("malformed_json", "The JSON document is malformed.")

    _check_json_depth(document, limits.max_json_depth)
    container_path = "$"
    if isinstance(document, list):
        records = document
    elif isinstance(document, dict):
        array_fields = [
            (key, value)
            for key, value in document.items()
            if isinstance(value, list)
            and all(isinstance(item, dict) for item in value)
        ]
        if array_fields:
            if len(document) != 1 or len(array_fields) != 1:
                _fail(
                    "unsupported_json_structure",
                    "A JSON wrapper must contain only one array of record objects; "
                    "sibling fields or arrays are not supported.",
                )
            key, records = array_fields[0]
            container_path = f"$.{key}"
        elif all(not isinstance(value, (dict, list)) for value in document.values()):
            records = [document]
        else:
            _fail(
                "unsupported_json_structure",
                "JSON records must be an array of objects, a single flat object, "
                "or an object containing one array of objects.",
            )
    else:
        _fail(
            "unsupported_json_structure",
            "JSON records must be objects in an array or a flat object.",
        )

    if not records:
        _fail("empty_records", "The JSON document contains no records.")
    if len(records) > limits.max_rows:
        _fail("resource_limit", "The JSON document exceeds the configured row limit.")
    if any(not isinstance(record, dict) for record in records):
        _fail(
            "unsupported_json_structure",
            "Every JSON record must be an object; mixed record types are unsupported.",
        )

    ordered_names = []
    stats_by_name = {}
    for record in records:
        for name in record:
            if name not in stats_by_name:
                ordered_names.append(name)
                stats_by_name[name] = _ColumnStats(
                    name=name,
                    position=len(ordered_names) - 1,
                )

    if len(ordered_names) > limits.max_columns:
        _fail("resource_limit", "The JSON document exceeds the configured column limit.")
    if not ordered_names:
        _fail("empty_records", "The JSON records contain no columns.")

    for record in records:
        for name in ordered_names:
            stats = stats_by_name[name]
            if name not in record:
                stats.missing_values += 1
            else:
                value = record[name]
                if value == "":
                    stats.empty_values += 1
                _merge_json_type(stats, value)

    columns = [stats_by_name[name].as_dict() for name in ordered_names]
    profiler = _profile_for_format("json", limits)
    profile_table = profiler.add_table(None, columns)
    for record in records:
        profile_table.observe(
            [record[name] if name in record else MISSING for name in ordered_names]
        )
    return ParseResult(
        detected_format="json",
        columns=columns,
        row_count=len(records),
        metadata={
            "record_path": container_path,
            "record_shape": "object",
            "nested_values": "retained as object or array values",
        },
        profile_result=profiler.as_dict(),
    )


def _check_json_depth(document, max_depth: int) -> None:
    pending = [(document, 1)]
    while pending:
        value, depth = pending.pop()
        if depth > max_depth:
            _fail("resource_limit", "The JSON document exceeds the configured nesting limit.")
        if isinstance(value, dict):
            pending.extend((child, depth + 1) for child in value.values())
        elif isinstance(value, list):
            pending.extend((child, depth + 1) for child in value)


def _check_json_source_depth(encoded: bytes, max_depth: int) -> None:
    depth = 0
    in_string = False
    escaped = False
    for token in encoded:
        if in_string:
            if escaped:
                escaped = False
            elif token == ord("\\"):
                escaped = True
            elif token == ord('"'):
                in_string = False
            continue
        if token == ord('"'):
            in_string = True
        elif token in (ord("{"), ord("[")):
            depth += 1
            if depth > max_depth:
                _fail(
                    "resource_limit",
                    "The JSON document exceeds the configured nesting limit.",
                )
        elif token in (ord("}"), ord("]")):
            depth -= 1


def _read_non_whitespace_prefix(stream: BinaryIO) -> bytes:
    position = stream.tell()
    try:
        first_chunk = True
        while True:
            chunk = stream.read(4096)
            if not chunk:
                return b""
            if first_chunk:
                chunk = chunk.lstrip(b"\xef\xbb\xbf")
                first_chunk = False
            chunk = chunk.lstrip(b" \t\r\n")
            if chunk:
                return chunk[:4096]
    finally:
        stream.seek(position)


def iter_delimited_rows(reader, width: int):
    """Ignore trailing blank lines while rejecting blank lines inside data."""
    first_blank = None
    for row in reader:
        if not row:
            if first_blank is None:
                first_blank = reader.line_num
            continue
        if first_blank is not None:
            _fail(
                "malformed_delimited_text",
                f"Record {first_blank} has 0 fields; the header has {width}.",
            )
        if len(row) != width:
            _fail(
                "malformed_delimited_text",
                f"Record {reader.line_num} has {len(row)} fields; the header has {width}.",
            )
        yield row


def _read_delimited(
    filename: str,
    stream: BinaryIO,
    file_size: int,
    limits: ParseLimits,
) -> ParseResult:
    delimiter = "\t" if filename.lower().endswith(".tsv") else ","
    sample = _read_non_whitespace_prefix(stream)
    likely_json = sample.startswith(b'{"') or sample.startswith(b"[{")
    if sample.startswith((b"{", b"[")) and not likely_json:
        try:
            json_value, _ = json.JSONDecoder().raw_decode(sample.decode("utf-8"))
            likely_json = isinstance(json_value, (dict, list))
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
            pass
    if sample.startswith((b"PK\x03\x04", b"PAR1", b"<?xml", b"<!DOCTYPE")) or likely_json:
        _fail(
            "content_mismatch",
            "The file content does not match the declared delimited-text format.",
        )
    if sample.startswith(b"<"):
        try:
            _feed_xml_parser(stream, _XmlDocumentValidator(limits), limits)
        except ParsingError as error:
            if error.code != "malformed_xml":
                raise
        else:
            _fail(
                "content_mismatch",
                "The file contains a well-formed XML document, not delimited text.",
            )
        finally:
            stream.seek(0)
    if b"\x00" in sample:
        _fail("content_mismatch", "The delimited-text file contains binary data.")

    text_stream = TextIOWrapper(stream, encoding="utf-8-sig", errors="strict", newline="")
    try:
        reader = csv.reader(text_stream, delimiter=delimiter, strict=True)
        try:
            headers = next(reader)
        except StopIteration:
            _fail("empty_file", "The uploaded delimited-text file is empty.")
        if not headers:
            _fail("malformed_delimited_text", "The file does not contain a header row.")
        if len(headers) > limits.max_columns:
            _fail(
                "resource_limit",
                "The delimited-text file exceeds the configured column limit.",
            )

        stats = [
            _ColumnStats(name=name, position=index)
            for index, name in enumerate(headers)
        ]
        profiler = _profile_for_format(
            "tsv" if delimiter == "\t" else "csv",
            limits,
        )
        profile_table = profiler.add_table(None, [column.as_dict() for column in stats])
        row_count = 0
        for row in iter_delimited_rows(reader, len(headers)):
            row_count += 1
            if row_count > limits.max_rows:
                _fail(
                    "resource_limit",
                    "The delimited-text file exceeds the configured row limit.",
                )
            for column, value in zip(stats, row):
                column.observe(value, "string")
            profile_table.observe(row)
        profile_table.set_column_descriptors(
            [column.as_dict() for column in stats]
        )
    except ParsingError:
        raise
    except UnicodeDecodeError:
        _fail("malformed_delimited_text", "The file must use UTF-8 encoding.")
    except csv.Error:
        _fail("malformed_delimited_text", "The delimited-text file is malformed.")
    finally:
        try:
            text_stream.detach()
        except ValueError:
            pass

    return ParseResult(
        detected_format="tsv" if delimiter == "\t" else "csv",
        columns=[column.as_dict() for column in stats],
        row_count=row_count,
        metadata={
            "delimiter": "tab" if delimiter == "\t" else "comma",
            "encoding": "utf-8-sig",
            "header_row": 1,
            "header_policy": "first record; names and duplicate names preserved",
            "row_width_policy": "every data record must match the header width",
        },
        profile_result=profiler.as_dict(),
    )


def _excel_type(cell) -> str:
    if cell.data_type == "f":
        return "formula"
    if cell.data_type == "e":
        return "error"
    value = cell.value
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, datetime):
        if value.time() == time.min and is_datetime(cell.number_format) == "date":
            return "date"
        return "datetime"
    if isinstance(value, date):
        return "date"
    if isinstance(value, time):
        return "time"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    return "string"


def _read_xlsx(stream: BinaryIO, file_size: int, limits: ParseLimits) -> ParseResult:
    stream.seek(0)
    try:
        with zipfile.ZipFile(stream) as archive:
            entries = archive.infolist()
            if (
                len(entries) > limits.max_xlsx_entries
                or sum(item.file_size for item in entries)
                > limits.max_xlsx_uncompressed_bytes
            ):
                _fail(
                    "resource_limit",
                    "The XLSX archive exceeds the configured expanded-size limit.",
                )
            names = {item.filename for item in entries}
            if "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
                _fail("content_mismatch", "The file is not a valid XLSX workbook.")
    except ParsingError:
        raise
    except (zipfile.BadZipFile, OSError, ValueError):
        _fail("corrupt_xlsx", "The XLSX workbook is corrupt or malformed.")

    stream.seek(0)
    try:
        workbook = load_workbook(
            stream,
            read_only=True,
            data_only=False,
            keep_links=False,
        )
    except (InvalidFileException, KeyError, OSError, ValueError, zipfile.BadZipFile):
        _fail("corrupt_xlsx", "The XLSX workbook is corrupt or malformed.")

    row_count_total = 0
    all_columns = []
    sheet_metadata = []
    found_data = False
    profiler = _profile_for_format("xlsx", limits)
    formula_cells_seen = False
    try:
        for worksheet in workbook.worksheets:
            iterator = worksheet.iter_rows()
            first_row = next(iterator, None)
            if first_row is None or not any(cell.value is not None for cell in first_row):
                sheet_metadata.append(
                    {"name": worksheet.title, "row_count": 0, "columns": []}
                )
                profiler.add_table(worksheet.title, [])
                continue

            found_data = True
            headers = ["" if cell.value is None else str(cell.value) for cell in first_row]
            if len(headers) > limits.max_columns:
                _fail("resource_limit", "An XLSX worksheet exceeds the configured column limit.")
            stats = [
                _ColumnStats(name=name, position=index)
                for index, name in enumerate(headers)
            ]
            profile_table = profiler.add_table(
                worksheet.title,
                [column.as_dict() for column in stats],
            )
            sheet_rows = 0
            for row in iterator:
                if len(row) != len(headers):
                    _fail("corrupt_xlsx", "An XLSX worksheet has inconsistent row widths.")
                sheet_rows += 1
                row_count_total += 1
                if row_count_total > limits.max_rows:
                    _fail("resource_limit", "The XLSX workbook exceeds the configured row limit.")
                for column, cell in zip(stats, row):
                    column.observe(cell.value, _excel_type(cell))
                    formula_cells_seen = formula_cells_seen or cell.data_type == "f"
                profile_table.observe([cell.value for cell in row])
            profile_table.set_column_descriptors(
                [column.as_dict() for column in stats]
            )
            sheet_columns = [column.as_dict() for column in stats]
            if len(all_columns) + len(sheet_columns) > limits.max_columns:
                _fail(
                    "resource_limit",
                    "The XLSX workbook exceeds the configured total column limit.",
                )
            all_columns.extend(
                {
                    **column,
                    "table": worksheet.title,
                }
                for column in sheet_columns
            )
            sheet_metadata.append(
                {
                    "name": worksheet.title,
                    "row_count": sheet_rows,
                    "columns": sheet_columns,
                }
            )
    except ParsingError:
        raise
    except (KeyError, OSError, ValueError, zipfile.BadZipFile):
        _fail("corrupt_xlsx", "An XLSX worksheet is corrupt or malformed.")
    finally:
        workbook.close()

    if not found_data:
        _fail("empty_records", "The XLSX workbook contains no non-empty worksheets.")
    if formula_cells_seen:
        profiler.budget.warning(
            "XLSX formula cells are profiled as their stored formula text; formulas are not evaluated.",
            "Calculated formula results are unavailable because formula evaluation is not performed.",
        )
    return ParseResult(
        detected_format="xlsx",
        columns=all_columns,
        row_count=row_count_total,
        metadata={
            "worksheets": sheet_metadata,
            "header_policy": "first non-empty row in each worksheet",
            "formula_policy": "formula cells are reported; formulas are not evaluated",
            "archive_size_bytes": file_size,
        },
        profile_result=profiler.as_dict(),
    )


def _read_parquet(
    stream: BinaryIO, file_size: int, limits: ParseLimits, *, compact_profile_allowed: bool
) -> ParseResult:
    stream.seek(0)
    if stream.read(4) != b"PAR1":
        _fail("content_mismatch", "The file does not have a Parquet header.")
    stream.seek(max(0, file_size - 4))
    if stream.read(4) != b"PAR1":
        _fail("corrupt_parquet", "The Parquet file footer is missing or corrupt.")
    stream.seek(0)
    try:
        parquet_file = pq.ParquetFile(stream)
        schema = parquet_file.schema_arrow
        if len(schema) > limits.max_columns:
            _fail("resource_limit", "The Parquet file exceeds the configured column limit.")
        metadata = parquet_file.metadata
        if metadata.num_row_groups > limits.max_parquet_row_groups:
            _fail("resource_limit", "The Parquet file exceeds the configured row-group limit.")
        if metadata.num_rows > limits.max_rows:
            _fail("resource_limit", "The Parquet file exceeds the configured row limit.")
        row_count = 0
        profiler = _profile_for_format("parquet", limits)
        profile_columns = [
            {
                "name": field.name,
                "position": index,
                "physical_types": [str(field.type)],
            }
            for index, field in enumerate(schema)
        ]
        profile_table = profiler.add_table(None, profile_columns)
        compact_profile = (
            compact_profile_allowed
            and metadata.num_rows > LARGE_INTEGER_PARQUET_PROFILE_ROWS
            and all(pa.types.is_integer(field.type) and field.type.bit_width <= 32 for field in schema)
        )
        for batch in parquet_file.iter_batches(batch_size=8192):
            row_count += batch.num_rows
            if row_count > limits.max_rows:
                _fail("resource_limit", "The Parquet file exceeds the configured row limit.")
            if compact_profile:
                profile_table.observe_large_integer_batch(batch)
                continue
            batch_columns = batch.columns
            for row_index in range(batch.num_rows):
                profile_table.observe(
                    [column[row_index].as_py() for column in batch_columns]
                )
        if row_count != metadata.num_rows:
            _fail("corrupt_parquet", "The Parquet row count does not match its metadata.")
    except ParsingError:
        raise
    except (pa.ArrowException, OSError, ValueError, EOFError):
        _fail("corrupt_parquet", "The Parquet file is corrupt or malformed.")

    columns = [
        {
            "name": field.name,
            "position": index,
            "physical_type": str(field.type),
            "physical_types": [str(field.type)],
            "missing_values": None,
            "empty_values": None,
        }
        for index, field in enumerate(schema)
    ]
    return ParseResult(
        detected_format="parquet",
        columns=columns,
        row_count=row_count,
        metadata={
            "row_groups": metadata.num_row_groups,
            "created_by": metadata.created_by,
            "schema": str(schema),
            "rows_scanned": row_count,
            **({"profile_method": "integer_batches"} if compact_profile else {}),
        },
        profile_result=profiler.as_dict(),
    )


def _xml_name(name: str) -> str:
    return name


@dataclass(frozen=True)
class _XmlStructure:
    parent_path: tuple[str, ...]
    record_tag: str
    record_count: int
    container_attributes: list[dict]
    element_count: int
    source_size_bytes: int


@dataclass
class _XmlScanFrame:
    tag: str
    attributes: dict[str, str]
    child_counts: dict[str, int] = field(default_factory=dict)
    child_count: int = 0
    text_nonwhite: bool = False
    post_child_text_nonwhite: bool = False
    last_child_ended: bool = False


@dataclass
class _XmlNode:
    tag: str
    attrib: dict[str, str]
    text: str = ""
    tail: str = ""
    children: list["_XmlNode"] = field(default_factory=list)

    def __iter__(self):
        return iter(self.children)


@dataclass
class _XmlBuildFrame:
    tag: str
    node: _XmlNode | None
    is_record: bool = False
    last_child_ended: bool = False


class _XmlScanner:
    def __init__(self, limits: ParseLimits):
        self.limits = limits
        self.stack: list[_XmlScanFrame] = []
        self.element_count = 0
        self.candidates: list[_XmlStructure] = []

    def start(self, tag, attributes):
        depth = len(self.stack) + 1
        if depth > self.limits.max_xml_depth:
            _fail("resource_limit", "The XML document exceeds the configured nesting limit.")
        if self.element_count >= self.limits.max_xml_elements:
            _fail("resource_limit", "The XML document exceeds the configured element limit.")
        if self.stack:
            parent = self.stack[-1]
            parent.child_count += 1
            parent.child_counts[tag] = parent.child_counts.get(tag, 0) + 1
            if parent.child_counts[tag] > self.limits.max_rows:
                _fail("resource_limit", "The XML document exceeds the configured row limit.")
            parent.last_child_ended = False
        self.element_count += 1
        self.stack.append(_XmlScanFrame(tag, dict(attributes)))
        return None

    def data(self, data):
        if not self.stack or not data.strip():
            return
        frame = self.stack[-1]
        if frame.last_child_ended:
            frame.post_child_text_nonwhite = True
        else:
            frame.text_nonwhite = True

    def end(self, _tag):
        frame = self.stack.pop()
        repeated_tags = [
            tag for tag, count in frame.child_counts.items() if count > 1
        ]
        if repeated_tags:
            parent_path = tuple(item.tag for item in self.stack) + (frame.tag,)
            attributes = [
                {
                    "element": _xml_name(item.tag),
                    "attributes": dict(item.attributes),
                }
                for item in (*self.stack, frame)
            ]
            for record_tag in repeated_tags:
                record_count = frame.child_counts[record_tag]
                if frame.child_count != record_count:
                    _fail(
                        "ambiguous_xml_records",
                        "The record container has unrelated sibling elements; record selection is ambiguous.",
                    )
                if frame.text_nonwhite or frame.post_child_text_nonwhite:
                    _fail(
                        "unsupported_xml_structure",
                        "Non-record text outside the selected record group is unsupported.",
                    )
                for ancestor in self.stack:
                    if ancestor.child_count != 1:
                        _fail(
                            "ambiguous_xml_records",
                            "The record group is mixed with unrelated XML structure.",
                        )
                    if ancestor.text_nonwhite or ancestor.post_child_text_nonwhite:
                        _fail(
                            "unsupported_xml_structure",
                            "Non-record text outside the selected record group is unsupported.",
                        )
                self.candidates.append(
                    _XmlStructure(
                        parent_path,
                        record_tag,
                        record_count,
                        attributes,
                        self.element_count,
                        0,
                    )
                )
        if self.stack:
            self.stack[-1].last_child_ended = True
        return None

    def close(self):
        return None


class _XmlDocumentValidator:
    def __init__(self, limits: ParseLimits):
        self.limits = limits
        self.depth = 0
        self.element_count = 0

    def start(self, _tag, _attributes):
        self.depth += 1
        self.element_count += 1
        if self.depth > self.limits.max_xml_depth:
            _fail("resource_limit", "The XML document exceeds the configured nesting limit.")
        if self.element_count > self.limits.max_xml_elements:
            _fail("resource_limit", "The XML document exceeds the configured element limit.")
        return None

    def end(self, _tag):
        self.depth -= 1
        return None

    def data(self, _data):
        return None

    def close(self):
        return None


class _XmlRecordBuilder:
    def __init__(self, limits: ParseLimits, structure: _XmlStructure):
        self.limits = limits
        self.structure = structure
        self.stack: list[_XmlBuildFrame] = []
        self.path: list[str] = []
        self.element_count = 0
        self.record_count = 0
        self.records: list[dict[str, str]] = []

    def start(self, tag, attributes):
        depth = len(self.stack) + 1
        if depth > self.limits.max_xml_depth:
            _fail("resource_limit", "The XML document exceeds the configured nesting limit.")
        if self.element_count >= self.limits.max_xml_elements:
            _fail("resource_limit", "The XML document exceeds the configured element limit.")
        self.element_count += 1

        parent_node = self.stack[-1].node if self.stack else None
        if self.stack:
            self.stack[-1].last_child_ended = False
        is_record = (
            parent_node is None
            and tuple(self.path) == self.structure.parent_path
            and tag == self.structure.record_tag
        )
        node = None
        if parent_node is not None or is_record:
            node = _XmlNode(tag, dict(attributes))
            if parent_node is not None:
                parent_node.children.append(node)
        self.path.append(tag)
        self.stack.append(_XmlBuildFrame(tag, node, is_record))
        return None

    def data(self, data):
        if not self.stack:
            return
        frame = self.stack[-1]
        if frame.node is None:
            return
        if frame.last_child_ended and frame.node.children:
            frame.node.children[-1].tail += data
        else:
            frame.node.text += data

    def end(self, _tag):
        frame = self.stack.pop()
        self.path.pop()
        if frame.is_record:
            values = _flatten_xml_record(frame.node, self.limits.max_columns)
            if len(values) > self.limits.max_columns:
                _fail("resource_limit", "The XML document exceeds the configured column limit.")
            self.record_count += 1
            if self.record_count > self.limits.max_rows:
                _fail("resource_limit", "The XML document exceeds the configured row limit.")
            self.records.append(values)
        if self.stack:
            self.stack[-1].last_child_ended = True
        return None

    def close(self):
        return None

    def take_records(self) -> list[dict[str, str]]:
        records, self.records = self.records, []
        return records


def _feed_xml_parser(
    stream: BinaryIO,
    target,
    limits: ParseLimits,
) -> int:
    stream.seek(0)
    parser = SafeElementTree.DefusedXMLParser(
        target=target,
        forbid_dtd=True,
        forbid_entities=True,
        forbid_external=True,
    )
    source_size_bytes = 0
    try:
        while chunk := stream.read(64 * 1024):
            if not isinstance(chunk, bytes):
                _fail("malformed_xml", "The XML source must be a binary stream.")
            source_size_bytes += len(chunk)
            if source_size_bytes > limits.max_xml_file_bytes:
                _fail("resource_limit", "The XML document exceeds the configured file-size limit.")
            parser.feed(chunk)
        parser.close()
    except ParsingError:
        raise
    except (
        DefusedXmlException,
        ExpatError,
        ParseError,
        OSError,
        ValueError,
        TypeError,
    ):
        _fail(
            "malformed_xml",
            "The XML document is malformed or contains forbidden declarations.",
        )
    return source_size_bytes


def _scan_xml(stream: BinaryIO, limits: ParseLimits) -> _XmlStructure:
    scanner = _XmlScanner(limits)
    source_size_bytes = _feed_xml_parser(stream, scanner, limits)
    if len(scanner.candidates) != 1:
        if not scanner.candidates:
            _fail(
                "unsupported_xml_structure",
                "No repeated sibling elements were found to serve as tabular records.",
            )
        _fail(
            "ambiguous_xml_records",
            "Multiple repeated XML element groups could represent records.",
        )
    structure = scanner.candidates[0]
    if structure.record_count > limits.max_rows:
        _fail("resource_limit", "The XML document exceeds the configured row limit.")
    return _XmlStructure(
        structure.parent_path,
        structure.record_tag,
        structure.record_count,
        structure.container_attributes,
        scanner.element_count,
        source_size_bytes,
    )


def _stream_xml_records(
    stream: BinaryIO,
    limits: ParseLimits,
    structure: _XmlStructure,
):
    builder = _XmlRecordBuilder(limits, structure)
    source_size_bytes = 0
    stream.seek(0)
    parser = SafeElementTree.DefusedXMLParser(
        target=builder,
        forbid_dtd=True,
        forbid_entities=True,
        forbid_external=True,
    )
    try:
        while chunk := stream.read(64 * 1024):
            if not isinstance(chunk, bytes):
                _fail("malformed_xml", "The XML source must be a binary stream.")
            source_size_bytes += len(chunk)
            if source_size_bytes > limits.max_xml_file_bytes:
                _fail("resource_limit", "The XML document exceeds the configured file-size limit.")
            parser.feed(chunk)
            yield from builder.take_records()
        parser.close()
        yield from builder.take_records()
    except ParsingError:
        raise
    except (
        DefusedXmlException,
        ExpatError,
        ParseError,
        OSError,
        ValueError,
        TypeError,
    ):
        _fail(
            "malformed_xml",
            "The XML document is malformed or contains forbidden declarations.",
        )
    if (
        source_size_bytes != structure.source_size_bytes
        or builder.element_count != structure.element_count
        or builder.record_count != structure.record_count
    ):
        _fail("malformed_xml", "The XML source changed while it was being parsed.")


def _iter_xml_records(
    stream: BinaryIO,
    limits: ParseLimits,
    expected_record_path: str | None = None,
    expected_record_tag: str | None = None,
):
    structure = _scan_xml(stream, limits)
    record_path = "/" + "/".join(
        (*structure.parent_path, _xml_name(structure.record_tag))
    )
    if (
        expected_record_path is not None
        and (
            expected_record_path != record_path
            or expected_record_tag != _xml_name(structure.record_tag)
        )
    ):
        _fail(
            "source_metadata_mismatch",
            "The XML record selection no longer matches its validated parsing metadata.",
        )
    yield from _stream_xml_records(stream, limits, structure)


def _flatten_xml_record(
    record,
    max_columns: int | None = None,
) -> dict[str, str]:
    fields = {}

    def add(name: str, value: str) -> None:
        if name in fields:
            _fail(
                "unsupported_xml_structure",
                "A record contains repeated nested fields that cannot be represented "
                "as a single flat row.",
            )
        if max_columns is not None and len(fields) >= max_columns:
            _fail("resource_limit", "The XML document exceeds the configured column limit.")
        fields[name] = value

    def visit(element, prefix: str) -> None:
        for attribute, value in element.attrib.items():
            add(f"{prefix}/@{_xml_name(attribute)}", value)
        children = list(element)
        if not children:
            add(prefix, element.text or "")
            return

        if element.text and element.text.strip():
            _fail(
                "unsupported_xml_structure",
                "Mixed XML text and child elements cannot be represented as a flat row.",
            )
        for child in children:
            if child.tail and child.tail.strip():
                _fail(
                    "unsupported_xml_structure",
                    "Mixed XML text and child elements cannot be represented as a flat row.",
                )
            visit(child, f"{prefix}/{_xml_name(child.tag)}")

    for attribute, value in record.attrib.items():
        add(f"@{_xml_name(attribute)}", value)
    children = list(record)
    if record.text and record.text.strip():
        if children:
            _fail(
                "unsupported_xml_structure",
                "Mixed XML text and child elements cannot be represented as a flat row.",
            )
        add("#text", record.text)
    for child in children:
        if child.tail and child.tail.strip():
            _fail(
                "unsupported_xml_structure",
                "Mixed XML text and child elements cannot be represented as a flat row.",
            )
        visit(child, _xml_name(child.tag))
    return fields


def _read_xml(stream: BinaryIO, file_size: int, limits: ParseLimits) -> ParseResult:
    if file_size > limits.max_xml_file_bytes:
        _fail("resource_limit", "The XML document exceeds the configured file-size limit.")
    structure = _scan_xml(stream, limits)
    ordered_names = []
    stats_by_name = {}
    present_counts: dict[str, int] = {}
    for values in _stream_xml_records(stream, limits, structure):
        for name in values:
            if name not in stats_by_name:
                if len(ordered_names) >= limits.max_columns:
                    _fail("resource_limit", "The XML document exceeds the configured column limit.")
                ordered_names.append(name)
                stats_by_name[name] = _ColumnStats(name=name, position=len(ordered_names) - 1)
                present_counts[name] = 0
            stats_by_name[name].observe(values[name], "string")
            present_counts[name] += 1
    if not ordered_names:
        _fail(
            "unsupported_xml_structure",
            "The repeated XML records contain no attributes or values to form columns.",
        )
    for name in ordered_names:
        stats_by_name[name].missing_values = structure.record_count - present_counts[name]

    columns = [stats_by_name[name].as_dict() for name in ordered_names]
    profiler = _profile_for_format("xml", limits)
    profile_table = profiler.add_table(None, columns)
    for values in _stream_xml_records(stream, limits, structure):
        profile_table.observe(
            [values[name] if name in values else MISSING for name in ordered_names]
        )
    return ParseResult(
        detected_format="xml",
        columns=columns,
        row_count=structure.record_count,
        metadata={
            "record_element": _xml_name(structure.record_tag),
            "record_path": "/" + "/".join(
                (*structure.parent_path, _xml_name(structure.record_tag))
            ),
            "container_attributes": structure.container_attributes,
            "namespace_representation": "expanded Clark notation {uri}local",
            "nested_representation": "nested leaf paths use /; attributes use /@name",
            "missing_values": "reported separately from empty element values",
            "elements_scanned": structure.element_count,
            "source_size_bytes": structure.source_size_bytes,
        },
        profile_result=profiler.as_dict(),
    )


def parse_dataset_file(
    filename: str, stream: BinaryIO, file_size: int, *, compact_parquet_profile: bool = True
) -> ParseResult:
    extension = os.path.splitext(filename)[1].lower()
    detected_format = FORMAT_BY_EXTENSION.get(extension)
    if detected_format is None:
        _fail("unsupported_format", "This file format is not supported for parsing.")
    _check_size(file_size)
    limits = get_parse_limits()
    try:
        if detected_format in {"csv", "tsv"}:
            return _read_delimited(filename, stream, file_size, limits)
        if detected_format == "json":
            return _read_json(stream, file_size, limits)
        if detected_format == "xlsx":
            return _read_xlsx(stream, file_size, limits)
        if detected_format == "parquet":
            return _read_parquet(
                stream, file_size, limits, compact_profile_allowed=compact_parquet_profile
            )
        return _read_xml(stream, file_size, limits)
    except ParsingError:
        raise
