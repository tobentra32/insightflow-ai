
import hashlib
import json
import math
from copy import deepcopy
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Literal

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.models.audit_log import AuditLog
from app.models.dataset_column import DatasetColumn
from app.models.dataset_sheet import DatasetSheet
from app.models.record import DatasetRecord
from app.schemas.dataset import (
    CleaningTargetDataType,
    DatasetCleaningChangeResponse,
    DatasetCleaningInvalidValueResponse,
    DatasetCleaningPreviewResponse,
    DatasetDuplicateRowPreviewResponse,
)
from app.services.audit import record_audit_changes


MAX_PREVIEW_CHANGES = 1000

TextCase = Literal["uppercase", "lowercase", "title_case"]

CleaningFillValue = str | int | float | bool

CleaningOperation = Literal[
    "trim_whitespace",
    "change_text_case",
    "replace_values",
    "fill_missing_values",
    "remove_duplicate_rows",
    "convert_data_type",
]


class StaleCleaningPreviewError(ValueError):
    """Raised when worksheet data changes after a cleaning preview."""


def _create_sheet_fingerprint(
    sheet: DatasetSheet,
    columns: list[DatasetColumn],
    records: list[DatasetRecord],
) -> str:
    """Create a deterministic fingerprint of the worksheet's current data."""

    fingerprint_data = {
        "sheet_id": sheet.id,
        "columns": [
            {
                "id": column.id,
                "name": column.column_name,
                "index": column.column_index,
                "data_type": column.data_type,
            }
            for column in sorted(
                columns,
                key=lambda item: item.column_index,
            )
        ],
        "records": [
            {
                "id": record.id,
                "row_index": record.row_index,
                "data": record.data,
            }
            for record in sorted(
                records,
                key=lambda item: item.row_index,
            )
        ],
    }

    serialized = json.dumps(
        fingerprint_data,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )

    return hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()


def _create_cleaning_fingerprint(
    sheet: DatasetSheet,
    columns: list[DatasetColumn],
    records: list[DatasetRecord],
    *,
    operation: CleaningOperation,
    selected_column_names: list[str] | None,
    text_case: TextCase | None,
    find_value: str | None,
    replacement_value: str | None,
    fill_value: CleaningFillValue | None,
    target_data_type: CleaningTargetDataType | None = None,
) -> str:
    """Fingerprint worksheet data and all cleaning instructions."""

    fingerprint_data = {
        "worksheet_fingerprint": _create_sheet_fingerprint(
            sheet,
            columns,
            records,
        ),
        "operation": operation,
        "column_names": (
            sorted(selected_column_names)
            if selected_column_names is not None
            else None
        ),
        "text_case": text_case,
        "find_value": find_value,
        "replacement_value": replacement_value,
        "fill_value": fill_value,
        "target_data_type": target_data_type,
    }

    serialized = json.dumps(
        fingerprint_data,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )

    return hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()


def _select_columns(
    columns: list[DatasetColumn],
    selected_column_names: list[str] | None,
) -> list[DatasetColumn]:
    """Validate and select the columns targeted by a cleaning operation."""

    ordered_columns = sorted(
        columns,
        key=lambda item: item.column_index,
    )

    if selected_column_names is None:
        return ordered_columns

    available_column_names = {
        column.column_name
        for column in ordered_columns
    }

    unknown_columns = (
        set(selected_column_names) - available_column_names
    )

    if unknown_columns:
        raise ValueError(
            "Unknown worksheet columns: "
            + ", ".join(sorted(unknown_columns))
        )

    selected_columns = set(selected_column_names)

    return [
        column
        for column in ordered_columns
        if column.column_name in selected_columns
    ]


def _is_missing_value(value: Any) -> bool:
    """Identify None, empty strings and whitespace-only strings."""

    if value is None:
        return True

    if isinstance(value, str):
        return value.strip() == ""

    return False


def _infer_fill_value_type(
    fill_value: CleaningFillValue,
) -> str:
    """Infer the stored data type for a previously empty column."""

    if isinstance(fill_value, bool):
        return "boolean"

    if isinstance(fill_value, int):
        return "integer"

    if isinstance(fill_value, float):
        return "float"

    return "string"


def _validate_fill_value_for_columns(
    columns: list[DatasetColumn],
    fill_value: CleaningFillValue | None,
) -> None:
    """Ensure the fill value is compatible with selected columns."""

    if fill_value is None:
        raise ValueError(
            "fill_value is required for fill_missing_values."
        )

    if isinstance(fill_value, float) and not math.isfinite(fill_value):
        raise ValueError("fill_value must be a finite number.")

    if isinstance(fill_value, str) and not fill_value.strip():
        raise ValueError(
            "fill_value cannot be empty or whitespace only."
        )

    for column in columns:
        data_type = (column.data_type or "").strip().lower()

        if data_type == "empty":
            continue

        if data_type in {"boolean", "bool"}:
            compatible = isinstance(fill_value, bool)

        elif data_type in {
            "integer",
            "int",
            "bigint",
            "smallint",
        }:
            compatible = type(fill_value) is int

        elif data_type in {
            "float",
            "number",
            "numeric",
            "decimal",
            "double",
        }:
            compatible = type(fill_value) in {int, float}

        elif data_type in {
            "string",
            "text",
            "str",
            "varchar",
        }:
            compatible = isinstance(fill_value, str)

        elif data_type in {
            "datetime",
            "date",
            "timestamp",
        }:
            compatible = False

            if isinstance(fill_value, str):
                try:
                    datetime.fromisoformat(
                        fill_value.replace("Z", "+00:00")
                    )
                    compatible = True
                except ValueError:
                    try:
                        date.fromisoformat(fill_value)
                        compatible = True
                    except ValueError:
                        compatible = False

        else:
            raise ValueError(
                f"Column '{column.column_name}' has unsupported "
                f"data type '{data_type}'."
            )

        if not compatible:
            raise ValueError(
                f"Fill value is incompatible with column "
                f"'{column.column_name}' (data type: {data_type})."
            )


# -------------------------------------------------------------------
# Data type conversion
# -------------------------------------------------------------------


def _convert_cell_value(
    value: Any,
    target_data_type: CleaningTargetDataType,
) -> Any:
    """
    Convert one non-missing cell value to the requested data type.

    Raises ValueError when conversion is not safe or unambiguous.
    """

    if target_data_type == "string":
        if isinstance(value, (dict, list)):
            raise ValueError(
                "Objects and arrays cannot be converted to strings."
            )

        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(
                "Non-finite numbers cannot be converted."
            )

        return str(value)

    if target_data_type == "integer":
        if isinstance(value, bool):
            raise ValueError(
                "Boolean values cannot be converted to integers."
            )

        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(
                "Non-finite numbers cannot be converted to integers."
            )

        if isinstance(value, (dict, list)):
            raise ValueError(
                "Objects and arrays cannot be converted to integers."
            )

        try:
            decimal_value = Decimal(str(value).strip())
        except (InvalidOperation, ValueError, AttributeError):
            raise ValueError(
                "Value is not a valid integer."
            ) from None

        if not decimal_value.is_finite():
            raise ValueError(
                "Value must be a finite number."
            )

        if decimal_value != decimal_value.to_integral_value():
            raise ValueError(
                "Fractional values cannot be converted to integers."
            )

        return int(decimal_value)

    if target_data_type == "float":
        if isinstance(value, bool):
            raise ValueError(
                "Boolean values cannot be converted to floats."
            )

        if isinstance(value, (dict, list)):
            raise ValueError(
                "Objects and arrays cannot be converted to floats."
            )

        try:
            decimal_value = Decimal(str(value).strip())
        except (InvalidOperation, ValueError, AttributeError):
            raise ValueError(
                "Value is not a valid number."
            ) from None

        if not decimal_value.is_finite():
            raise ValueError(
                "Value must be a finite number."
            )

        converted_value = float(decimal_value)

        if not math.isfinite(converted_value):
            raise ValueError(
                "Number is outside the supported floating-point range."
            )

        return converted_value

    if target_data_type == "boolean":
        if isinstance(value, bool):
            return value

        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if value == 1:
                return True

            if value == 0:
                return False

        if isinstance(value, str):
            normalized_value = value.strip().lower()

            if normalized_value in {"true", "1"}:
                return True

            if normalized_value in {"false", "0"}:
                return False

        raise ValueError(
            "Use true, false, 1 or 0 for boolean conversion."
        )

    if target_data_type == "date":
        if isinstance(value, datetime):
            return value.date().isoformat()

        if isinstance(value, date):
            return value.isoformat()

        if not isinstance(value, str):
            raise ValueError(
                "Value must be a valid ISO date."
            )

        try:
            return date.fromisoformat(value.strip()).isoformat()
        except ValueError:
            raise ValueError(
                "Value must be a valid ISO date (YYYY-MM-DD)."
            ) from None

    if target_data_type == "datetime":
        if isinstance(value, datetime):
            return value.isoformat()

        if not isinstance(value, str):
            raise ValueError(
                "Value must be a valid ISO datetime."
            )

        normalized_value = value.strip()

        if "T" not in normalized_value and " " not in normalized_value:
            raise ValueError(
                "A datetime must include both a date and a time."
            )

        try:
            parsed_datetime = datetime.fromisoformat(
                normalized_value.replace("Z", "+00:00")
            )
        except ValueError:
            raise ValueError(
                "Value must be a valid ISO datetime."
            ) from None

        return parsed_datetime.isoformat()

    raise ValueError(
        f"Unsupported target data type: {target_data_type}."
    )


def _build_conversion_plan(
    columns: list[DatasetColumn],
    records: list[DatasetRecord],
    target_data_type: CleaningTargetDataType,
) -> tuple[
    list[tuple[DatasetRecord, DatasetColumn, Any, Any]],
    list[DatasetCleaningInvalidValueResponse],
    int,
]:
    """
    Validate all selected cells and build a conversion plan.

    This function does not modify records or columns.

    Returns:
        conversion_plan:
            Valid cell changes to apply later.
        invalid_values:
            A capped list of invalid values for preview.
        invalid_count:
            Total number of invalid values found.
    """

    conversion_plan: list[
        tuple[DatasetRecord, DatasetColumn, Any, Any]
    ] = []

    invalid_values: list[
        DatasetCleaningInvalidValueResponse
    ] = []

    invalid_count = 0

    ordered_records = sorted(
        records,
        key=lambda item: (
            item.row_index,
            item.id,
        ),
    )

    ordered_columns = sorted(
        columns,
        key=lambda item: item.column_index,
    )

    for record in ordered_records:
        if not isinstance(record.data, dict):
            raise ValueError(
                f"Record {record.id} contains invalid worksheet data."
            )

        for column in ordered_columns:
            old_value = record.data.get(column.column_name)

            # Missing values remain unchanged.
            if _is_missing_value(old_value):
                continue

            try:
                new_value = _convert_cell_value(
                    old_value,
                    target_data_type,
                )
            except ValueError as exc:
                invalid_count += 1

                if len(invalid_values) < MAX_PREVIEW_CHANGES:
                    invalid_values.append(
                        DatasetCleaningInvalidValueResponse(
                            record_id=record.id,
                            row_index=record.row_index,
                            column_name=column.column_name,
                            original_value=old_value,
                            reason=str(exc),
                        )
                    )

                continue

            if (
                type(new_value) is not type(old_value)
                or new_value != old_value
            ):
                conversion_plan.append(
                    (
                        record,
                        column,
                        old_value,
                        new_value,
                    )
                )

    return (
        conversion_plan,
        invalid_values,
        invalid_count,
    )


def preview_convert_data_type(
    sheet: DatasetSheet,
    columns: list[DatasetColumn],
    records: list[DatasetRecord],
    *,
    target_data_type: CleaningTargetDataType,
    selected_column_names: list[str] | None = None,
) -> DatasetCleaningPreviewResponse:
    """Preview data type conversion without changing worksheet data."""

    selected_columns = _select_columns(
        columns,
        selected_column_names,
    )

    (
        conversion_plan,
        invalid_values,
        invalid_count,
    ) = _build_conversion_plan(
        selected_columns,
        records,
        target_data_type,
    )

    changes = [
        DatasetCleaningChangeResponse(
            record_id=record.id,
            row_index=record.row_index,
            column_name=column.column_name,
            old_value=old_value,
            new_value=new_value,
        )
        for record, column, old_value, new_value
        in conversion_plan[:MAX_PREVIEW_CHANGES]
    ]

    affected_row_indices = {
        record.row_index
        for record, _column, _old_value, _new_value
        in conversion_plan
    }

    fingerprint = _create_cleaning_fingerprint(
        sheet=sheet,
        columns=columns,
        records=records,
        operation="convert_data_type",
        selected_column_names=selected_column_names,
        text_case=None,
        find_value=None,
        replacement_value=None,
        fill_value=None,
        target_data_type=target_data_type,
    )

    return DatasetCleaningPreviewResponse(
        sheet_id=sheet.id,
        sheet_name=sheet.sheet_name,
        operation="convert_data_type",
        target_data_type=target_data_type,
        total_rows=len(records),
        total_columns=len(columns),
        affected_cells=len(conversion_plan),
        affected_rows=len(affected_row_indices),
        results_truncated=(
            len(conversion_plan) > MAX_PREVIEW_CHANGES
            or invalid_count > MAX_PREVIEW_CHANGES
        ),
        preview_fingerprint=fingerprint,
        changes=changes,
        invalid_count=invalid_count,
        invalid_values=invalid_values,
    )


# -------------------------------------------------------------------
# Existing text cleaning operations
# -------------------------------------------------------------------


def _get_text_transformer(
    operation: CleaningOperation,
    text_case: TextCase | None = None,
    find_value: str | None = None,
    replacement_value: str | None = None,
) -> Callable[[str], str]:
    """Return the transformation function for text operations."""

    if operation == "trim_whitespace":
        return str.strip

    if operation == "change_text_case":
        transformations: dict[str, Callable[[str], str]] = {
            "uppercase": str.upper,
            "lowercase": str.lower,
            "title_case": str.title,
        }

        if text_case not in transformations:
            raise ValueError(
                "A valid text_case is required for change_text_case."
            )

        return transformations[text_case]

    if operation == "replace_values":
        if find_value is None:
            raise ValueError(
                "find_value is required for replace_values."
            )

        if replacement_value is None:
            raise ValueError(
                "replacement_value is required for replace_values."
            )

        return lambda value: (
            replacement_value
            if value == find_value
            else value
        )

    raise ValueError(
        f"Operation '{operation}' is not a text transformation."
    )


def _transform_cell_value(
    old_value: Any,
    *,
    operation: CleaningOperation,
    transformer: Callable[[str], str] | None,
    fill_value: CleaningFillValue | None,
) -> Any:
    """Calculate the new value for one worksheet cell."""

    if operation == "fill_missing_values":
        if _is_missing_value(old_value):
            return fill_value

        return old_value

    if not isinstance(old_value, str):
        return old_value

    if transformer is None:
        raise ValueError("Text transformation function is unavailable.")

    return transformer(old_value)


def _preview_cleaning_operation(
    sheet: DatasetSheet,
    columns: list[DatasetColumn],
    records: list[DatasetRecord],
    *,
    operation: CleaningOperation,
    selected_column_names: list[str] | None = None,
    text_case: TextCase | None = None,
    find_value: str | None = None,
    replacement_value: str | None = None,
    fill_value: CleaningFillValue | None = None,
) -> DatasetCleaningPreviewResponse:
    """Build a non-destructive preview for a cleaning operation."""

    ordered_columns = _select_columns(
        columns,
        selected_column_names,
    )

    transformer = None

    if operation == "fill_missing_values":
        _validate_fill_value_for_columns(
            ordered_columns,
            fill_value,
        )
    else:
        transformer = _get_text_transformer(
            operation,
            text_case,
            find_value,
            replacement_value,
        )

    ordered_records = sorted(
        records,
        key=lambda item: item.row_index,
    )

    changes: list[DatasetCleaningChangeResponse] = []
    affected_cells = 0
    affected_row_indices: set[int] = set()

    for record in ordered_records:
        if not isinstance(record.data, dict):
            raise ValueError(
                f"Record {record.id} contains invalid worksheet data."
            )

        for column in ordered_columns:
            old_value = record.data.get(column.column_name)

            new_value = _transform_cell_value(
                old_value,
                operation=operation,
                transformer=transformer,
                fill_value=fill_value,
            )

            if new_value == old_value:
                continue

            affected_cells += 1
            affected_row_indices.add(record.row_index)

            if len(changes) < MAX_PREVIEW_CHANGES:
                changes.append(
                    DatasetCleaningChangeResponse(
                        record_id=record.id,
                        row_index=record.row_index,
                        column_name=column.column_name,
                        old_value=old_value,
                        new_value=new_value,
                    )
                )

    fingerprint = _create_cleaning_fingerprint(
        sheet=sheet,
        columns=columns,
        records=records,
        operation=operation,
        selected_column_names=selected_column_names,
        text_case=text_case,
        find_value=find_value,
        replacement_value=replacement_value,
        fill_value=fill_value,
    )

    return DatasetCleaningPreviewResponse(
        sheet_id=sheet.id,
        sheet_name=sheet.sheet_name,
        operation=operation,
        text_case=text_case,
        find_value=find_value,
        replacement_value=replacement_value,
        fill_value=fill_value,
        total_rows=len(records),
        total_columns=len(columns),
        affected_cells=affected_cells,
        affected_rows=len(affected_row_indices),
        results_truncated=(
            affected_cells > MAX_PREVIEW_CHANGES
        ),
        preview_fingerprint=fingerprint,
        changes=changes,
    )


def preview_trim_whitespace(
    sheet: DatasetSheet,
    columns: list[DatasetColumn],
    records: list[DatasetRecord],
    selected_column_names: list[str] | None = None,
) -> DatasetCleaningPreviewResponse:
    """Preview leading and trailing whitespace removal."""

    return _preview_cleaning_operation(
        sheet=sheet,
        columns=columns,
        records=records,
        operation="trim_whitespace",
        selected_column_names=selected_column_names,
    )


def preview_change_text_case(
    sheet: DatasetSheet,
    columns: list[DatasetColumn],
    records: list[DatasetRecord],
    *,
    text_case: TextCase,
    selected_column_names: list[str] | None = None,
) -> DatasetCleaningPreviewResponse:
    """Preview uppercase, lowercase or title-case conversion."""

    return _preview_cleaning_operation(
        sheet=sheet,
        columns=columns,
        records=records,
        operation="change_text_case",
        selected_column_names=selected_column_names,
        text_case=text_case,
    )


def preview_replace_values(
    sheet: DatasetSheet,
    columns: list[DatasetColumn],
    records: list[DatasetRecord],
    *,
    find_value: str,
    replacement_value: str,
    selected_column_names: list[str] | None = None,
) -> DatasetCleaningPreviewResponse:
    """Preview exact text-value replacement."""

    return _preview_cleaning_operation(
        sheet=sheet,
        columns=columns,
        records=records,
        operation="replace_values",
        selected_column_names=selected_column_names,
        find_value=find_value,
        replacement_value=replacement_value,
    )


def preview_fill_missing_values(
    sheet: DatasetSheet,
    columns: list[DatasetColumn],
    records: list[DatasetRecord],
    *,
    fill_value: CleaningFillValue,
    selected_column_names: list[str] | None = None,
) -> DatasetCleaningPreviewResponse:
    """Preview filling missing values in selected worksheet columns."""

    return _preview_cleaning_operation(
        sheet=sheet,
        columns=columns,
        records=records,
        operation="fill_missing_values",
        selected_column_names=selected_column_names,
        fill_value=fill_value,
    )


def _normalize_duplicate_row(
    record: DatasetRecord,
    columns: list[DatasetColumn],
) -> tuple[str, ...]:
    """
    Create the same normalized row representation used by Data Quality.

    Only declared worksheet columns are compared. Dictionary key ordering
    therefore cannot affect duplicate detection.
    """

    if not isinstance(record.data, dict):
        raise ValueError(
            f"Record {record.id} contains invalid worksheet data."
        )

    normalized_values = []

    for column in sorted(
        columns,
        key=lambda item: item.column_index,
    ):
        value = record.data.get(column.column_name)

        normalized_values.append(
            json.dumps(
                value,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
                allow_nan=False,
            )
        )

    return tuple(normalized_values)


def _find_duplicate_records(
    records: list[DatasetRecord],
    columns: list[DatasetColumn],
) -> list[tuple[DatasetRecord, DatasetRecord]]:
    """
    Find duplicate records, retaining the first worksheet occurrence.

    Each result contains (duplicate_record, retained_record).
    """

    seen_rows: dict[
        tuple[str, ...],
        DatasetRecord,
    ] = {}

    duplicates: list[
        tuple[DatasetRecord, DatasetRecord]
    ] = []

    ordered_records = sorted(
        records,
        key=lambda item: (
            item.row_index,
            item.id,
        ),
    )

    for record in ordered_records:
        normalized_row = _normalize_duplicate_row(
            record,
            columns,
        )

        retained_record = seen_rows.get(normalized_row)

        if retained_record is None:
            seen_rows[normalized_row] = record
            continue

        duplicates.append(
            (record, retained_record)
        )

    return duplicates


def _create_duplicate_rows_fingerprint(
    sheet: DatasetSheet,
    columns: list[DatasetColumn],
    records: list[DatasetRecord],
) -> str:
    """Create a fingerprint specifically for duplicate-row removal."""

    return _create_cleaning_fingerprint(
        sheet=sheet,
        columns=columns,
        records=records,
        operation="remove_duplicate_rows",
        selected_column_names=None,
        text_case=None,
        find_value=None,
        replacement_value=None,
        fill_value=None,
    )


def preview_remove_duplicate_rows(
    sheet: DatasetSheet,
    columns: list[DatasetColumn],
    records: list[DatasetRecord],
) -> DatasetCleaningPreviewResponse:
    """
    Preview duplicate records without deleting anything.

    The first occurrence is retained. Every subsequent identical
    occurrence is included in the duplicate preview.
    """

    duplicates = _find_duplicate_records(
        records,
        columns,
    )

    duplicate_previews = [
        DatasetDuplicateRowPreviewResponse(
            duplicate_record_id=duplicate.id,
            duplicate_row_index=duplicate.row_index,
            retained_record_id=retained.id,
            retained_row_index=retained.row_index,
            original_data=deepcopy(duplicate.data),
        )
        for duplicate, retained in duplicates[:MAX_PREVIEW_CHANGES]
    ]

    fingerprint = _create_duplicate_rows_fingerprint(
        sheet,
        columns,
        records,
    )

    duplicate_count = len(duplicates)

    return DatasetCleaningPreviewResponse(
        sheet_id=sheet.id,
        sheet_name=sheet.sheet_name,
        operation="remove_duplicate_rows",
        total_rows=len(records),
        total_columns=len(columns),
        affected_cells=0,
        affected_rows=duplicate_count,
        results_truncated=(
            duplicate_count > MAX_PREVIEW_CHANGES
        ),
        preview_fingerprint=fingerprint,
        changes=[],
        duplicate_count=duplicate_count,
        duplicates=duplicate_previews,
    )


def apply_remove_duplicate_rows(
    db: Session,
    *,
    sheet: DatasetSheet,
    columns: list[DatasetColumn],
    records: list[DatasetRecord],
    expected_fingerprint: str,
    user_id: int,
) -> dict[str, Any]:
    """
    Delete duplicate records after validating the preview fingerprint.

    The caller must lock the worksheet, records and column metadata.
    The caller also controls row counts and the database transaction.

    Each deletion receives a self-contained audit snapshot. The audit
    entry deliberately uses record_id=None so its history does not
    depend on a record that is about to be deleted.
    """

    current_fingerprint = _create_duplicate_rows_fingerprint(
        sheet,
        columns,
        records,
    )

    if current_fingerprint != expected_fingerprint:
        raise StaleCleaningPreviewError(
            "The worksheet has changed since this preview was created. "
            "Please generate a new preview before removing duplicates."
        )

    duplicates = _find_duplicate_records(
        records,
        columns,
    )

    deleted_record_ids = []

    for duplicate, _retained in duplicates:
        snapshot = {
            "sheet_id": sheet.id,
            "row_index": duplicate.row_index,
            "data": deepcopy(duplicate.data),
        }

        db.add(
            AuditLog(
                user_id=user_id,
                entity_type="dataset_record",
                entity_id=duplicate.id,
                action="deleted",
                record_id=None,
                field_name="__record__",
                old_value=snapshot,
                new_value=None,
            )
        )

        deleted_record_ids.append(duplicate.id)

        db.delete(duplicate)

    return {
        "deleted_records": len(deleted_record_ids),
        "deleted_record_ids": deleted_record_ids,
        "affected_cells": 0,
        "affected_rows": len(deleted_record_ids),
        "updated_records": 0,
        "changed_column_names": [],
    }


def _apply_cleaning_operation(
    db: Session,
    *,
    sheet: DatasetSheet,
    columns: list[DatasetColumn],
    records: list[DatasetRecord],
    selected_column_names: list[str] | None,
    expected_fingerprint: str,
    user_id: int,
    operation: CleaningOperation,
    text_case: TextCase | None = None,
    find_value: str | None = None,
    replacement_value: str | None = None,
    fill_value: CleaningFillValue | None = None,
) -> dict[str, Any]:
    """
    Apply a cleaning operation after validating its preview fingerprint.

    The caller must lock the worksheet, records and column metadata.
    The caller also controls the database transaction.
    """

    ordered_columns = _select_columns(
        columns,
        selected_column_names,
    )

    transformer = None

    if operation == "fill_missing_values":
        _validate_fill_value_for_columns(
            ordered_columns,
            fill_value,
        )
    else:
        transformer = _get_text_transformer(
            operation,
            text_case,
            find_value,
            replacement_value,
        )

    current_fingerprint = _create_cleaning_fingerprint(
        sheet=sheet,
        columns=columns,
        records=records,
        operation=operation,
        selected_column_names=selected_column_names,
        text_case=text_case,
        find_value=find_value,
        replacement_value=replacement_value,
        fill_value=fill_value,
    )

    if current_fingerprint != expected_fingerprint:
        raise StaleCleaningPreviewError(
            "The worksheet has changed since this preview was created. "
            "Please generate a new preview before applying the cleaning."
        )

    affected_cells = 0
    affected_row_indices: set[int] = set()
    updated_records = 0
    changed_column_names: set[str] = set()

    for record in sorted(
        records,
        key=lambda item: item.row_index,
    ):
        if not isinstance(record.data, dict):
            raise ValueError(
                f"Record {record.id} contains invalid worksheet data."
            )

        updated_data = dict(record.data)

        audit_changes: dict[
            str,
            tuple[Any | None, Any | None],
        ] = {}

        for column in ordered_columns:
            column_name = column.column_name
            old_value = updated_data.get(column_name)

            new_value = _transform_cell_value(
                old_value,
                operation=operation,
                transformer=transformer,
                fill_value=fill_value,
            )

            if new_value == old_value:
                continue

            updated_data[column_name] = new_value

            audit_changes[column_name] = (
                old_value,
                new_value,
            )

            affected_cells += 1
            affected_row_indices.add(record.row_index)
            changed_column_names.add(column_name)

        if not audit_changes:
            continue

        record.data = updated_data
        updated_records += 1

        record_audit_changes(
            db,
            user_id=user_id,
            entity_type="dataset_record",
            entity_id=record.id,
            action="cleaned",
            record_id=record.id,
            changes=audit_changes,
        )

    if operation == "fill_missing_values":
        for column in ordered_columns:
            if (
                column.column_name in changed_column_names
                and (column.data_type or "").strip().lower() == "empty"
            ):
                column.data_type = _infer_fill_value_type(
                    fill_value
                )

    return {
        "affected_cells": affected_cells,
        "affected_rows": len(affected_row_indices),
        "updated_records": updated_records,
        "changed_column_names": sorted(changed_column_names),
    }


def apply_convert_data_type(
    db: Session,
    *,
    sheet: DatasetSheet,
    columns: list[DatasetColumn],
    records: list[DatasetRecord],
    selected_column_names: list[str] | None,
    expected_fingerprint: str,
    user_id: int,
    target_data_type: CleaningTargetDataType,
) -> dict[str, Any]:
    """
    Apply a data type conversion after validating the preview fingerprint.

    All selected values are validated before any records or column metadata
    are modified. If any value is invalid, the operation is rejected.

    The caller controls locking and the database transaction.
    """

    selected_columns = _select_columns(
        columns,
        selected_column_names,
    )

    current_fingerprint = _create_cleaning_fingerprint(
        sheet=sheet,
        columns=columns,
        records=records,
        operation="convert_data_type",
        selected_column_names=selected_column_names,
        text_case=None,
        find_value=None,
        replacement_value=None,
        fill_value=None,
        target_data_type=target_data_type,
    )

    if current_fingerprint != expected_fingerprint:
        raise StaleCleaningPreviewError(
            "The worksheet has changed since this preview was created. "
            "Please generate a new preview before converting data types."
        )

    (
        conversion_plan,
        invalid_values,
        invalid_count,
    ) = _build_conversion_plan(
        selected_columns,
        records,
        target_data_type,
    )

    if invalid_count:
        sample_reasons = "; ".join(
            f"row {item.row_index}, column "
            f"'{item.column_name}': {item.reason}"
            for item in invalid_values[:5]
        )

        raise ValueError(
            f"Conversion cancelled: {invalid_count} invalid value(s) "
            f"were found. Correct these values or exclude their columns "
            f"before trying again. {sample_reasons}"
        )

    changes_by_record: dict[
        int,
        tuple[DatasetRecord, dict[str, tuple[Any, Any]]],
    ] = {}

    changed_column_names: set[str] = set()

    for record, column, old_value, new_value in conversion_plan:
        if record.id not in changes_by_record:
            changes_by_record[record.id] = (
                record,
                {},
            )

        changes_by_record[record.id][1][column.column_name] = (
            old_value,
            new_value,
        )

        changed_column_names.add(column.column_name)

       # Apply cell changes only after every selected value has passed validation.
    for record, audit_changes in changes_by_record.values():
        updated_data = dict(record.data)

        for column_name, (_old_value, new_value) in audit_changes.items():
            updated_data[column_name] = new_value

        record.data = updated_data

        # Explicitly mark the JSONB field as modified.
        # This is important for type-only changes such as 1 -> True
        # because Python considers those values equal.
        flag_modified(record, "data")

        # Audit every updated record, not just the last one.
        record_audit_changes(
            db,
            user_id=user_id,
            entity_type="dataset_record",
            entity_id=record.id,
            action="cleaned",
            record_id=record.id,
            changes=audit_changes,
        )
    # Update column metadata and audit the old/new data type.
    for column in selected_columns:
        old_data_type = column.data_type

        if old_data_type == target_data_type:
            continue

        db.add(
            AuditLog(
                user_id=user_id,
                entity_type="dataset_column",
                entity_id=column.id,
                action="data_type_converted",
                record_id=None,
                field_name="data_type",
                old_value=old_data_type,
                new_value=target_data_type,
            )
        )

        column.data_type = target_data_type

        # Metadata must be refreshed even when the cell values
        # were already in the target representation.
        changed_column_names.add(column.column_name)

    affected_row_indices = {
        record.row_index
        for record, _audit_changes in changes_by_record.values()
    }

    return {
        "affected_cells": len(conversion_plan),
        "affected_rows": len(affected_row_indices),
        "updated_records": len(changes_by_record),
        "changed_column_names": sorted(changed_column_names),
    }


def apply_trim_whitespace(
    db: Session,
    *,
    sheet: DatasetSheet,
    columns: list[DatasetColumn],
    records: list[DatasetRecord],
    selected_column_names: list[str] | None,
    expected_fingerprint: str,
    user_id: int,
) -> dict[str, Any]:
    """Apply leading and trailing whitespace removal."""

    return _apply_cleaning_operation(
        db,
        sheet=sheet,
        columns=columns,
        records=records,
        selected_column_names=selected_column_names,
        expected_fingerprint=expected_fingerprint,
        user_id=user_id,
        operation="trim_whitespace",
    )


def apply_change_text_case(
    db: Session,
    *,
    sheet: DatasetSheet,
    columns: list[DatasetColumn],
    records: list[DatasetRecord],
    selected_column_names: list[str] | None,
    expected_fingerprint: str,
    user_id: int,
    text_case: TextCase,
) -> dict[str, Any]:
    """Apply uppercase, lowercase or title-case conversion."""

    return _apply_cleaning_operation(
        db,
        sheet=sheet,
        columns=columns,
        records=records,
        selected_column_names=selected_column_names,
        expected_fingerprint=expected_fingerprint,
        user_id=user_id,
        operation="change_text_case",
        text_case=text_case,
    )


def apply_replace_values(
    db: Session,
    *,
    sheet: DatasetSheet,
    columns: list[DatasetColumn],
    records: list[DatasetRecord],
    selected_column_names: list[str] | None,
    expected_fingerprint: str,
    user_id: int,
    find_value: str,
    replacement_value: str,
) -> dict[str, Any]:
    """Apply exact text-value replacement."""

    return _apply_cleaning_operation(
        db,
        sheet=sheet,
        columns=columns,
        records=records,
        selected_column_names=selected_column_names,
        expected_fingerprint=expected_fingerprint,
        user_id=user_id,
        operation="replace_values",
        find_value=find_value,
        replacement_value=replacement_value,
    )


def apply_fill_missing_values(
    db: Session,
    *,
    sheet: DatasetSheet,
    columns: list[DatasetColumn],
    records: list[DatasetRecord],
    selected_column_names: list[str] | None,
    expected_fingerprint: str,
    user_id: int,
    fill_value: CleaningFillValue,
) -> dict[str, Any]:
    """Fill missing values in selected worksheet columns."""

    return _apply_cleaning_operation(
        db,
        sheet=sheet,
        columns=columns,
        records=records,
        selected_column_names=selected_column_names,
        expected_fingerprint=expected_fingerprint,
        user_id=user_id,
        operation="fill_missing_values",
        fill_value=fill_value,
    )
