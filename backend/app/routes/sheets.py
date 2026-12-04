import json
from decimal import Decimal, InvalidOperation
from typing import Any

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    status,
)
from sqlalchemy import Numeric, and_, case, cast, func
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.core.dependencies import get_current_user
from app.core.permissions import (
    get_accessible_sheet,
    require_dataset_editor,
)
from app.database import get_db
from app.models.dataset_column import DatasetColumn
from app.models.dataset_sheet import DatasetSheet
from app.models.record import DatasetRecord
from app.models.user import User

from app.schemas.dataset import (
    DatasetColumnProfileResponse,
    DatasetSheetProfileResponse,
    DatasetSheetQualityResponse,
    DatasetCleaningPreviewRequest,
    DatasetCleaningPreviewResponse,
    DatasetCleaningApplyRequest,
    DatasetCleaningApplyResponse,
    DatasetColumnResponse,
    DatasetRecordAuditLogListResponse,
    DatasetRecordAuditLogResponse,
    DatasetRecordListResponse,
    DatasetRecordResponse,
    DatasetRecordUpdateRequest,
    DatasetBulkRecordUpdateRequest,
    DatasetBulkRecordUpdateResponse,
)
from app.services.audit import record_audit_changes
from app.services.audit_history import get_audit_history
from app.services.data_quality import analyze_sheet_quality
from app.services.data_cleaning import (
    StaleCleaningPreviewError,
    apply_change_text_case,
    apply_convert_data_type,
    apply_fill_missing_values,
    apply_remove_duplicate_rows,
    apply_replace_values,
    apply_trim_whitespace,
    preview_change_text_case,
    preview_convert_data_type,
    preview_fill_missing_values,
    preview_remove_duplicate_rows,
    preview_replace_values,
    preview_trim_whitespace,
)

router = APIRouter(
    prefix="/api/sheets",
    tags=["Sheets"],
)


# Numeric text is deliberately bounded to avoid PostgreSQL NUMERIC
# conversion errors caused by excessively large values or exponents.
NUMERIC_PATTERN = (
    r"^[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)"
    r"(?:[eE][+-]?[0-9]{1,4})?$"
)

MAX_NUMERIC_TEXT_LENGTH = 1000
MAX_NUMERIC_DIGITS = 1000
MAX_NUMERIC_EXPONENT = 11000

NUMERIC_DATA_TYPES = {
    "number",
    "numeric",
    "integer",
    "int",
    "float",
    "decimal",
    "double",
}

SUPPORTED_OPERATORS = {
    "eq",
    "ne",
    "contains",
    "gt",
    "gte",
    "lt",
    "lte",
    "isnull",
}

MAX_FILTERS = 20


def _validate_numeric_value(value: Any) -> Decimal:
    """Convert a filter value to a bounded, finite Decimal."""

    if isinstance(value, bool):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Numeric filters require a numeric value.",
        )

    try:
        number = Decimal(str(value))

        if not number.is_finite():
            raise InvalidOperation

        decimal_tuple = number.as_tuple()

        if len(decimal_tuple.digits) > MAX_NUMERIC_DIGITS:
            raise InvalidOperation

        if abs(decimal_tuple.exponent) > MAX_NUMERIC_EXPONENT:
            raise InvalidOperation

        if abs(number.adjusted()) > MAX_NUMERIC_EXPONENT:
            raise InvalidOperation

        return number

    except (InvalidOperation, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Numeric comparison filters require "
                "a valid finite number within the supported range."
            ),
        )


def _numeric_value_expression(value_expression):
    """
    Safely convert numeric-looking text into PostgreSQL NUMERIC.

    Both the numeric pattern and maximum text length must match
    before PostgreSQL attempts the cast.
    """

    is_safe_numeric = and_(
        func.length(value_expression) <= MAX_NUMERIC_TEXT_LENGTH,
        value_expression.op("~")(NUMERIC_PATTERN),
    )

    return case(
        (
            is_safe_numeric,
            cast(value_expression, Numeric),
        ),
        else_=None,
    )


def parse_filters(
    filters: str | None,
) -> dict[str, dict[str, Any]]:
    """Parse and validate the JSON filter parameter."""

    if filters is None:
        return {}

    try:
        parsed = json.loads(filters)
    except json.JSONDecodeError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Filters must contain valid JSON.",
        )

    if not isinstance(parsed, dict):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Filters must be a JSON object.",
        )

    if len(parsed) > MAX_FILTERS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"A maximum of {MAX_FILTERS} filters is allowed.",
        )

    validated = {}

    for column_name, conditions in parsed.items():
        if (
            not isinstance(column_name, str)
            or not column_name.strip()
            or len(column_name) > 255
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid filter column name.",
            )

        if not isinstance(conditions, dict) or not conditions:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invalid conditions for column '{column_name}'.",
            )

        for operator, value in conditions.items():
            if operator not in SUPPORTED_OPERATORS:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Unsupported filter operator: {operator}.",
                )

            if operator == "contains":
                if not isinstance(value, str) or len(value) > 500:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail=(
                            "The contains operator requires a string "
                            "of at most 500 characters."
                        ),
                    )

            elif operator == "isnull":
                if not isinstance(value, bool):
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail="The isnull operator requires a boolean.",
                    )

            elif operator in {"gt", "gte", "lt", "lte"}:
                _validate_numeric_value(value)

            elif isinstance(value, (dict, list)):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Filter values must be simple values.",
                )

        validated[column_name] = conditions

    return validated


def apply_record_filters(
    query,
    filters: dict[str, dict[str, Any]],
):
    """Apply validated filters against PostgreSQL JSONB data."""

    for column_name, conditions in filters.items():
        value_expression = DatasetRecord.data[column_name].astext

        for operator, expected_value in conditions.items():
            if operator == "eq":
                if expected_value is None:
                    query = query.filter(value_expression.is_(None))
                    continue

                expected = (
                    str(expected_value).lower()
                    if isinstance(expected_value, bool)
                    else str(expected_value)
                )

                query = query.filter(value_expression == expected)

            elif operator == "ne":
                if expected_value is None:
                    query = query.filter(value_expression.isnot(None))
                    continue

                expected = (
                    str(expected_value).lower()
                    if isinstance(expected_value, bool)
                    else str(expected_value)
                )

                query = query.filter(
                    value_expression.isnot(None),
                    value_expression != expected,
                )

            elif operator == "contains":
                query = query.filter(
                    func.lower(value_expression).contains(
                        expected_value.lower(),
                        autoescape=True,
                    )
                )

            elif operator == "isnull":
                if expected_value:
                    query = query.filter(value_expression.is_(None))
                else:
                    query = query.filter(value_expression.isnot(None))

            elif operator in {"gt", "gte", "lt", "lte"}:
                numeric_expression = _numeric_value_expression(value_expression)

                expected = _validate_numeric_value(expected_value)

                if operator == "gt":
                    query = query.filter(numeric_expression > expected)

                elif operator == "gte":
                    query = query.filter(numeric_expression >= expected)

                elif operator == "lt":
                    query = query.filter(numeric_expression < expected)

                elif operator == "lte":
                    query = query.filter(numeric_expression <= expected)

    return query


def refresh_column_metadata(
    db: Session,
    *,
    sheet_id: int,
    column: DatasetColumn,
) -> None:
    """Recalculate null and uniqueness metadata after a cell is edited."""

    value_expression = DatasetRecord.data[column.column_name].astext

    total_count, non_null_count, distinct_count = (
        db.query(
            func.count(DatasetRecord.id),
            func.count(value_expression),
            func.count(func.distinct(value_expression)),
        )
        .filter(DatasetRecord.sheet_id == sheet_id)
        .one()
    )

    column.null_count = total_count - non_null_count
    column.is_unique = non_null_count > 0 and distinct_count == non_null_count


def apply_record_sorting(
    query,
    sort_column: DatasetColumn | None,
    sort_order: str,
):
    """
    Sort records using the worksheet column's declared data type.

    Invalid numeric values sort as NULL rather than causing a
    database conversion error. NULL values are placed last.

    Record ID provides a final deterministic tie-breaker.
    """

    if sort_column is None:
        return query.order_by(
            DatasetRecord.row_index.asc(),
            DatasetRecord.id.asc(),
        )

    value_expression = DatasetRecord.data[sort_column.column_name].astext

    data_type = (sort_column.data_type or "").strip().lower()

    if data_type in NUMERIC_DATA_TYPES:
        sort_expression = _numeric_value_expression(value_expression)
    else:
        sort_expression = func.lower(value_expression)

    if sort_order == "desc":
        ordering = sort_expression.desc().nullslast()
    else:
        ordering = sort_expression.asc().nullslast()

    return query.order_by(
        ordering,
        DatasetRecord.row_index.asc(),
        DatasetRecord.id.asc(),
    )


@router.get(
    "/{sheet_id}/columns",
    response_model=list[DatasetColumnResponse],
)
def get_sheet_columns(
    sheet_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve columns only if the parent dataset is accessible."""

    get_accessible_sheet(
        db=db,
        sheet_id=sheet_id,
        current_user=current_user,
    )

    return (
        db.query(DatasetColumn)
        .filter(DatasetColumn.sheet_id == sheet_id)
        .order_by(DatasetColumn.column_index.asc())
        .all()
    )


@router.get(
    "/{sheet_id}/profile",
    response_model=DatasetSheetProfileResponse,
)
def get_sheet_profile(
    sheet_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Calculate profiling statistics for every column in a worksheet."""

    # Check that the current user is allowed to access this worksheet.
    sheet, _ = get_accessible_sheet(
        db=db,
        sheet_id=sheet_id,
        current_user=current_user,
    )

    # Retrieve columns in their original worksheet order.
    columns = (
        db.query(DatasetColumn)
        .filter(DatasetColumn.sheet_id == sheet_id)
        .order_by(DatasetColumn.column_index.asc())
        .all()
    )

    # Count the total number of records in this worksheet.
    total_rows = (
        db.query(func.count(DatasetRecord.id))
        .filter(DatasetRecord.sheet_id == sheet_id)
        .scalar()
        or 0
    )

    column_profiles = []

    for column in columns:
        value_expression = DatasetRecord.data[column.column_name].astext

        # Treat NULL and empty or whitespace-only strings as missing.
        is_missing = value_expression.is_(None) | (func.trim(value_expression) == "")

        # Count missing and distinct non-missing values.
        missing_expression = case(
            (is_missing, 1),
            else_=0,
        )

        distinct_expression = case(
            (~is_missing, value_expression),
            else_=None,
        )

        missing_count, unique_count = (
            db.query(
                func.coalesce(
                    func.sum(missing_expression),
                    0,
                ),
                func.count(func.distinct(distinct_expression)),
            )
            .filter(DatasetRecord.sheet_id == sheet_id)
            .one()
        )

        missing_count = int(missing_count or 0)
        unique_count = int(unique_count or 0)

        non_missing_count = total_rows - missing_count

        missing_percentage = (
            (missing_count / total_rows) * 100 if total_rows > 0 else 0.0
        )

        unique_percentage = (
            (unique_count / non_missing_count) * 100 if non_missing_count > 0 else 0.0
        )

        numeric_min = None
        numeric_max = None
        numeric_average = None

        # Calculate numerical statistics only for numeric columns.
        data_type = (column.data_type or "").strip().lower()

        if data_type in NUMERIC_DATA_TYPES:
            numeric_expression = _numeric_value_expression(value_expression)

            numeric_min, numeric_max, numeric_average = (
                db.query(
                    func.min(numeric_expression),
                    func.max(numeric_expression),
                    func.avg(numeric_expression),
                )
                .filter(DatasetRecord.sheet_id == sheet_id)
                .one()
            )

            numeric_min = float(numeric_min) if numeric_min is not None else None

            numeric_max = float(numeric_max) if numeric_max is not None else None

            numeric_average = (
                float(numeric_average) if numeric_average is not None else None
            )

        column_profiles.append(
            DatasetColumnProfileResponse(
                column_name=column.column_name,
                column_index=column.column_index,
                data_type=column.data_type,
                total_values=total_rows,
                missing_count=missing_count,
                missing_percentage=round(missing_percentage, 2),
                unique_count=unique_count,
                unique_percentage=round(unique_percentage, 2),
                numeric_min=numeric_min,
                numeric_max=numeric_max,
                numeric_average=numeric_average,
            )
        )

    return DatasetSheetProfileResponse(
        sheet_id=sheet.id,
        sheet_name=sheet.sheet_name,
        total_rows=total_rows,
        total_columns=len(columns),
        columns=column_profiles,
    )


@router.get(
    "/{sheet_id}/quality",
    response_model=DatasetSheetQualityResponse,
)
def get_sheet_quality(
    sheet_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Analyze worksheet data quality.

    The endpoint checks missing values, duplicate rows,
    invalid numeric values, and potential numeric outliers.

    It does not modify worksheet records or metadata.
    """

    # Step 1: Verify that the current user can access this worksheet.
    sheet, _ = get_accessible_sheet(
        db=db,
        sheet_id=sheet_id,
        current_user=current_user,
    )

    # Step 2: Retrieve worksheet columns in their original order.
    columns = (
        db.query(DatasetColumn)
        .filter(DatasetColumn.sheet_id == sheet_id)
        .order_by(DatasetColumn.column_index.asc())
        .all()
    )

    # Step 3: Retrieve all records in a predictable order.
    records = (
        db.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet_id)
        .order_by(
            DatasetRecord.row_index.asc(),
            DatasetRecord.id.asc(),
        )
        .all()
    )

    # Step 4: Pass the worksheet data to the quality service.
    return analyze_sheet_quality(
        sheet=sheet,
        columns=columns,
        records=records,
    )


@router.get(
    "/{sheet_id}/records",
    response_model=DatasetRecordListResponse,
)
def get_sheet_records(
    sheet_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    filters: str | None = Query(default=None),
    sort_by: str | None = Query(default=None, min_length=1, max_length=255),
    sort_order: str = Query(
        default="asc",
        pattern="^(asc|desc)$",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Retrieve worksheet records with filtering, sorting and pagination.

    Filtering and sorting happen in PostgreSQL before pagination.
    """

    sheet, _ = get_accessible_sheet(
        db=db,
        sheet_id=sheet_id,
        current_user=current_user,
    )

    parsed_filters = parse_filters(filters)

    requested_columns = set(parsed_filters.keys())

    if sort_by is not None:
        requested_columns.add(sort_by)

    available_columns = {}

    if requested_columns:
        columns = (
            db.query(DatasetColumn).filter(DatasetColumn.sheet_id == sheet_id).all()
        )

        available_columns = {column.column_name: column for column in columns}

        invalid_columns = requested_columns - set(available_columns.keys())

        if invalid_columns:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": (
                        "One or more requested columns do not exist in this worksheet."
                    ),
                    "invalid_columns": sorted(invalid_columns),
                },
            )

    sort_column = available_columns.get(sort_by) if sort_by is not None else None

    query = db.query(DatasetRecord).filter(DatasetRecord.sheet_id == sheet.id)

    query = apply_record_filters(
        query,
        parsed_filters,
    )

    total_records = query.count()

    query = apply_record_sorting(
        query,
        sort_column,
        sort_order,
    )

    offset = (page - 1) * page_size

    records = query.offset(offset).limit(page_size).all()

    total_pages = (total_records + page_size - 1) // page_size

    return {
        "data": records,
        "pagination": {
            "total_records": total_records,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
        },
    }



@router.post(
    "/{sheet_id}/records/bulk-update",
    response_model=DatasetBulkRecordUpdateResponse,
)
def bulk_update_sheet_records(
    sheet_id: int,
    payload: DatasetBulkRecordUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Apply the same cell changes to multiple records in one transaction.

    Employees may edit only datasets they originally uploaded.
    Administrators may edit datasets across departments.

    All requested records and columns are validated before any
    modifications are made. Record changes, metadata updates, and
    audit entries are committed together.
    """

    sheet, dataset = get_accessible_sheet(
        db=db,
        sheet_id=sheet_id,
        current_user=current_user,
    )

    require_dataset_editor(dataset, current_user)

    try:
        # Lock all requested records in a consistent order. This prevents
        # concurrent bulk edits from modifying the same records simultaneously.
        records = (
            db.query(DatasetRecord)
            .filter(
                DatasetRecord.sheet_id == sheet.id,
                DatasetRecord.id.in_(payload.record_ids),
            )
            .order_by(DatasetRecord.id.asc())
            .with_for_update()
            .all()
        )

        # Do not reveal whether an individual missing record belongs to
        # another worksheet. Reject the entire request without editing anything.
        if len(records) != len(payload.record_ids):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more records were not found in this worksheet.",
            )

        # Lock worksheet column metadata in a consistent order.
        columns = (
            db.query(DatasetColumn)
            .filter(DatasetColumn.sheet_id == sheet.id)
            .order_by(DatasetColumn.id.asc())
            .with_for_update()
            .all()
        )

        available_columns = {
            column.column_name: column for column in columns
        }

        requested_column_names = set(payload.changes)
        invalid_columns = requested_column_names - set(available_columns)

        if invalid_columns:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": (
                        "One or more columns do not exist in this worksheet."
                    ),
                    "invalid_columns": sorted(invalid_columns),
                },
            )

        updated_record_ids: list[int] = []
        updated_cell_count = 0
        affected_column_names: set[str] = set()

        # Store each record's changes separately so that its audit history
        # retains the correct old and new values.
        record_audit_entries: list[
            tuple[int, dict[str, tuple[Any, Any]]]
        ] = []

        for record in records:
            updated_data = dict(record.data or {})
            audit_changes: dict[str, tuple[Any, Any]] = {}

            for column_name, new_value in payload.changes.items():
                old_value = updated_data.get(column_name)

                # Compare both type and value. For example, 1 -> True is
                # a genuine change even though Python considers them equal.
                if type(old_value) is type(new_value) and old_value == new_value:
                    continue

                audit_changes[column_name] = (old_value, new_value)
                updated_data[column_name] = new_value

            if not audit_changes:
                continue

            record.data = updated_data

            # Explicitly mark JSONB as modified so type-only changes are
            # persisted reliably by SQLAlchemy.
            flag_modified(record, "data")

            updated_record_ids.append(record.id)
            updated_cell_count += len(audit_changes)

            affected_column_names.update(audit_changes.keys())

            record_audit_entries.append(
                (record.id, audit_changes)
            )

        if updated_record_ids:
            # Persist JSONB edits before recalculating worksheet metadata.
            db.flush()

            # Refresh each affected column only once, regardless of how
            # many records were changed.
            for column_name in sorted(affected_column_names):
                refresh_column_metadata(
                    db,
                    sheet_id=sheet.id,
                    column=available_columns[column_name],
                )

            # Create audit entries for every changed cell in every record.
            for record_id, audit_changes in record_audit_entries:
                record_audit_changes(
                    db,
                    user_id=current_user.id,
                    entity_type="dataset_record",
                    entity_id=record_id,
                    action="updated",
                    record_id=record_id,
                    changes=audit_changes,
                )

        # One commit for all record changes, metadata updates, and audit logs.
        db.commit()

        return DatasetBulkRecordUpdateResponse(
            sheet_id=sheet.id,
            requested_count=len(payload.record_ids),
            updated_record_count=len(updated_record_ids),
            unchanged_record_count=(
                len(payload.record_ids) - len(updated_record_ids)
            ),
            updated_cell_count=updated_cell_count,
            updated_record_ids=updated_record_ids,
        )

    except Exception:
        # If validation, persistence, metadata refresh, auditing, or commit
        # fails, roll back the entire transaction.
        db.rollback()
        raise



@router.patch(
    "/{sheet_id}/records/{record_id}",
    response_model=DatasetRecordResponse,
)
def update_sheet_record(
    sheet_id: int,
    record_id: int,
    payload: DatasetRecordUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update selected cells in one record and audit every changed value.

    Employees may edit only datasets they originally uploaded. Administrators
    may edit datasets across departments. Other worksheet columns and record
    metadata are not accepted from the request.
    """

    sheet, dataset = get_accessible_sheet(
        db=db,
        sheet_id=sheet_id,
        current_user=current_user,
    )

    require_dataset_editor(dataset, current_user)

    record = (
        db.query(DatasetRecord)
        .filter(
            DatasetRecord.id == record_id,
            DatasetRecord.sheet_id == sheet.id,
        )
        .with_for_update()
        .first()
    )

    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Record not found in this worksheet.",
        )

    columns = db.query(DatasetColumn).filter(DatasetColumn.sheet_id == sheet.id).all()
    available_columns = {column.column_name: column for column in columns}

    requested_column_names = set(payload.changes)
    invalid_columns = requested_column_names - set(available_columns)

    if invalid_columns:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": "One or more columns do not exist in this worksheet.",
                "invalid_columns": sorted(invalid_columns),
            },
        )

    updated_data = dict(record.data)
    audit_changes = {}

    for column_name, new_value in payload.changes.items():
        old_value = updated_data.get(column_name)

        if old_value == new_value:
            continue

        audit_changes[column_name] = (old_value, new_value)
        updated_data[column_name] = new_value

    if audit_changes:
        record.data = updated_data

        # Persist the edited JSONB value within the current transaction before
        # calculating metadata, so the aggregate query includes this edit.
        db.flush()

        # Lock affected column metadata in a consistent order. This prevents
        # concurrent edits to different records from overwriting each other's
        # null-count or uniqueness calculations with stale results.
        locked_columns = (
            db.query(DatasetColumn)
            .filter(
                DatasetColumn.sheet_id == sheet.id,
                DatasetColumn.column_name.in_(audit_changes.keys()),
            )
            .order_by(DatasetColumn.id.asc())
            .with_for_update()
            .all()
        )
        locked_columns_by_name = {
            column.column_name: column for column in locked_columns
        }

        for column_name in sorted(audit_changes):
            refresh_column_metadata(
                db,
                sheet_id=sheet.id,
                column=locked_columns_by_name[column_name],
            )

        record_audit_changes(
            db,
            user_id=current_user.id,
            entity_type="dataset_record",
            entity_id=record.id,
            action="updated",
            record_id=record.id,
            changes=audit_changes,
        )

        db.commit()
        db.refresh(record)

    return record


@router.post(
    "/{sheet_id}/clean/preview",
    response_model=DatasetCleaningPreviewResponse,
)
def preview_sheet_cleaning(
    sheet_id: int,
    payload: DatasetCleaningPreviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Preview a cleaning operation without modifying worksheet data."""

    sheet, _ = get_accessible_sheet(
        db=db,
        sheet_id=sheet_id,
        current_user=current_user,
    )

    columns = (
        db.query(DatasetColumn)
        .filter(DatasetColumn.sheet_id == sheet.id)
        .order_by(DatasetColumn.column_index.asc())
        .all()
    )

    records = (
        db.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index.asc())
        .all()
    )

    try:
        if payload.operation == "trim_whitespace":
            return preview_trim_whitespace(
                sheet=sheet,
                columns=columns,
                records=records,
                selected_column_names=payload.column_names,
            )

        if payload.operation == "change_text_case":
            return preview_change_text_case(
                sheet=sheet,
                columns=columns,
                records=records,
                text_case=payload.text_case,
                selected_column_names=payload.column_names,
            )

        if payload.operation == "replace_values":
            return preview_replace_values(
                sheet=sheet,
                columns=columns,
                records=records,
                find_value=payload.find_value,
                replacement_value=payload.replacement_value,
                selected_column_names=payload.column_names,
            )

        if payload.operation == "fill_missing_values":
            return preview_fill_missing_values(
                sheet=sheet,
                columns=columns,
                records=records,
                fill_value=payload.fill_value,
                selected_column_names=payload.column_names,
            )

        if payload.operation == "remove_duplicate_rows":
            return preview_remove_duplicate_rows(
                sheet=sheet,
                columns=columns,
                records=records,
            )

        if payload.operation == "convert_data_type":
            return preview_convert_data_type(
                sheet=sheet,
                columns=columns,
                records=records,
                target_data_type=payload.target_data_type,
                selected_column_names=payload.column_names,
            )

        raise ValueError("Unsupported cleaning operation.")

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.post(
    "/{sheet_id}/clean/apply",
    response_model=DatasetCleaningApplyResponse,
)
def apply_sheet_cleaning(
    sheet_id: int,
    payload: DatasetCleaningApplyRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Apply a previously previewed cleaning operation.

    Only the original dataset uploader or an administrator
    may apply changes.

    Worksheet records and column metadata are locked to protect
    against concurrent modifications.
    """

    sheet, dataset = get_accessible_sheet(
        db=db,
        sheet_id=sheet_id,
        current_user=current_user,
    )

    require_dataset_editor(dataset, current_user)

    try:
        # Duplicate removal changes the dataset-wide row count.
        # Lock the dataset to prevent concurrent row-count updates
        # from overwriting one another.
        if payload.operation == "remove_duplicate_rows":
            db.refresh(dataset, with_for_update=True)

        # Lock the worksheet first.
        locked_sheet = (
            db.query(DatasetSheet)
            .filter(DatasetSheet.id == sheet.id)
            .with_for_update()
            .populate_existing()
            .first()
        )

        if locked_sheet is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Worksheet not found.",
            )

        # Lock records in a deterministic order.
        records = (
            db.query(DatasetRecord)
            .filter(DatasetRecord.sheet_id == locked_sheet.id)
            .order_by(DatasetRecord.id.asc())
            .with_for_update()
            .populate_existing()
            .all()
        )

        # Lock column metadata in a deterministic order.
        columns = (
            db.query(DatasetColumn)
            .filter(DatasetColumn.sheet_id == locked_sheet.id)
            .order_by(DatasetColumn.id.asc())
            .with_for_update()
            .populate_existing()
            .all()
        )

        if payload.operation == "trim_whitespace":
            result = apply_trim_whitespace(
                db,
                sheet=locked_sheet,
                columns=columns,
                records=records,
                selected_column_names=payload.column_names,
                expected_fingerprint=payload.expected_fingerprint,
                user_id=current_user.id,
            )

        elif payload.operation == "change_text_case":
            result = apply_change_text_case(
                db,
                sheet=locked_sheet,
                columns=columns,
                records=records,
                selected_column_names=payload.column_names,
                expected_fingerprint=payload.expected_fingerprint,
                user_id=current_user.id,
                text_case=payload.text_case,
            )

        elif payload.operation == "replace_values":
            result = apply_replace_values(
                db,
                sheet=locked_sheet,
                columns=columns,
                records=records,
                selected_column_names=payload.column_names,
                expected_fingerprint=payload.expected_fingerprint,
                user_id=current_user.id,
                find_value=payload.find_value,
                replacement_value=payload.replacement_value,
            )

        elif payload.operation == "fill_missing_values":
            result = apply_fill_missing_values(
                db,
                sheet=locked_sheet,
                columns=columns,
                records=records,
                selected_column_names=payload.column_names,
                expected_fingerprint=payload.expected_fingerprint,
                user_id=current_user.id,
                fill_value=payload.fill_value,
            )

        elif payload.operation == "remove_duplicate_rows":
            result = apply_remove_duplicate_rows(
                db,
                sheet=locked_sheet,
                columns=columns,
                records=records,
                expected_fingerprint=payload.expected_fingerprint,
                user_id=current_user.id,
            )

        elif payload.operation == "convert_data_type":
            result = apply_convert_data_type(
                db,
                sheet=locked_sheet,
                columns=columns,
                records=records,
                selected_column_names=payload.column_names,
                expected_fingerprint=payload.expected_fingerprint,
                user_id=current_user.id,
                target_data_type=payload.target_data_type,
            )

        else:
            raise ValueError("Unsupported cleaning operation.")

            # Update row counts when duplicate records have been deleted.
        if payload.operation == "remove_duplicate_rows":
            deleted_count = result["deleted_records"]

            locked_sheet.row_count -= deleted_count
            dataset.row_count -= deleted_count

        # Persist record changes and deletions before recalculating
        # column metadata.
        db.flush()

        locked_columns_by_name = {column.column_name: column for column in columns}

        if payload.operation == "remove_duplicate_rows":
            # Deleting records can change missing-value counts and
            # uniqueness statistics for every worksheet column.
            for column in columns:
                refresh_column_metadata(
                    db,
                    sheet_id=locked_sheet.id,
                    column=column,
                )

        else:
            for column_name in result["changed_column_names"]:
                refresh_column_metadata(
                    db,
                    sheet_id=locked_sheet.id,
                    column=locked_columns_by_name[column_name],
                )

        # Commit record changes, audit history and metadata together.
        db.commit()

    except StaleCleaningPreviewError as exc:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    except ValueError as exc:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    except Exception:
        db.rollback()
        raise

    if payload.operation == "trim_whitespace":
        message = "Whitespace trimming applied successfully."

    elif payload.operation == "change_text_case":
        messages = {
            "uppercase": "Uppercase conversion applied successfully.",
            "lowercase": "Lowercase conversion applied successfully.",
            "title_case": "Title case conversion applied successfully.",
        }
        message = messages[payload.text_case]

    elif payload.operation == "replace_values":
        message = "Exact value replacement applied successfully."

    elif payload.operation == "fill_missing_values":
        message = "Missing values filled successfully."

    elif payload.operation == "convert_data_type":
        message = (
            f"Successfully converted the selected column(s) "
            f"to {payload.target_data_type}."
        )

    else:
        message = f"Successfully removed {result['deleted_records']} duplicate row(s)."

    return DatasetCleaningApplyResponse(
        sheet_id=locked_sheet.id,
        operation=payload.operation,
        text_case=payload.text_case,
        find_value=payload.find_value,
        replacement_value=payload.replacement_value,
        fill_value=payload.fill_value,
        target_data_type=payload.target_data_type,
        affected_cells=result["affected_cells"],
        affected_rows=result["affected_rows"],
        updated_records=result["updated_records"],
        message=message,
    )


@router.get(
    "/{sheet_id}/records/{record_id}/audit-logs",
    response_model=DatasetRecordAuditLogListResponse,
)
def get_sheet_record_audit_logs(
    sheet_id: int,
    record_id: int,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve the change history for one record in an accessible sheet."""

    sheet, _ = get_accessible_sheet(
        db=db,
        sheet_id=sheet_id,
        current_user=current_user,
    )

    record = (
        db.query(DatasetRecord)
        .filter(
            DatasetRecord.id == record_id,
            DatasetRecord.sheet_id == sheet.id,
        )
        .first()
    )

    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Record not found in this worksheet.",
        )

    history = get_audit_history(
        db,
        entity_type="dataset_record",
        entity_id=record.id,
        skip=skip,
        limit=limit,
    )

    return DatasetRecordAuditLogListResponse(
        items=[DatasetRecordAuditLogResponse(**item) for item in history.items],
        total=history.total,
        skip=skip,
        limit=limit,
    )
