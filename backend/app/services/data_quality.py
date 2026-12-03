
from collections import defaultdict
from decimal import Decimal, InvalidOperation
import json
from typing import Any

from app.models.dataset_column import DatasetColumn
from app.models.dataset_sheet import DatasetSheet
from app.models.record import DatasetRecord
from app.schemas.dataset import (
    DatasetColumnQualityResponse,
    DatasetQualityIssueResponse,
    DatasetSheetQualityResponse,
)


NUMERIC_DATA_TYPES = {
    "number",
    "numeric",
    "integer",
    "int",
    "float",
    "decimal",
    "double",
}

MAX_AFFECTED_ROWS = 100
MAX_SAMPLE_VALUES = 10
OUTLIER_IQR_MULTIPLIER = Decimal("1.5")


def _is_missing(value: Any) -> bool:
    """Return True for NULL, empty strings, and whitespace-only strings."""

    return (
        value is None
        or (isinstance(value, str) and not value.strip())
    )


def _to_finite_decimal(value: Any) -> Decimal | None:
    """
    Convert a value to Decimal if it represents a finite number.

    Booleans are deliberately rejected because True and False should
    not be treated as numeric measurements.
    """

    if isinstance(value, bool):
        return None

    try:
        number = Decimal(str(value))

        if not number.is_finite():
            return None

        if len(number.as_tuple().digits) > 1000:
            return None

        if abs(number.as_tuple().exponent) > 11000:
            return None

        if abs(number.adjusted()) > 11000:
            return None

        return number

    except (InvalidOperation, ValueError, TypeError):
        return None


def _normalize_row(
    record: DatasetRecord,
    columns: list[DatasetColumn],
) -> tuple[str, ...]:
    """
    Create a consistent representation of a record.

    Only declared worksheet columns are considered. Dictionary key
    ordering therefore cannot affect duplicate detection.
    """

    normalized_values = []

    for column in columns:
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


def _quartile(sorted_values: list[Decimal], fraction: Decimal) -> Decimal:
    """Calculate an interpolated quartile from sorted numeric values."""

    position = Decimal(len(sorted_values) - 1) * fraction

    lower_index = int(position)
    upper_index = min(lower_index + 1, len(sorted_values) - 1)

    weight = position - lower_index

    lower_value = sorted_values[lower_index]
    upper_value = sorted_values[upper_index]

    return lower_value + (
        (upper_value - lower_value) * weight
    )


def _build_issue(
    *,
    check_type: str,
    severity: str,
    message: str,
    affected_row_indices: list[int],
    sample_values: list[Any] | None = None,
    column_name: str | None = None,
) -> tuple[DatasetQualityIssueResponse, bool]:
    """Create a quality issue and report whether its row list was truncated."""

    affected_count = len(affected_row_indices)

    truncated = affected_count > MAX_AFFECTED_ROWS

    return (
        DatasetQualityIssueResponse(
            check_type=check_type,
            severity=severity,
            column_name=column_name,
            message=message,
            affected_count=affected_count,
            affected_row_indices=affected_row_indices[
                :MAX_AFFECTED_ROWS
            ],
            sample_values=(sample_values or [])[:MAX_SAMPLE_VALUES],
        ),
        truncated,
    )


def _check_missing_values(
    records: list[DatasetRecord],
    columns: list[DatasetColumn],
) -> tuple[
    list[DatasetColumnQualityResponse],
    list[DatasetQualityIssueResponse],
    bool,
]:
    """Find missing cells in every worksheet column."""

    column_results = []
    issues = []
    truncated = False

    for column in columns:
        affected_rows = []

        for record in records:
            value = record.data.get(column.column_name)

            if _is_missing(value):
                affected_rows.append(record.row_index)

        missing_count = len(affected_rows)

        column_results.append(
            DatasetColumnQualityResponse(
                column_name=column.column_name,
                column_index=column.column_index,
                data_type=column.data_type,
                missing_count=missing_count,
            )
        )

        if missing_count:
            issue, was_truncated = _build_issue(
                check_type="missing_values",
                severity="warning",
                column_name=column.column_name,
                message=(
                    f"Column '{column.column_name}' contains "
                    f"{missing_count} missing values."
                ),
                affected_row_indices=affected_rows,
            )

            issues.append(issue)
            truncated = truncated or was_truncated

    return column_results, issues, truncated


def _check_duplicate_rows(
    records: list[DatasetRecord],
    columns: list[DatasetColumn],
) -> tuple[DatasetQualityIssueResponse | None, bool]:
    """
    Find records with identical values across every declared column.

    The first occurrence is treated as the original. Subsequent
    occurrences are counted as duplicates.
    """

    grouped_rows = defaultdict(list)

    for record in records:
        row_key = _normalize_row(record, columns)
        grouped_rows[row_key].append(record.row_index)

    duplicate_rows = []

    for row_indices in grouped_rows.values():
        if len(row_indices) > 1:
            duplicate_rows.extend(sorted(row_indices[1:]))

    if not duplicate_rows:
        return None, False

    issue, truncated = _build_issue(
        check_type="duplicate_rows",
        severity="error",
        message=(
            f"Found {len(duplicate_rows)} duplicate records. "
            "The first occurrence of each identical record is retained."
        ),
        affected_row_indices=sorted(duplicate_rows),
    )

    return issue, truncated


def _check_invalid_numeric_values(
    records: list[DatasetRecord],
    columns: list[DatasetColumn],
    column_results: list[DatasetColumnQualityResponse],
) -> tuple[list[DatasetQualityIssueResponse], bool]:
    """Find non-numeric or non-finite values in numeric columns."""

    issues = []
    truncated = False

    results_by_name = {
        result.column_name: result
        for result in column_results
    }

    for column in columns:
        data_type = (column.data_type or "").strip().lower()

        if data_type not in NUMERIC_DATA_TYPES:
            continue

        affected_rows = []
        sample_values = []

        for record in records:
            value = record.data.get(column.column_name)

            if _is_missing(value):
                continue

            if _to_finite_decimal(value) is None:
                affected_rows.append(record.row_index)

                if len(sample_values) < MAX_SAMPLE_VALUES:
                    sample_values.append(value)

        invalid_count = len(affected_rows)

        results_by_name[column.column_name].invalid_count = invalid_count

        if invalid_count:
            issue, was_truncated = _build_issue(
                check_type="invalid_numeric",
                severity="error",
                column_name=column.column_name,
                message=(
                    f"Column '{column.column_name}' contains "
                    f"{invalid_count} invalid numeric values."
                ),
                affected_row_indices=affected_rows,
                sample_values=sample_values,
            )

            issues.append(issue)
            truncated = truncated or was_truncated

    return issues, truncated


def _check_numeric_outliers(
    records: list[DatasetRecord],
    columns: list[DatasetColumn],
) -> tuple[list[DatasetQualityIssueResponse], bool]:
    """
    Detect potential numeric outliers using the 1.5 × IQR rule.

    At least four valid observations are required. Columns with an
    interquartile range of zero are skipped to avoid unreliable results.
    """

    issues = []
    truncated = False

    for column in columns:
        data_type = (column.data_type or "").strip().lower()

        if data_type not in NUMERIC_DATA_TYPES:
            continue

        valid_values = []

        for record in records:
            value = record.data.get(column.column_name)

            if _is_missing(value):
                continue

            number = _to_finite_decimal(value)

            if number is not None:
                valid_values.append(
                    (record.row_index, number, value)
                )

        if len(valid_values) < 4:
            continue

        sorted_numbers = sorted(
            number
            for _, number, _ in valid_values
        )

        q1 = _quartile(
            sorted_numbers,
            Decimal("0.25"),
        )

        q3 = _quartile(
            sorted_numbers,
            Decimal("0.75"),
        )

        iqr = q3 - q1

        if iqr <= 0:
            continue

        lower_bound = q1 - (
            OUTLIER_IQR_MULTIPLIER * iqr
        )

        upper_bound = q3 + (
            OUTLIER_IQR_MULTIPLIER * iqr
        )

        affected_rows = []
        sample_values = []

        for row_index, number, original_value in valid_values:
            if number < lower_bound or number > upper_bound:
                affected_rows.append(row_index)

                if len(sample_values) < MAX_SAMPLE_VALUES:
                    sample_values.append(original_value)

        if affected_rows:
            issue, was_truncated = _build_issue(
                check_type="numeric_outliers",
                severity="warning",
                column_name=column.column_name,
                message=(
                    f"Column '{column.column_name}' contains "
                    f"{len(affected_rows)} potential numeric outliers."
                ),
                affected_row_indices=affected_rows,
                sample_values=sample_values,
            )

            issues.append(issue)
            truncated = truncated or was_truncated

    return issues, truncated


def analyze_sheet_quality(
    *,
    sheet: DatasetSheet,
    columns: list[DatasetColumn],
    records: list[DatasetRecord],
) -> DatasetSheetQualityResponse:
    """
    Analyze a worksheet and return a read-only data quality report.

    This service does not modify database records or column metadata.
    """

    ordered_columns = sorted(
        columns,
        key=lambda column: column.column_index,
    )

    ordered_records = sorted(
        records,
        key=lambda record: record.row_index,
    )

    column_results, missing_issues, missing_truncated = (
        _check_missing_values(
            ordered_records,
            ordered_columns,
        )
    )

    duplicate_issue, duplicate_truncated = _check_duplicate_rows(
        ordered_records,
        ordered_columns,
    )

    invalid_issues, invalid_truncated = (
        _check_invalid_numeric_values(
            ordered_records,
            ordered_columns,
            column_results,
        )
    )

    outlier_issues, outlier_truncated = (
        _check_numeric_outliers(
            ordered_records,
            ordered_columns,
        )
    )

    issues = list(missing_issues)

    if duplicate_issue is not None:
        issues.append(duplicate_issue)

    issues.extend(invalid_issues)
    issues.extend(outlier_issues)

    error_count = sum(
        issue.severity == "error"
        for issue in issues
    )

    warning_count = sum(
        issue.severity == "warning"
        for issue in issues
    )

    info_count = sum(
        issue.severity == "info"
        for issue in issues
    )

    return DatasetSheetQualityResponse(
        sheet_id=sheet.id,
        sheet_name=sheet.sheet_name,
        total_rows=len(ordered_records),
        total_columns=len(ordered_columns),
        total_issues=len(issues),
        error_count=error_count,
        warning_count=warning_count,
        info_count=info_count,
        results_truncated=any(
            [
                missing_truncated,
                duplicate_truncated,
                invalid_truncated,
                outlier_truncated,
            ]
        ),
        columns=column_results,
        issues=issues,
    )
