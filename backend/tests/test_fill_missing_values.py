
from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.models import (
    Dataset,
    DatasetColumn,
    DatasetRecord,
    DatasetSheet,
    Department,
    User,
)
from app.models.audit_log import AuditLog


def create_department(db_session, name):
    department = Department(name=name)
    db_session.add(department)
    db_session.commit()
    db_session.refresh(department)
    return department


def create_user(
    db_session,
    email,
    department_id,
):
    user = User(
        name=email.split("@")[0],
        email=email,
        password_hash=hash_password("InitialPassword123!"),
        role="employee",
        department_id=department_id,
        is_active=True,
        must_change_password=False,
    )

    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    return user


def create_cleaning_sheet(db_session, user):
    dataset = Dataset(
        user_id=user.id,
        department_id=user.department_id,
        name="Fill Missing Test Dataset",
        original_filename="fill_missing.csv",
        file_type="csv",
        storage_path=None,
        file_size=100,
        row_count=4,
        column_count=6,
        status="completed",
    )

    db_session.add(dataset)
    db_session.commit()
    db_session.refresh(dataset)

    sheet = DatasetSheet(
        dataset_id=dataset.id,
        sheet_name="Shipment Data",
        sheet_index=0,
        row_count=4,
        column_count=6,
    )

    db_session.add(sheet)
    db_session.commit()
    db_session.refresh(sheet)

    columns = [
        DatasetColumn(
            sheet_id=sheet.id,
            column_name="supplier",
            column_index=0,
            data_type="string",
            null_count=1,
            is_unique=True,
        ),
        DatasetColumn(
            sheet_id=sheet.id,
            column_name="gross_weight",
            column_index=1,
            data_type="float",
            null_count=2,
            is_unique=True,
        ),
        DatasetColumn(
            sheet_id=sheet.id,
            column_name="is_cleared",
            column_index=2,
            data_type="boolean",
            null_count=2,
            is_unique=True,
        ),
        DatasetColumn(
            sheet_id=sheet.id,
            column_name="empty_column",
            column_index=3,
            data_type="empty",
            null_count=4,
            is_unique=False,
        ),
        DatasetColumn(
            sheet_id=sheet.id,
            column_name="container_number",
            column_index=4,
            data_type="string",
            null_count=0,
            is_unique=True,
        ),
        DatasetColumn(
            sheet_id=sheet.id,
            column_name="shipment_date",
            column_index=5,
            data_type="datetime",
            null_count=2,
            is_unique=True,
        ),
    ]

    records = [
        DatasetRecord(
            sheet_id=sheet.id,
            row_index=2,
            data={
                "supplier": None,
                "gross_weight": None,
                "is_cleared": None,
                "empty_column": None,
                "container_number": "CMAU1000001",
                "shipment_date": None,
            },
        ),
        DatasetRecord(
            sheet_id=sheet.id,
            row_index=3,
            data={
                "supplier": "",
                "gross_weight": 0.0,
                "is_cleared": False,
                "empty_column": None,
                "container_number": "CMAU1000002",
                "shipment_date": "2026-11-20T10:00:00",
            },
        ),
        DatasetRecord(
            sheet_id=sheet.id,
            row_index=4,
            data={
                "supplier": "   ",
                "gross_weight": 25.5,
                "is_cleared": True,
                "empty_column": None,
                "container_number": "CMAU1000003",
                "shipment_date": None,
            },
        ),
        DatasetRecord(
            sheet_id=sheet.id,
            row_index=5,
            data={
                "supplier": "ABC LTD",
                "gross_weight": None,
                "is_cleared": None,
                "empty_column": None,
                "container_number": "CMAU1000004",
                "shipment_date": "2026-11-23",
            },
        ),
    ]

    db_session.add_all(columns)
    db_session.add_all(records)
    db_session.commit()
    db_session.refresh(sheet)

    return sheet


def login(client: TestClient, email: str):
    return client.post(
        "/api/auth/login",
        json={
            "email": email,
            "password": "InitialPassword123!",
        },
    )


def preview_fill(
    client,
    sheet_id,
    *,
    fill_value,
    column_names=None,
):
    return client.post(
        f"/api/sheets/{sheet_id}/clean/preview",
        json={
            "operation": "fill_missing_values",
            "column_names": column_names,
            "fill_value": fill_value,
        },
    )


def apply_fill(
    client,
    sheet_id,
    fingerprint,
    *,
    fill_value,
    column_names=None,
):
    return client.post(
        f"/api/sheets/{sheet_id}/clean/apply",
        json={
            "operation": "fill_missing_values",
            "column_names": column_names,
            "fill_value": fill_value,
            "expected_fingerprint": fingerprint,
        },
    )


def get_sheet_records(db_session, sheet_id):
    return (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet_id)
        .order_by(DatasetRecord.row_index.asc())
        .all()
    )


def get_cleaning_audits(db_session, records):
    record_ids = [record.id for record in records]

    return (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_type == "dataset_record",
            AuditLog.action == "cleaned",
            AuditLog.entity_id.in_(record_ids),
        )
        .all()
    )


# ---------------------------------------------------------
# TEXT MISSING-VALUE TESTS
# ---------------------------------------------------------


def test_fill_missing_text_values_preview_apply_and_audit(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Fill Missing Text",
    )

    user = create_user(
        db_session,
        "fill-text@example.com",
        department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    # Preview the operation.
    preview_response = preview_fill(
        client,
        sheet.id,
        fill_value="Unknown",
        column_names=["supplier"],
    )

    assert preview_response.status_code == 200

    preview = preview_response.json()

    assert preview["operation"] == "fill_missing_values"
    assert preview["fill_value"] == "Unknown"

    # None, empty string and whitespace-only string are missing.
    assert preview["affected_cells"] == 3
    assert preview["affected_rows"] == 3
    assert len(preview["changes"]) == 3

    assert all(
        change["new_value"] == "Unknown"
        for change in preview["changes"]
    )

    # Apply the confirmed preview.
    apply_response = apply_fill(
        client,
        sheet.id,
        preview["preview_fingerprint"],
        fill_value="Unknown",
        column_names=["supplier"],
    )

    assert apply_response.status_code == 200

    result = apply_response.json()

    assert result["affected_cells"] == 3
    assert result["affected_rows"] == 3
    assert result["updated_records"] == 3
    assert result["fill_value"] == "Unknown"

    db_session.expire_all()

    records = get_sheet_records(db_session, sheet.id)

    assert [
        record.data["supplier"]
        for record in records
    ] == [
        "Unknown",
        "Unknown",
        "Unknown",
        "ABC LTD",
    ]

    # Verify one audit entry for each changed cell.
    audits = get_cleaning_audits(db_session, records)

    supplier_audits = [
        entry
        for entry in audits
        if entry.field_name == "supplier"
    ]

    assert len(supplier_audits) == 3

    old_values = {
        entry.old_value
        for entry in supplier_audits
    }

    assert old_values == {None, "", "   "}

    assert all(
        entry.new_value == "Unknown"
        for entry in supplier_audits
    )

    assert all(
        entry.user_id == user.id
        for entry in supplier_audits
    )

    # Verify refreshed metadata.
    supplier_column = (
        db_session.query(DatasetColumn)
        .filter(
            DatasetColumn.sheet_id == sheet.id,
            DatasetColumn.column_name == "supplier",
        )
        .one()
    )

    assert supplier_column.null_count == 0
    assert supplier_column.is_unique is False


# ---------------------------------------------------------
# NUMERIC AND BOOLEAN TESTS
# ---------------------------------------------------------


def test_fill_missing_numeric_values_preserves_zero(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Fill Missing Numeric",
    )

    user = create_user(
        db_session,
        "fill-numeric@example.com",
        department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    preview_response = preview_fill(
        client,
        sheet.id,
        fill_value=100.0,
        column_names=["gross_weight"],
    )

    assert preview_response.status_code == 200

    preview = preview_response.json()

    assert preview["affected_cells"] == 2
    assert preview["fill_value"] == 100.0

    apply_response = apply_fill(
        client,
        sheet.id,
        preview["preview_fingerprint"],
        fill_value=100.0,
        column_names=["gross_weight"],
    )

    assert apply_response.status_code == 200

    db_session.expire_all()

    records = get_sheet_records(db_session, sheet.id)

    assert [
        record.data["gross_weight"]
        for record in records
    ] == [
        100.0,
        0.0,
        25.5,
        100.0,
    ]

    audits = [
        entry
        for entry in get_cleaning_audits(db_session, records)
        if entry.field_name == "gross_weight"
    ]

    assert len(audits) == 2

    assert all(
        entry.new_value == 100.0
        for entry in audits
    )


def test_fill_missing_boolean_values_preserves_false(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Fill Missing Boolean",
    )

    user = create_user(
        db_session,
        "fill-boolean@example.com",
        department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    preview_response = preview_fill(
        client,
        sheet.id,
        fill_value=False,
        column_names=["is_cleared"],
    )

    assert preview_response.status_code == 200

    preview = preview_response.json()

    assert preview["affected_cells"] == 2

    apply_response = apply_fill(
        client,
        sheet.id,
        preview["preview_fingerprint"],
        fill_value=False,
        column_names=["is_cleared"],
    )

    assert apply_response.status_code == 200
    assert apply_response.json()["affected_cells"] == 2

    db_session.expire_all()

    records = get_sheet_records(db_session, sheet.id)

    assert [
        record.data["is_cleared"]
        for record in records
    ] == [
        False,
        False,
        True,
        False,
    ]

    audits = [
        entry
        for entry in get_cleaning_audits(db_session, records)
        if entry.field_name == "is_cleared"
    ]

    assert len(audits) == 2

    assert all(
        entry.new_value is False
        for entry in audits
    )


# ---------------------------------------------------------
# EMPTY COLUMN TEST
# ---------------------------------------------------------


def test_fill_empty_column_infers_new_data_type(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Fill Empty Column",
    )

    user = create_user(
        db_session,
        "fill-empty-column@example.com",
        department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    preview_response = preview_fill(
        client,
        sheet.id,
        fill_value=0,
        column_names=["empty_column"],
    )

    assert preview_response.status_code == 200

    preview = preview_response.json()

    assert preview["affected_cells"] == 4
    assert preview["affected_rows"] == 4

    apply_response = apply_fill(
        client,
        sheet.id,
        preview["preview_fingerprint"],
        fill_value=0,
        column_names=["empty_column"],
    )

    assert apply_response.status_code == 200

    db_session.expire_all()

    records = get_sheet_records(db_session, sheet.id)

    assert [
        record.data["empty_column"]
        for record in records
    ] == [0, 0, 0, 0]

    column = (
        db_session.query(DatasetColumn)
        .filter(
            DatasetColumn.sheet_id == sheet.id,
            DatasetColumn.column_name == "empty_column",
        )
        .one()
    )

    assert column.data_type == "integer"
    assert column.null_count == 0
    assert column.is_unique is False

    audits = [
        entry
        for entry in get_cleaning_audits(db_session, records)
        if entry.field_name == "empty_column"
    ]

    assert len(audits) == 4


# ---------------------------------------------------------
# DATETIME TESTS
# ---------------------------------------------------------


def test_fill_missing_datetime_values_with_iso_string(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Fill Missing Datetime",
    )

    user = create_user(
        db_session,
        "fill-datetime@example.com",
        department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    fill_value = "2026-12-01T09:30:00"

    preview_response = preview_fill(
        client,
        sheet.id,
        fill_value=fill_value,
        column_names=["shipment_date"],
    )

    assert preview_response.status_code == 200
    assert preview_response.json()["affected_cells"] == 2

    apply_response = apply_fill(
        client,
        sheet.id,
        preview_response.json()["preview_fingerprint"],
        fill_value=fill_value,
        column_names=["shipment_date"],
    )

    assert apply_response.status_code == 200

    db_session.expire_all()

    records = get_sheet_records(db_session, sheet.id)

    assert [
        record.data["shipment_date"]
        for record in records
    ] == [
        fill_value,
        "2026-11-20T10:00:00",
        fill_value,
        "2026-11-23",
    ]

    date_column = (
        db_session.query(DatasetColumn)
        .filter(
            DatasetColumn.sheet_id == sheet.id,
            DatasetColumn.column_name == "shipment_date",
        )
        .one()
    )

    assert date_column.data_type == "datetime"
    assert date_column.null_count == 0


def test_fill_missing_datetime_rejects_invalid_date(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Fill Invalid Datetime",
    )

    user = create_user(
        db_session,
        "fill-invalid-date@example.com",
        department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    response = preview_fill(
        client,
        sheet.id,
        fill_value="Tomorrow",
        column_names=["shipment_date"],
    )

    assert response.status_code == 422

    assert "incompatible" in (
        response.json()["detail"].lower()
    )

    db_session.expire_all()

    records = get_sheet_records(db_session, sheet.id)

    assert records[0].data["shipment_date"] is None
    assert records[2].data["shipment_date"] is None

    assert get_cleaning_audits(db_session, records) == []


# ---------------------------------------------------------
# TYPE COMPATIBILITY TESTS
# ---------------------------------------------------------


def test_fill_missing_rejects_incompatible_column_value(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Fill Incompatible Value",
    )

    user = create_user(
        db_session,
        "fill-incompatible@example.com",
        department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    # A number cannot be inserted into a string column.
    response = preview_fill(
        client,
        sheet.id,
        fill_value=0,
        column_names=["supplier"],
    )

    assert response.status_code == 422

    assert "incompatible" in (
        response.json()["detail"].lower()
    )

    db_session.expire_all()

    records = get_sheet_records(db_session, sheet.id)

    assert records[0].data["supplier"] is None
    assert records[1].data["supplier"] == ""

    assert get_cleaning_audits(db_session, records) == []


def test_fill_missing_rejects_incompatible_mixed_columns(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Fill Mixed Column Types",
    )

    user = create_user(
        db_session,
        "fill-mixed@example.com",
        department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    # Text is valid for supplier, but invalid for gross_weight.
    response = preview_fill(
        client,
        sheet.id,
        fill_value="Unknown",
        column_names=["supplier", "gross_weight"],
    )

    assert response.status_code == 422

    assert "gross_weight" in (
        response.json()["detail"]
    )

    db_session.expire_all()

    records = get_sheet_records(db_session, sheet.id)

    assert records[0].data["supplier"] is None
    assert records[0].data["gross_weight"] is None

    assert get_cleaning_audits(db_session, records) == []


# ---------------------------------------------------------
# STALE PREVIEW AND NO-OP TESTS
# ---------------------------------------------------------


def test_fill_missing_rejects_changed_fill_instructions(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Fill Changed Instructions",
    )

    user = create_user(
        db_session,
        "fill-changed@example.com",
        department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    preview_response = preview_fill(
        client,
        sheet.id,
        fill_value="Unknown",
        column_names=["supplier"],
    )

    assert preview_response.status_code == 200

    fingerprint = preview_response.json()["preview_fingerprint"]

    # Change the fill value without generating another preview.
    apply_response = apply_fill(
        client,
        sheet.id,
        fingerprint,
        fill_value="Not Available",
        column_names=["supplier"],
    )

    assert apply_response.status_code == 409

    assert "changed since this preview" in (
        apply_response.json()["detail"].lower()
    )

    db_session.expire_all()

    records = get_sheet_records(db_session, sheet.id)

    assert records[0].data["supplier"] is None

    assert get_cleaning_audits(db_session, records) == []


def test_fill_missing_with_no_missing_cells_creates_no_audit(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Fill No Missing Cells",
    )

    user = create_user(
        db_session,
        "fill-no-missing@example.com",
        department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    preview_response = preview_fill(
        client,
        sheet.id,
        fill_value="UNKNOWN",
        column_names=["container_number"],
    )

    assert preview_response.status_code == 200

    preview = preview_response.json()

    assert preview["affected_cells"] == 0
    assert preview["affected_rows"] == 0
    assert preview["changes"] == []

    apply_response = apply_fill(
        client,
        sheet.id,
        preview["preview_fingerprint"],
        fill_value="UNKNOWN",
        column_names=["container_number"],
    )

    assert apply_response.status_code == 200

    result = apply_response.json()

    assert result["affected_cells"] == 0
    assert result["affected_rows"] == 0
    assert result["updated_records"] == 0

    db_session.expire_all()

    records = get_sheet_records(db_session, sheet.id)

    assert get_cleaning_audits(db_session, records) == []


# ---------------------------------------------------------
# ACCESS CONTROL TEST
# ---------------------------------------------------------


def test_same_department_colleague_cannot_apply_fill_missing(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Fill Department Permissions",
    )

    owner = create_user(
        db_session,
        "fill-owner@example.com",
        department.id,
    )

    colleague = create_user(
        db_session,
        "fill-colleague@example.com",
        department.id,
    )

    sheet = create_cleaning_sheet(db_session, owner)

    assert login(client, colleague.email).status_code == 200

    # The colleague may preview the dataset.
    preview_response = preview_fill(
        client,
        sheet.id,
        fill_value="Unknown",
        column_names=["supplier"],
    )

    assert preview_response.status_code == 200

    # But only the original uploader or an administrator can apply.
    apply_response = apply_fill(
        client,
        sheet.id,
        preview_response.json()["preview_fingerprint"],
        fill_value="Unknown",
        column_names=["supplier"],
    )

    assert apply_response.status_code == 403

    db_session.expire_all()

    records = get_sheet_records(db_session, sheet.id)

    assert records[0].data["supplier"] is None

    assert get_cleaning_audits(db_session, records) == []
