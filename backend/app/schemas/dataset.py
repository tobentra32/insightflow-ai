
from datetime import datetime
import math
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


class ORMBaseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class DatasetResponse(ORMBaseSchema):
    id: int
    user_id: int | None = None
    department_id: int | None = None

    name: str
    original_filename: str
    file_type: str

    file_size: int
    row_count: int
    column_count: int

    status: str
    profile: dict[str, Any] | None = None

    created_at: datetime
    updated_at: datetime



class DatasetDetailResponse(DatasetResponse):
    pass


def _validate_record_changes(
    changes: dict[str, Any],
) -> dict[str, Any]:
    """Validate worksheet cell values before they enter JSONB records."""

    def is_json_compatible(value: Any) -> bool:
        if value is None or isinstance(value, (str, bool, int)):
            return True

        if isinstance(value, float):
            return math.isfinite(value)

        if isinstance(value, list):
            return all(is_json_compatible(item) for item in value)

        if isinstance(value, dict):
            return all(
                isinstance(key, str) and is_json_compatible(item)
                for key, item in value.items()
            )

        return False

    for column_name, value in changes.items():
        if not column_name.strip() or len(column_name) > 255:
            raise ValueError("Invalid worksheet column name.")

        if not is_json_compatible(value):
            raise ValueError(
                "Cell values must contain valid finite JSON data."
            )

    return changes


class DatasetRecordUpdateRequest(BaseModel):
    """A partial update containing one or more worksheet cell values."""

    model_config = ConfigDict(extra="forbid")

    changes: dict[str, Any] = Field(min_length=1, max_length=100)

    @field_validator("changes")
    @classmethod
    def validate_changes(cls, changes: dict[str, Any]) -> dict[str, Any]:
        return _validate_record_changes(changes)


class DatasetBulkRecordUpdateRequest(BaseModel):
    """Apply the same cell changes to multiple worksheet records."""

    model_config = ConfigDict(extra="forbid")

    record_ids: list[int] = Field(min_length=1, max_length=500)
    changes: dict[str, Any] = Field(min_length=1, max_length=100)

    @field_validator("record_ids")
    @classmethod
    def validate_record_ids(cls, record_ids: list[int]) -> list[int]:
        if any(
            isinstance(record_id, bool) or record_id <= 0
            for record_id in record_ids
        ):
            raise ValueError("Record IDs must be positive integers.")

        if len(record_ids) != len(set(record_ids)):
            raise ValueError("Duplicate record IDs are not allowed.")

        return record_ids

    @field_validator("changes")
    @classmethod
    def validate_changes(cls, changes: dict[str, Any]) -> dict[str, Any]:
        return _validate_record_changes(changes)




class DatasetUpdateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)


class DatasetSheetResponse(ORMBaseSchema):
    id: int
    dataset_id: int

    sheet_name: str
    sheet_index: int

    row_count: int
    column_count: int

    profile: dict[str, Any] | None = None

    created_at: datetime


class DatasetColumnResponse(ORMBaseSchema):
    id: int
    sheet_id: int

    column_name: str
    column_index: int
    data_type: str

    is_unique: bool
    null_count: int



class DatasetRecordResponse(ORMBaseSchema):
    id: int
    sheet_id: int

    row_index: int
    data: dict[str, Any]

    created_at: datetime
    updated_at: datetime


class DatasetBulkRecordUpdateResponse(BaseModel):
    sheet_id: int
    requested_count: int
    updated_record_count: int
    unchanged_record_count: int
    updated_cell_count: int
    updated_record_ids: list[int]



class PaginationMetadata(BaseModel):
    total_records: int
    page: int
    page_size: int
    total_pages: int


class DatasetRecordListResponse(BaseModel):
    data: list[DatasetRecordResponse]
    pagination: PaginationMetadata


class DatasetListResponse(BaseModel):
    data: list[DatasetResponse]
    pagination: PaginationMetadata


class DatasetAuditLogResponse(BaseModel):
    id: int
    user_id: int | None
    changed_by_name: str | None
    action: str | None
    entity_type: str | None
    entity_id: int | None
    field_name: str
    old_value: Any | None
    new_value: Any | None
    changed_at: datetime


class DatasetAuditLogListResponse(BaseModel):
    items: list[DatasetAuditLogResponse]
    total: int
    skip: int
    limit: int


class DatasetRecordAuditLogResponse(BaseModel):
    id: int
    user_id: int | None
    changed_by_name: str | None
    action: str | None
    entity_type: str
    entity_id: int
    field_name: str
    old_value: Any | None
    new_value: Any | None
    changed_at: datetime


class DatasetRecordAuditLogListResponse(BaseModel):
    items: list[DatasetRecordAuditLogResponse]
    total: int
    skip: int
    limit: int


class DatasetColumnProfileResponse(BaseModel):
    """Profiling statistics for one worksheet column."""

    column_name: str
    column_index: int
    data_type: str

    total_values: int
    missing_count: int
    missing_percentage: float

    unique_count: int
    unique_percentage: float

    numeric_min: float | None = None
    numeric_max: float | None = None
    numeric_average: float | None = None


class DatasetSheetProfileResponse(BaseModel):
    """Complete profiling results for one worksheet."""

    sheet_id: int
    sheet_name: str

    total_rows: int
    total_columns: int

    columns: list[DatasetColumnProfileResponse]


class DatasetColumnQualityResponse(BaseModel):
    """Data quality statistics for one worksheet column."""

    column_name: str
    column_index: int
    data_type: str

    missing_count: int = 0
    invalid_count: int = 0
    duplicate_count: int = 0


class DatasetQualityIssueResponse(BaseModel):
    """One detected data quality issue."""

    check_type: Literal[
        "missing_values",
        "duplicate_rows",
        "duplicate_values",
        "invalid_numeric",
        "numeric_outliers",
    ]

    severity: Literal["error", "warning", "info"]

    column_name: str | None = None
    message: str

    affected_count: int
    affected_row_indices: list[int] = Field(default_factory=list)

    sample_values: list[Any] = Field(default_factory=list)


class DatasetSheetQualityResponse(BaseModel):
    """Complete data quality report for one worksheet."""

    sheet_id: int
    sheet_name: str

    total_rows: int
    total_columns: int

    total_issues: int
    error_count: int
    warning_count: int
    info_count: int

    results_truncated: bool = False

    columns: list[DatasetColumnQualityResponse]
    issues: list[DatasetQualityIssueResponse]


# -------------------------------------------------------------------
# Data Cleaning & Transformation schemas
# -------------------------------------------------------------------


CleaningFillValue = str | int | float | bool

CleaningTargetDataType = Literal[
    "string",
    "integer",
    "float",
    "boolean",
    "date",
    "datetime",
]


class DatasetCleaningPreviewRequest(BaseModel):
    """Describes a cleaning operation to preview on a worksheet."""

    model_config = ConfigDict(extra="forbid")

    operation: Literal[
        "trim_whitespace",
        "change_text_case",
        "replace_values",
        "fill_missing_values",
        "remove_duplicate_rows",
        "convert_data_type",
    ]

    column_names: list[str] | None = Field(
        default=None,
        max_length=100,
    )

    text_case: Literal[
        "uppercase",
        "lowercase",
        "title_case",
    ] | None = None

    find_value: str | None = Field(
        default=None,
        max_length=10_000,
    )

    replacement_value: str | None = Field(
        default=None,
        max_length=10_000,
    )

    fill_value: CleaningFillValue | None = None

    target_data_type: CleaningTargetDataType | None = None

    @field_validator("column_names")
    @classmethod
    def validate_column_names(
        cls,
        column_names: list[str] | None,
    ) -> list[str] | None:
        if column_names is None:
            return None

        if not column_names:
            raise ValueError(
                "Select at least one column or omit column_names."
            )

        if len(column_names) != len(set(column_names)):
            raise ValueError(
                "Duplicate column names are not allowed."
            )

        for column_name in column_names:
            if not column_name.strip() or len(column_name) > 255:
                raise ValueError("Invalid worksheet column name.")

        return column_names

    @model_validator(mode="after")
    def validate_operation_options(self):
        if self.operation == "change_text_case":
            if self.text_case is None:
                raise ValueError(
                    "text_case is required for change_text_case."
                )

        elif self.text_case is not None:
            raise ValueError(
                "text_case is only supported for change_text_case."
            )

        if self.operation == "replace_values":
            if self.find_value is None:
                raise ValueError(
                    "find_value is required for replace_values."
                )

            if self.replacement_value is None:
                raise ValueError(
                    "replacement_value is required for replace_values."
                )

        elif self.find_value is not None or self.replacement_value is not None:
            raise ValueError(
                "find_value and replacement_value are only "
                "supported for replace_values."
            )

        if self.operation == "fill_missing_values":
            if self.fill_value is None:
                raise ValueError(
                    "fill_value is required for fill_missing_values."
                )

            if isinstance(self.fill_value, float) and not math.isfinite(
                self.fill_value
            ):
                raise ValueError(
                    "fill_value must be a finite number."
                )

            if isinstance(self.fill_value, str) and not self.fill_value.strip():
                raise ValueError(
                    "fill_value cannot be empty or whitespace only."
                )

        elif self.fill_value is not None:
            raise ValueError(
                "fill_value is only supported for fill_missing_values."
            )

        if self.operation == "convert_data_type":
            if self.target_data_type is None:
                raise ValueError(
                    "target_data_type is required for convert_data_type."
                )

        elif self.target_data_type is not None:
            raise ValueError(
                "target_data_type is only supported for convert_data_type."
            )

        if (
            self.operation == "remove_duplicate_rows"
            and self.column_names is not None
        ):
            raise ValueError(
                "remove_duplicate_rows compares all worksheet columns. "
                "Omit column_names."
            )

        return self


class DatasetCleaningApplyRequest(DatasetCleaningPreviewRequest):
    """Confirms a preview only if the worksheet has not changed."""

    expected_fingerprint: str = Field(
        min_length=64,
        max_length=64,
    )


class DatasetCleaningChangeResponse(BaseModel):
    """One proposed cell change in a cleaning preview."""

    record_id: int
    row_index: int
    column_name: str

    old_value: Any
    new_value: Any


class DatasetDuplicateRowPreviewResponse(BaseModel):
    """A duplicate record and the earlier record that will be retained."""

    duplicate_record_id: int
    duplicate_row_index: int

    retained_record_id: int
    retained_row_index: int

    original_data: dict[str, Any]


class DatasetCleaningInvalidValueResponse(BaseModel):
    """A cell value that cannot be converted to the requested data type."""

    record_id: int
    row_index: int
    column_name: str

    original_value: Any
    reason: str


class DatasetCleaningPreviewResponse(BaseModel):
    """Preview of the changes a cleaning operation would make."""

    sheet_id: int
    sheet_name: str

    operation: Literal[
        "trim_whitespace",
        "change_text_case",
        "replace_values",
        "fill_missing_values",
        "remove_duplicate_rows",
        "convert_data_type",
    ]

    text_case: Literal[
        "uppercase",
        "lowercase",
        "title_case",
    ] | None = None

    find_value: str | None = None
    replacement_value: str | None = None
    fill_value: CleaningFillValue | None = None

    target_data_type: CleaningTargetDataType | None = None

    total_rows: int
    total_columns: int

    affected_cells: int
    affected_rows: int

    results_truncated: bool = False

    preview_fingerprint: str

    changes: list[DatasetCleaningChangeResponse]

    invalid_count: int = 0

    invalid_values: list[DatasetCleaningInvalidValueResponse] = Field(
        default_factory=list
    )

    duplicate_count: int = 0

    duplicates: list[DatasetDuplicateRowPreviewResponse] = Field(
        default_factory=list
    )


class DatasetCleaningApplyResponse(BaseModel):
    """Summary of a successfully applied cleaning operation."""

    sheet_id: int

    operation: Literal[
        "trim_whitespace",
        "change_text_case",
        "replace_values",
        "fill_missing_values",
        "remove_duplicate_rows",
        "convert_data_type",
    ]

    text_case: Literal[
        "uppercase",
        "lowercase",
        "title_case",
    ] | None = None

    find_value: str | None = None
    replacement_value: str | None = None
    fill_value: CleaningFillValue | None = None

    target_data_type: CleaningTargetDataType | None = None

    affected_cells: int
    affected_rows: int
    updated_records: int

    message: str

    deleted_records: int = 0
