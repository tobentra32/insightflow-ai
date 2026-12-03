import pytest

from fastapi.testclient import TestClient

from sqlalchemy.orm.attributes import flag_modified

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
    role="employee",
    department_id=None,
):
    user = User(
        name=email.split("@")[0],
        email=email,
        password_hash=hash_password("InitialPassword123!"),
        role=role,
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
        name="Cleaning Test Dataset",
        original_filename="cleaning.csv",
        file_type="csv",
        storage_path=None,
        file_size=100,
        row_count=3,
        column_count=3,
        status="completed",
    )

    db_session.add(dataset)
    db_session.commit()
    db_session.refresh(dataset)

    sheet = DatasetSheet(
        dataset_id=dataset.id,
        sheet_name="Containers",
        sheet_index=0,
        row_count=3,
        column_count=3,
    )

    db_session.add(sheet)
    db_session.commit()
    db_session.refresh(sheet)

    columns = [
        DatasetColumn(
            sheet_id=sheet.id,
            column_name="container_number",
            column_index=0,
            data_type="string",
            null_count=0,
            is_unique=True,
        ),
        DatasetColumn(
            sheet_id=sheet.id,
            column_name="supplier",
            column_index=1,
            data_type="string",
            null_count=1,
            is_unique=True,
        ),
        DatasetColumn(
            sheet_id=sheet.id,
            column_name="gross_weight",
            column_index=2,
            data_type="number",
            null_count=0,
            is_unique=False,
        ),
    ]

    records = [
        DatasetRecord(
            sheet_id=sheet.id,
            row_index=2,
            data={
                "container_number": "  CMAU1000001  ",
                "supplier": " ABC Minerals ",
                "gross_weight": 25000,
            },
        ),
        DatasetRecord(
            sheet_id=sheet.id,
            row_index=3,
            data={
                "container_number": "CMAU1000002",
                "supplier": "ABC Minerals",
                "gross_weight": 27000,
            },
        ),
        DatasetRecord(
            sheet_id=sheet.id,
            row_index=4,
            data={
                "container_number": "  ",
                "supplier": None,
                "gross_weight": 30000,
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


def preview_cleaning(client, sheet_id, column_names=None):
    return client.post(
        f"/api/sheets/{sheet_id}/clean/preview",
        json={
            "operation": "trim_whitespace",
            "column_names": column_names,
        },
    )


def apply_cleaning(
    client,
    sheet_id,
    fingerprint,
    column_names=None,
):
    return client.post(
        f"/api/sheets/{sheet_id}/clean/apply",
        json={
            "operation": "trim_whitespace",
            "column_names": column_names,
            "expected_fingerprint": fingerprint,
        },
    )


def create_duplicate_cleaning_record(db_session, sheet):
    """Create a duplicate of the worksheet's first record."""

    retained_record = (
        db_session.query(DatasetRecord)
        .filter(
            DatasetRecord.sheet_id == sheet.id,
            DatasetRecord.row_index == 2,
        )
        .one()
    )

    duplicate = DatasetRecord(
        sheet_id=sheet.id,
        row_index=5,
        data=dict(retained_record.data),
    )

    db_session.add(duplicate)

    # Keep worksheet and dataset row counts consistent.
    sheet.row_count += 1

    dataset = (
        db_session.query(Dataset)
        .filter(Dataset.id == sheet.dataset_id)
        .one()
    )
    dataset.row_count += 1

    db_session.commit()
    db_session.refresh(duplicate)

    return duplicate


def preview_duplicate_rows(client, sheet_id):
    return client.post(
        f"/api/sheets/{sheet_id}/clean/preview",
        json={
            "operation": "remove_duplicate_rows",
        },
    )


def apply_duplicate_rows(client, sheet_id, fingerprint):
    return client.post(
        f"/api/sheets/{sheet_id}/clean/apply",
        json={
            "operation": "remove_duplicate_rows",
            "expected_fingerprint": fingerprint,
        },
    )
# ---------------------------------------------------------
# PREVIEW INTEGRATION TESTS
# -------------------------------------------------


def test_trim_whitespace_preview_detects_changes(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Cleaning Operations",
    )

    user = create_user(
        db_session,
        "clean-preview@example.com",
        department_id=department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    response = preview_cleaning(client, sheet.id)

    assert response.status_code == 200

    result = response.json()

    assert result["sheet_id"] == sheet.id
    assert result["operation"] == "trim_whitespace"

    assert result["total_rows"] == 3
    assert result["total_columns"] == 3

    assert result["affected_cells"] == 3
    assert result["affected_rows"] == 2

    assert result["results_truncated"] is False

    assert len(result["preview_fingerprint"]) == 64

    changes = result["changes"]

    assert len(changes) == 3

    proposed_changes = {
        (
            change["row_index"],
            change["column_name"],
        ): (
            change["old_value"],
            change["new_value"],
        )
        for change in changes
    }

    assert proposed_changes[(2, "container_number")] == (
        "  CMAU1000001  ",
        "CMAU1000001",
    )

    assert proposed_changes[(2, "supplier")] == (
        " ABC Minerals ",
        "ABC Minerals",
    )

    assert proposed_changes[(4, "container_number")] == (
        "  ",
        "",
    )


def test_trim_whitespace_preview_supports_selected_columns(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Cleaning Selected Columns",
    )

    user = create_user(
        db_session,
        "clean-selected@example.com",
        department_id=department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    response = preview_cleaning(
        client,
        sheet.id,
        column_names=["supplier"],
    )

    assert response.status_code == 200

    result = response.json()

    assert result["affected_cells"] == 1
    assert result["affected_rows"] == 1
    assert len(result["changes"]) == 1

    change = result["changes"][0]

    assert change["column_name"] == "supplier"
    assert change["old_value"] == " ABC Minerals "
    assert change["new_value"] == "ABC Minerals"


def test_trim_whitespace_preview_rejects_unknown_columns(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Cleaning Unknown Columns",
    )

    user = create_user(
        db_session,
        "clean-unknown@example.com",
        department_id=department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    response = preview_cleaning(
        client,
        sheet.id,
        column_names=["unknown_column"],
    )

    assert response.status_code == 422
    assert "Unknown worksheet columns" in response.json()["detail"]


def test_trim_whitespace_preview_does_not_modify_records(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Cleaning No Mutation",
    )

    user = create_user(
        db_session,
        "clean-no-mutation@example.com",
        department_id=department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    original_records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    original_data = {
        record.id: dict(record.data)
        for record in original_records
    }

    assert login(client, user.email).status_code == 200

    response = preview_cleaning(client, sheet.id)

    assert response.status_code == 200

    db_session.expire_all()

    current_records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    assert len(current_records) == len(original_records)

    for record in current_records:
        assert record.data == original_data[record.id]


def test_trim_whitespace_preview_requires_authentication(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Cleaning Authentication",
    )

    user = create_user(
        db_session,
        "clean-auth@example.com",
        department_id=department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    response = preview_cleaning(client, sheet.id)

    assert response.status_code == 401


def test_employee_can_preview_same_department_dataset(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Cleaning Shared Department",
    )

    owner = create_user(
        db_session,
        "clean-owner@example.com",
        department_id=department.id,
    )

    colleague = create_user(
        db_session,
        "clean-colleague@example.com",
        department_id=department.id,
    )

    sheet = create_cleaning_sheet(db_session, owner)

    assert login(client, colleague.email).status_code == 200

    response = preview_cleaning(client, sheet.id)

    assert response.status_code == 200


def test_employee_cannot_preview_other_department_dataset(
    client,
    db_session,
):
    owner_department = create_department(
        db_session,
        "Cleaning Owner Department",
    )

    other_department = create_department(
        db_session,
        "Cleaning Other Department",
    )

    owner = create_user(
        db_session,
        "clean-cross-owner@example.com",
        department_id=owner_department.id,
    )

    other_employee = create_user(
        db_session,
        "clean-cross-employee@example.com",
        department_id=other_department.id,
    )

    sheet = create_cleaning_sheet(db_session, owner)

    assert login(client, other_employee.email).status_code == 200

    response = preview_cleaning(client, sheet.id)

    assert response.status_code == 404


# ---------------------------------------------------------
# DUPLICATE ROW PREVIEW INTEGRATION TESTS
# ---------------------------------------------------------


def test_duplicate_rows_preview_identifies_duplicate_and_retained_record(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Duplicate Preview Operations",
    )

    user = create_user(
        db_session,
        "duplicate-preview@example.com",
        department_id=department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    duplicate = create_duplicate_cleaning_record(
        db_session,
        sheet,
    )

    retained = (
        db_session.query(DatasetRecord)
        .filter(
            DatasetRecord.sheet_id == sheet.id,
            DatasetRecord.row_index == 2,
        )
        .one()
    )

    assert login(client, user.email).status_code == 200

    response = preview_duplicate_rows(client, sheet.id)

    assert response.status_code == 200

    result = response.json()

    assert result["sheet_id"] == sheet.id
    assert result["operation"] == "remove_duplicate_rows"
    assert result["total_rows"] == 4
    assert result["total_columns"] == 3

    assert result["affected_cells"] == 0
    assert result["affected_rows"] == 1
    assert result["duplicate_count"] == 1

    assert result["results_truncated"] is False
    assert len(result["preview_fingerprint"]) == 64

    assert result["changes"] == []

    assert len(result["duplicates"]) == 1

    duplicate_preview = result["duplicates"][0]

    assert duplicate_preview["duplicate_record_id"] == duplicate.id
    assert duplicate_preview["duplicate_row_index"] == 5

    assert duplicate_preview["retained_record_id"] == retained.id
    assert duplicate_preview["retained_row_index"] == 2

    assert duplicate_preview["original_data"] == dict(
        retained.data
    )


def test_duplicate_rows_preview_does_not_modify_or_delete_records(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Duplicate Preview No Mutation",
    )

    user = create_user(
        db_session,
        "duplicate-no-mutation@example.com",
        department_id=department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    duplicate = create_duplicate_cleaning_record(
        db_session,
        sheet,
    )

    original_records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    original_data = {
        record.id: dict(record.data)
        for record in original_records
    }

    original_record_ids = {
        record.id
        for record in original_records
    }

    assert len(original_records) == 4

    assert login(client, user.email).status_code == 200

    response = preview_duplicate_rows(client, sheet.id)

    assert response.status_code == 200

    db_session.expire_all()

    current_records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    assert len(current_records) == 4

    assert {
        record.id
        for record in current_records
    } == original_record_ids

    for record in current_records:
        assert record.data == original_data[record.id]

    assert (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.id == duplicate.id)
        .count()
        == 1
    )

    db_session.refresh(sheet)

    assert sheet.row_count == 4

    dataset = (
        db_session.query(Dataset)
        .filter(Dataset.id == sheet.dataset_id)
        .one()
    )

    assert dataset.row_count == 4


def test_duplicate_rows_preview_requires_authentication(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Duplicate Preview Authentication",
    )

    user = create_user(
        db_session,
        "duplicate-auth@example.com",
        department_id=department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    create_duplicate_cleaning_record(
        db_session,
        sheet,
    )

    response = preview_duplicate_rows(client, sheet.id)

    assert response.status_code == 401


def test_employee_cannot_preview_duplicates_in_other_department(
    client,
    db_session,
):
    owner_department = create_department(
        db_session,
        "Duplicate Preview Owner Department",
    )

    other_department = create_department(
        db_session,
        "Duplicate Preview Other Department",
    )

    owner = create_user(
        db_session,
        "duplicate-owner@example.com",
        department_id=owner_department.id,
    )

    other_employee = create_user(
        db_session,
        "duplicate-other@example.com",
        department_id=other_department.id,
    )

    sheet = create_cleaning_sheet(db_session, owner)

    create_duplicate_cleaning_record(
        db_session,
        sheet,
    )

    assert login(
        client,
        other_employee.email,
    ).status_code == 200

    response = preview_duplicate_rows(client, sheet.id)

    assert response.status_code == 404


# ---------------------------------------------------------
# APPLY INTEGRATION TESTS
# ---------------------------------------------------------


def test_trim_whitespace_apply_updates_records_and_audit_history(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Cleaning Apply Operations",
    )

    user = create_user(
        db_session,
        "clean-apply@example.com",
        department_id=department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    preview_response = preview_cleaning(client, sheet.id)

    assert preview_response.status_code == 200

    fingerprint = preview_response.json()["preview_fingerprint"]

    apply_response = apply_cleaning(
        client,
        sheet.id,
        fingerprint,
    )

    assert apply_response.status_code == 200

    result = apply_response.json()

    assert result["sheet_id"] == sheet.id
    assert result["operation"] == "trim_whitespace"
    assert result["affected_cells"] == 3
    assert result["affected_rows"] == 2
    assert result["updated_records"] == 2

    db_session.expire_all()

    records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    records_by_row = {
        record.row_index: record
        for record in records
    }

    assert records_by_row[2].data == {
        "container_number": "CMAU1000001",
        "supplier": "ABC Minerals",
        "gross_weight": 25000,
    }

    assert records_by_row[3].data == {
        "container_number": "CMAU1000002",
        "supplier": "ABC Minerals",
        "gross_weight": 27000,
    }

    assert records_by_row[4].data == {
        "container_number": "",
        "supplier": None,
        "gross_weight": 30000,
    }

    audit_entries = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_type == "dataset_record",
            AuditLog.entity_id.in_(
                [record.id for record in records]
            ),
        )
        .all()
    )

    assert len(audit_entries) == 3

    audit_changes = {
        (entry.record_id, entry.field_name): (
            entry.old_value,
            entry.new_value,
        )
        for entry in audit_entries
    }

    assert audit_changes[
        (records_by_row[2].id, "container_number")
    ] == (
        "  CMAU1000001  ",
        "CMAU1000001",
    )

    assert audit_changes[
        (records_by_row[2].id, "supplier")
    ] == (
        " ABC Minerals ",
        "ABC Minerals",
    )

    assert audit_changes[
        (records_by_row[4].id, "container_number")
    ] == (
        "  ",
        "",
    )

    assert all(
        entry.action == "cleaned"
        for entry in audit_entries
    )

    assert all(
        entry.user_id == user.id
        for entry in audit_entries
    )

    # Cleaning makes the first two supplier values identical.
    # Metadata must therefore report that this column is not unique.
    columns = (
        db_session.query(DatasetColumn)
        .filter(DatasetColumn.sheet_id == sheet.id)
        .all()
    )

    columns_by_name = {
        column.column_name: column
        for column in columns
    }

    supplier_column = columns_by_name["supplier"]

    assert supplier_column.null_count == 1
    assert supplier_column.is_unique is False

    # Numeric values must not be modified by whitespace cleaning.
    assert [
        record.data["gross_weight"]
        for record in records
    ] == [25000, 27000, 30000]


def test_trim_whitespace_apply_rejects_stale_preview(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Cleaning Stale Preview",
    )

    user = create_user(
        db_session,
        "clean-stale@example.com",
        department_id=department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    preview_response = preview_cleaning(client, sheet.id)

    assert preview_response.status_code == 200

    fingerprint = preview_response.json()["preview_fingerprint"]

    # Simulate another edit happening after the preview.
    record = (
        db_session.query(DatasetRecord)
        .filter(
            DatasetRecord.sheet_id == sheet.id,
            DatasetRecord.row_index == 2,
        )
        .one()
    )

    updated_data = dict(record.data)
    updated_data["supplier"] = "Manually Changed Supplier"
    record.data = updated_data

    db_session.commit()

    apply_response = apply_cleaning(
        client,
        sheet.id,
        fingerprint,
    )

    assert apply_response.status_code == 409

    assert "worksheet has changed" in (
        apply_response.json()["detail"].lower()
    )

    db_session.expire_all()

    current_record = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.id == record.id)
        .one()
    )

    # The unrelated change remains, but the old preview was not applied.
    assert current_record.data["supplier"] == (
        "Manually Changed Supplier"
    )

    assert current_record.data["container_number"] == (
        "  CMAU1000001  "
    )

    cleaning_audit_count = (
        db_session.query(AuditLog)
        .filter(AuditLog.action == "cleaned")
        .count()
    )

    assert cleaning_audit_count == 0


def test_same_department_colleague_can_preview_but_cannot_apply(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Cleaning Apply Permissions",
    )

    owner = create_user(
        db_session,
        "clean-permission-owner@example.com",
        department_id=department.id,
    )

    colleague = create_user(
        db_session,
        "clean-permission-colleague@example.com",
        department_id=department.id,
    )

    sheet = create_cleaning_sheet(db_session, owner)

    assert login(client, colleague.email).status_code == 200

    preview_response = preview_cleaning(client, sheet.id)

    assert preview_response.status_code == 200

    fingerprint = preview_response.json()["preview_fingerprint"]

    apply_response = apply_cleaning(
        client,
        sheet.id,
        fingerprint,
    )

    assert apply_response.status_code == 403

    db_session.expire_all()

    record = (
        db_session.query(DatasetRecord)
        .filter(
            DatasetRecord.sheet_id == sheet.id,
            DatasetRecord.row_index == 2,
        )
        .one()
    )

    assert record.data["container_number"] == (
        "  CMAU1000001  "
    )


def test_administrator_can_apply_trim_whitespace(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Cleaning Admin Operations",
    )

    owner = create_user(
        db_session,
        "clean-admin-owner@example.com",
        department_id=department.id,
    )

    administrator = create_user(
        db_session,
        "clean-admin@example.com",
        role="admin",
    )

    sheet = create_cleaning_sheet(db_session, owner)

    assert login(
        client,
        administrator.email,
    ).status_code == 200

    preview_response = preview_cleaning(client, sheet.id)

    assert preview_response.status_code == 200

    fingerprint = preview_response.json()["preview_fingerprint"]

    apply_response = apply_cleaning(
        client,
        sheet.id,
        fingerprint,
    )

    assert apply_response.status_code == 200
    assert apply_response.json()["affected_cells"] == 3

    db_session.expire_all()

    record = (
        db_session.query(DatasetRecord)
        .filter(
            DatasetRecord.sheet_id == sheet.id,
            DatasetRecord.row_index == 2,
        )
        .one()
    )

    assert record.data["container_number"] == "CMAU1000001"


def test_trim_whitespace_apply_with_no_changes_creates_no_audit_entries(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Cleaning No Changes",
    )

    user = create_user(
        db_session,
        "clean-no-changes@example.com",
        department_id=department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    # The numeric column contains no text values to trim.
    preview_response = preview_cleaning(
        client,
        sheet.id,
        column_names=["gross_weight"],
    )

    assert preview_response.status_code == 200

    preview_result = preview_response.json()

    assert preview_result["affected_cells"] == 0
    assert preview_result["changes"] == []

    apply_response = apply_cleaning(
        client,
        sheet.id,
        preview_result["preview_fingerprint"],
        column_names=["gross_weight"],
    )

    assert apply_response.status_code == 200

    result = apply_response.json()

    assert result["affected_cells"] == 0
    assert result["affected_rows"] == 0
    assert result["updated_records"] == 0

    assert (
        db_session.query(AuditLog)
        .filter(AuditLog.action == "cleaned")
        .count()
        == 0
    )



# ---------------------------------------------------------
# DUPLICATE ROW APPLY INTEGRATION TESTS
# ---------------------------------------------------------


def test_duplicate_rows_apply_deletes_duplicates_and_updates_metadata(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Duplicate Apply Operations",
    )

    user = create_user(
        db_session,
        "duplicate-apply@example.com",
        department_id=department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    duplicate = create_duplicate_cleaning_record(
        db_session,
        sheet,
    )

    retained = (
        db_session.query(DatasetRecord)
        .filter(
            DatasetRecord.sheet_id == sheet.id,
            DatasetRecord.row_index == 2,
        )
        .one()
    )

    original_duplicate_data = dict(duplicate.data)

    assert login(client, user.email).status_code == 200

    preview_response = preview_duplicate_rows(
        client,
        sheet.id,
    )

    assert preview_response.status_code == 200

    fingerprint = preview_response.json()["preview_fingerprint"]

    apply_response = apply_duplicate_rows(
        client,
        sheet.id,
        fingerprint,
    )

    assert apply_response.status_code == 200

    result = apply_response.json()

    assert result["sheet_id"] == sheet.id
    assert result["operation"] == "remove_duplicate_rows"
    assert result["affected_cells"] == 0
    assert result["affected_rows"] == 1
    assert result["updated_records"] == 0
    assert "1 duplicate" in result["message"].lower()

    db_session.expire_all()

    # Exactly three records should remain.
    remaining_records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    assert len(remaining_records) == 3

    remaining_ids = {
        record.id
        for record in remaining_records
    }

    assert duplicate.id not in remaining_ids
    assert retained.id in remaining_ids

    # The first occurrence must remain unchanged.
    retained_after_apply = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.id == retained.id)
        .one()
    )

    assert retained_after_apply.data == original_duplicate_data

    # Worksheet and dataset row counts must both be updated.
    sheet_after_apply = (
        db_session.query(DatasetSheet)
        .filter(DatasetSheet.id == sheet.id)
        .one()
    )

    dataset_after_apply = (
        db_session.query(Dataset)
        .filter(Dataset.id == sheet.dataset_id)
        .one()
    )

    assert sheet_after_apply.row_count == 3
    assert dataset_after_apply.row_count == 3

    # The deleted record must have a persistent audit snapshot.
    deletion_audit = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_type == "dataset_record",
            AuditLog.entity_id == duplicate.id,
            AuditLog.action == "deleted",
        )
        .one()
    )

    assert deletion_audit.user_id == user.id
    assert deletion_audit.record_id is None
    assert deletion_audit.field_name == "__record__"

    assert deletion_audit.old_value == {
        "sheet_id": sheet.id,
        "row_index": duplicate.row_index,
        "data": original_duplicate_data,
    }

    assert deletion_audit.new_value is None

    # Verify metadata was recalculated using the remaining records.
    columns = (
        db_session.query(DatasetColumn)
        .filter(DatasetColumn.sheet_id == sheet.id)
        .all()
    )

    columns_by_name = {
        column.column_name: column
        for column in columns
    }

    assert columns_by_name["container_number"].null_count == 0
    assert columns_by_name["container_number"].is_unique is True

    assert columns_by_name["supplier"].null_count == 1
    assert columns_by_name["supplier"].is_unique is True

    assert columns_by_name["gross_weight"].null_count == 0
    assert columns_by_name["gross_weight"].is_unique is True


def test_duplicate_rows_apply_rejects_stale_preview_without_deleting_records(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Duplicate Stale Preview",
    )

    user = create_user(
        db_session,
        "duplicate-stale@example.com",
        department_id=department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    duplicate = create_duplicate_cleaning_record(
        db_session,
        sheet,
    )

    assert login(client, user.email).status_code == 200

    preview_response = preview_duplicate_rows(
        client,
        sheet.id,
    )

    assert preview_response.status_code == 200

    fingerprint = preview_response.json()["preview_fingerprint"]

    # Simulate another user changing a record after the preview.
    record = (
        db_session.query(DatasetRecord)
        .filter(
            DatasetRecord.sheet_id == sheet.id,
            DatasetRecord.row_index == 2,
        )
        .one()
    )

    updated_data = dict(record.data)
    updated_data["supplier"] = "Changed After Preview"
    record.data = updated_data

    db_session.commit()

    apply_response = apply_duplicate_rows(
        client,
        sheet.id,
        fingerprint,
    )

    assert apply_response.status_code == 409

    assert "worksheet has changed" in (
        apply_response.json()["detail"].lower()
    )

    db_session.expire_all()

    # The duplicate must still exist.
    assert (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.id == duplicate.id)
        .count()
        == 1
    )

    # The unrelated change must remain.
    changed_record = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.id == record.id)
        .one()
    )

    assert changed_record.data["supplier"] == "Changed After Preview"

    # Counts must not have changed.
    sheet_after_apply = (
        db_session.query(DatasetSheet)
        .filter(DatasetSheet.id == sheet.id)
        .one()
    )

    dataset_after_apply = (
        db_session.query(Dataset)
        .filter(Dataset.id == sheet.dataset_id)
        .one()
    )

    assert sheet_after_apply.row_count == 4
    assert dataset_after_apply.row_count == 4

    # A failed operation must not create deletion audit entries.
    deletion_audits = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_type == "dataset_record",
            AuditLog.action == "deleted",
        )
        .count()
    )

    assert deletion_audits == 0


def test_same_department_colleague_can_preview_but_cannot_remove_duplicates(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Duplicate Apply Permissions",
    )

    owner = create_user(
        db_session,
        "duplicate-permission-owner@example.com",
        department_id=department.id,
    )

    colleague = create_user(
        db_session,
        "duplicate-permission-colleague@example.com",
        department_id=department.id,
    )

    sheet = create_cleaning_sheet(db_session, owner)

    duplicate = create_duplicate_cleaning_record(
        db_session,
        sheet,
    )

    assert login(client, colleague.email).status_code == 200

    preview_response = preview_duplicate_rows(
        client,
        sheet.id,
    )

    assert preview_response.status_code == 200

    fingerprint = preview_response.json()["preview_fingerprint"]

    apply_response = apply_duplicate_rows(
        client,
        sheet.id,
        fingerprint,
    )

    assert apply_response.status_code == 403

    db_session.expire_all()

    # The colleague must not have deleted the duplicate.
    assert (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.id == duplicate.id)
        .count()
        == 1
    )

    assert (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_id == duplicate.id,
            AuditLog.action == "deleted",
        )
        .count()
        == 0
    )


def test_duplicate_rows_apply_requires_authentication(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Duplicate Apply Authentication",
    )

    user = create_user(
        db_session,
        "duplicate-apply-auth@example.com",
        department_id=department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    create_duplicate_cleaning_record(
        db_session,
        sheet,
    )

    response = apply_duplicate_rows(
        client,
        sheet.id,
        "a" * 64,
    )

    assert response.status_code == 401


def preview_data_type_conversion(
    client,
    sheet_id,
    target_data_type,
    column_names=None,
):
    return client.post(
        f"/api/sheets/{sheet_id}/clean/preview",
        json={
            "operation": "convert_data_type",
            "target_data_type": target_data_type,
            "column_names": column_names,
        },
    )


def apply_data_type_conversion(
    client,
    sheet_id,
    target_data_type,
    fingerprint,
    column_names=None,
):
    return client.post(
        f"/api/sheets/{sheet_id}/clean/apply",
        json={
            "operation": "convert_data_type",
            "target_data_type": target_data_type,
            "column_names": column_names,
            "expected_fingerprint": fingerprint,
        },
    )


def test_convert_data_type_success_updates_values_metadata_and_audit(
    client,
    db_session,
):
    department = create_department(db_session, "Conversion Department")
    user = create_user(
        db_session,
        "conversion@example.com",
        department_id=department.id,
    )
    sheet = create_cleaning_sheet(db_session, user)

    records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    # Simulate numeric values originally imported as text.
    records[0].data = {
    **records[0].data,
    "gross_weight": "25000",
    }
    records[1].data = {
        **records[1].data,
        "gross_weight": "27000",
    }
    records[2].data = {
        **records[2].data,
        "gross_weight": "30000",
    }

    db_session.commit()

    login_response = login(client, user.email)
    assert login_response.status_code == 200

    preview_response = preview_data_type_conversion(
        client,
        sheet.id,
        target_data_type="integer",
        column_names=["gross_weight"],
    )

    assert preview_response.status_code == 200

    preview = preview_response.json()

    assert preview["operation"] == "convert_data_type"
    assert preview["target_data_type"] == "integer"
    assert preview["invalid_count"] == 0
    assert preview["affected_cells"] == 3
    assert preview["affected_rows"] == 3
    assert preview["preview_fingerprint"]

    # Preview must not modify the original records.
    db_session.expire_all()

    original_records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    assert [
        record.data["gross_weight"] for record in original_records
    ] == ["25000", "27000", "30000"]

    apply_response = apply_data_type_conversion(
        client,
        sheet.id,
        target_data_type="integer",
        fingerprint=preview["preview_fingerprint"],
        column_names=["gross_weight"],
    )

    assert apply_response.status_code == 200

    apply_result = apply_response.json()

    assert apply_result["operation"] == "convert_data_type"
    assert apply_result["target_data_type"] == "integer"
    assert apply_result["affected_cells"] == 3
    assert apply_result["affected_rows"] == 3

    db_session.expire_all()

    updated_records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    assert [
        record.data["gross_weight"] for record in updated_records
    ] == [25000, 27000, 30000]

    column = (
        db_session.query(DatasetColumn)
        .filter(
            DatasetColumn.sheet_id == sheet.id,
            DatasetColumn.column_name == "gross_weight",
        )
        .one()
    )

    assert column.data_type == "integer"

    column_audit = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_type == "dataset_column",
            AuditLog.entity_id == column.id,
            AuditLog.action == "data_type_converted",
        )
        .first()
    )

    assert column_audit is not None
    assert column_audit.field_name == "data_type"
    assert column_audit.old_value == "number"
    assert column_audit.new_value == "integer"

    record_audit = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_type == "dataset_record",
            AuditLog.action == "cleaned",
        )
        .first()
    )

    assert record_audit is not None


def test_convert_data_type_invalid_values_are_reported_and_not_applied(
    client,
    db_session,
):
    department = create_department(db_session, "Invalid Conversion Department")
    user = create_user(
        db_session,
        "invalid-conversion@example.com",
        department_id=department.id,
    )
    sheet = create_cleaning_sheet(db_session, user)

    records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    records[0].data = {
    **records[0].data,
    "gross_weight": "25000",
    }
    records[1].data = {
        **records[1].data,
        "gross_weight": "27000.5",
    }
    records[2].data = {
        **records[2].data,
        "gross_weight": "30000",
    }

    db_session.commit()

    login_response = login(client, user.email)
    assert login_response.status_code == 200

    preview_response = preview_data_type_conversion(
        client,
        sheet.id,
        target_data_type="integer",
        column_names=["gross_weight"],
    )

    assert preview_response.status_code == 200

    preview = preview_response.json()

    assert preview["invalid_count"] == 1
    assert len(preview["invalid_values"]) == 1

    invalid_value = preview["invalid_values"][0]

    assert invalid_value["record_id"] == records[1].id
    assert invalid_value["row_index"] == records[1].row_index
    assert invalid_value["column_name"] == "gross_weight"
    assert invalid_value["original_value"] == "27000.5"
    assert invalid_value["reason"]

    # Applying a preview with invalid values must fail.
    apply_response = apply_data_type_conversion(
        client,
        sheet.id,
        target_data_type="integer",
        fingerprint=preview["preview_fingerprint"],
        column_names=["gross_weight"],
    )

    assert apply_response.status_code == 422

    db_session.expire_all()

    unchanged_records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    assert [
        record.data["gross_weight"] for record in unchanged_records
    ] == ["25000", "27000.5", "30000"]

    column = (
        db_session.query(DatasetColumn)
        .filter(
            DatasetColumn.sheet_id == sheet.id,
            DatasetColumn.column_name == "gross_weight",
        )
        .one()
    )

    assert column.data_type == "number"

    conversion_audit_count = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_type == "dataset_column",
            AuditLog.entity_id == column.id,
            AuditLog.action == "data_type_converted",
        )
        .count()
    )

    assert conversion_audit_count == 0


def test_convert_data_type_rejects_fingerprint_for_different_target_type(
    client,
    db_session,
):
    department = create_department(db_session, "Stale Conversion Department")
    user = create_user(
        db_session,
        "stale-conversion@example.com",
        department_id=department.id,
    )
    sheet = create_cleaning_sheet(db_session, user)

    login_response = login(client, user.email)
    assert login_response.status_code == 200

    preview_response = preview_data_type_conversion(
        client,
        sheet.id,
        target_data_type="integer",
        column_names=["gross_weight"],
    )

    assert preview_response.status_code == 200

    preview = preview_response.json()

    apply_response = apply_data_type_conversion(
        client,
        sheet.id,
        target_data_type="float",
        fingerprint=preview["preview_fingerprint"],
        column_names=["gross_weight"],
    )

    assert apply_response.status_code == 409

    db_session.expire_all()

    column = (
        db_session.query(DatasetColumn)
        .filter(
            DatasetColumn.sheet_id == sheet.id,
            DatasetColumn.column_name == "gross_weight",
        )
        .one()
    )

    assert column.data_type == "number"



@pytest.mark.parametrize(
    ("target_data_type", "source_values", "expected_values"),
    [
        (
            "float",
            ["25000", "27000.5", None],
            [25000.0, 27000.5, None],
        ),
        (
            "boolean",
            ["true", "false", None],
            [True, False, None],
        ),
        (
            "date",
            ["2026-12-01", "2026-12-02", None],
            ["2026-12-01", "2026-12-02", None],
        ),
        (
            "datetime",
            [
                "2026-12-01T10:30:00",
                "2026-12-02T14:45:00",
                None,
            ],
            [
                "2026-12-01T10:30:00",
                "2026-12-02T14:45:00",
                None,
            ],
        ),
        (
            "string",
            [25000, 27000, None],
            ["25000", "27000", None],
        ),
    ],
)
def test_convert_data_type_supports_remaining_types_and_preserves_missing_values(
    client,
    db_session,
    target_data_type,
    source_values,
    expected_values,
):
    department = create_department(
        db_session,
        f"{target_data_type} Conversion Department",
    )
    user = create_user(
        db_session,
        f"{target_data_type}-conversion@example.com",
        department_id=department.id,
    )
    sheet = create_cleaning_sheet(db_session, user)

    records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    for record, source_value in zip(records, source_values):
        record.data = {
            **record.data,
            "gross_weight": source_value,
        }

    db_session.commit()

    login_response = login(client, user.email)
    assert login_response.status_code == 200

    preview_response = preview_data_type_conversion(
        client,
        sheet.id,
        target_data_type=target_data_type,
        column_names=["gross_weight"],
    )

    assert preview_response.status_code == 200

    preview = preview_response.json()

    assert preview["operation"] == "convert_data_type"
    assert preview["target_data_type"] == target_data_type
    assert preview["invalid_count"] == 0

    apply_response = apply_data_type_conversion(
        client,
        sheet.id,
        target_data_type=target_data_type,
        fingerprint=preview["preview_fingerprint"],
        column_names=["gross_weight"],
    )

    assert apply_response.status_code == 200

    db_session.expire_all()

    updated_records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    actual_values = [
        record.data["gross_weight"]
        for record in updated_records
    ]

    assert actual_values == expected_values

    column = (
        db_session.query(DatasetColumn)
        .filter(
            DatasetColumn.sheet_id == sheet.id,
            DatasetColumn.column_name == "gross_weight",
        )
        .one()
    )

    assert column.data_type == target_data_type



def test_same_department_colleague_can_preview_but_cannot_convert_data_type(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Data Type Conversion Permissions",
    )

    owner = create_user(
        db_session,
        "conversion-permission-owner@example.com",
        department_id=department.id,
    )

    colleague = create_user(
        db_session,
        "conversion-permission-colleague@example.com",
        department_id=department.id,
    )

    sheet = create_cleaning_sheet(db_session, owner)

    records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    for record, value in zip(records, ["25000", "27000", "30000"]):
        record.data = {
            **record.data,
            "gross_weight": value,
        }

    db_session.commit()

    assert login(client, colleague.email).status_code == 200

    preview_response = preview_data_type_conversion(
        client,
        sheet.id,
        target_data_type="integer",
        column_names=["gross_weight"],
    )

    assert preview_response.status_code == 200

    fingerprint = preview_response.json()["preview_fingerprint"]

    apply_response = apply_data_type_conversion(
        client,
        sheet.id,
        target_data_type="integer",
        fingerprint=fingerprint,
        column_names=["gross_weight"],
    )

    assert apply_response.status_code == 403

    db_session.expire_all()

    unchanged_records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    assert [
        record.data["gross_weight"]
        for record in unchanged_records
    ] == ["25000", "27000", "30000"]

    column = (
        db_session.query(DatasetColumn)
        .filter(
            DatasetColumn.sheet_id == sheet.id,
            DatasetColumn.column_name == "gross_weight",
        )
        .one()
    )

    assert column.data_type == "number"


def test_administrator_can_convert_data_type(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Data Type Conversion Admin",
    )

    owner = create_user(
        db_session,
        "conversion-admin-owner@example.com",
        department_id=department.id,
    )

    administrator = create_user(
        db_session,
        "conversion-admin@example.com",
        role="admin",
    )

    sheet = create_cleaning_sheet(db_session, owner)

    records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    for record, value in zip(records, ["25000", "27000", "30000"]):
        record.data = {
            **record.data,
            "gross_weight": value,
        }

    db_session.commit()

    assert login(client, administrator.email).status_code == 200

    preview_response = preview_data_type_conversion(
        client,
        sheet.id,
        target_data_type="integer",
        column_names=["gross_weight"],
    )

    assert preview_response.status_code == 200

    fingerprint = preview_response.json()["preview_fingerprint"]

    apply_response = apply_data_type_conversion(
        client,
        sheet.id,
        target_data_type="integer",
        fingerprint=fingerprint,
        column_names=["gross_weight"],
    )

    assert apply_response.status_code == 200
    assert apply_response.json()["target_data_type"] == "integer"

    db_session.expire_all()

    updated_records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    assert [
        record.data["gross_weight"]
        for record in updated_records
    ] == [25000, 27000, 30000]


@pytest.mark.parametrize(
    ("target_data_type", "invalid_value"),
    [
        ("boolean", "yes"),
        ("date", "31/12/2026"),
        ("datetime", "not-a-datetime"),
    ],
)
def test_convert_data_type_rejects_invalid_values_without_partial_changes(
    client,
    db_session,
    target_data_type,
    invalid_value,
):
    department = create_department(
        db_session,
        f"Invalid {target_data_type} Department",
    )

    user = create_user(
        db_session,
        f"invalid-{target_data_type}-value@example.com",
        department_id=department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    source_values = [
        "true" if target_data_type == "boolean" else (
            "2026-12-01" if target_data_type == "date" else (
                "2026-12-01T10:30:00"
            )
        ),
        invalid_value,
        None,
    ]

    for record, value in zip(records, source_values):
        record.data = {
            **record.data,
            "gross_weight": value,
        }

    db_session.commit()

    assert login(client, user.email).status_code == 200

    preview_response = preview_data_type_conversion(
        client,
        sheet.id,
        target_data_type=target_data_type,
        column_names=["gross_weight"],
    )

    assert preview_response.status_code == 200

    preview = preview_response.json()

    assert preview["invalid_count"] == 1
    assert len(preview["invalid_values"]) == 1
    assert preview["invalid_values"][0]["original_value"] == invalid_value
    assert preview["invalid_values"][0]["column_name"] == "gross_weight"
    assert preview["invalid_values"][0]["reason"]

    apply_response = apply_data_type_conversion(
        client,
        sheet.id,
        target_data_type=target_data_type,
        fingerprint=preview["preview_fingerprint"],
        column_names=["gross_weight"],
    )

    assert apply_response.status_code == 422

    db_session.expire_all()

    unchanged_records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    assert [
        record.data["gross_weight"]
        for record in unchanged_records
    ] == source_values

    column = (
        db_session.query(DatasetColumn)
        .filter(
            DatasetColumn.sheet_id == sheet.id,
            DatasetColumn.column_name == "gross_weight",
        )
        .one()
    )

    assert column.data_type == "number"

    column_audit_count = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_type == "dataset_column",
            AuditLog.entity_id == column.id,
            AuditLog.action == "data_type_converted",
        )
        .count()
    )

    assert column_audit_count == 0


@pytest.mark.parametrize(
    ("target_data_type", "source_values", "expected_types"),
    [
        (
            "boolean",
            [1, 0, None],
            [bool, bool, type(None)],
        ),
        (
            "float",
            [25000, 27000, None],
            [float, float, type(None)],
        ),
        (
            "integer",
            [25000.0, 27000.0, None],
            [int, int, type(None)],
        ),
    ],
)
def test_convert_data_type_preserves_target_python_types(
    client,
    db_session,
    target_data_type,
    source_values,
    expected_types,
):
    department = create_department(
        db_session,
        f"Strict {target_data_type} Department",
    )

    user = create_user(
        db_session,
        f"strict-{target_data_type}@example.com",
        department_id=department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    source_record_ids = [
        record.id
        for record, value in zip(records, source_values)
        if value is not None
    ]

    for record, value in zip(records, source_values):
        record.data = {
            **record.data,
            "gross_weight": value,
        }

        flag_modified(record, "data")

    # Commit once after preparing all source records.
    db_session.commit()
    db_session.expire_all()

    saved_source_records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    assert [
        type(record.data["gross_weight"])
        for record in saved_source_records
    ] == [type(value) for value in source_values]

    assert login(client, user.email).status_code == 200

    preview_response = preview_data_type_conversion(
        client,
        sheet.id,
        target_data_type=target_data_type,
        column_names=["gross_weight"],
    )

    assert preview_response.status_code == 200

    preview = preview_response.json()

    assert preview["invalid_count"] == 0
    assert preview["affected_cells"] == 2

    apply_response = apply_data_type_conversion(
        client,
        sheet.id,
        target_data_type=target_data_type,
        fingerprint=preview["preview_fingerprint"],
        column_names=["gross_weight"],
    )

    assert apply_response.status_code == 200

    db_session.expire_all()

    updated_records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    actual_values = [
        record.data["gross_weight"]
        for record in updated_records
    ]

    # Verify the actual Python types after database persistence.
    assert [type(value) for value in actual_values] == expected_types

    # Verify record-level audit history.
    record_audits = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_type == "dataset_record",
            AuditLog.entity_id.in_(source_record_ids),
            AuditLog.action == "cleaned",
            AuditLog.field_name == "gross_weight",
        )
        .all()
    )

    assert len(record_audits) == 2

    audits_by_record_id = {
        entry.entity_id: entry
        for entry in record_audits
    }

    for index, record_id in enumerate(source_record_ids):
        audit_entry = audits_by_record_id[record_id]

        old_value = source_values[index]
        new_value = actual_values[index]

        assert type(audit_entry.old_value) is type(old_value)
        assert audit_entry.old_value == old_value

        assert type(audit_entry.new_value) is type(new_value)
        assert audit_entry.new_value == new_value

    # Verify column metadata was also updated.
    column = (
        db_session.query(DatasetColumn)
        .filter(
            DatasetColumn.sheet_id == sheet.id,
            DatasetColumn.column_name == "gross_weight",
        )
        .one()
    )

    assert column.data_type == target_data_type