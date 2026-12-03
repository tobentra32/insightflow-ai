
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


def create_user(db_session, email, department_id):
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
        name="Replace Values Test Dataset",
        original_filename="replace_values.csv",
        file_type="csv",
        storage_path=None,
        file_size=100,
        row_count=4,
        column_count=3,
        status="completed",
    )

    db_session.add(dataset)
    db_session.commit()
    db_session.refresh(dataset)

    sheet = DatasetSheet(
        dataset_id=dataset.id,
        sheet_name="Suppliers",
        sheet_index=0,
        row_count=4,
        column_count=3,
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
            column_name="consignee",
            column_index=1,
            data_type="string",
            null_count=0,
            is_unique=True,
        ),
        DatasetColumn(
            sheet_id=sheet.id,
            column_name="gross_weight",
            column_index=2,
            data_type="number",
            null_count=0,
            is_unique=True,
        ),
    ]

    records = [
        DatasetRecord(
            sheet_id=sheet.id,
            row_index=2,
            data={
                "supplier": "ABC LTD",
                "consignee": "ABC LTD",
                "gross_weight": 25000,
            },
        ),
        DatasetRecord(
            sheet_id=sheet.id,
            row_index=3,
            data={
                "supplier": "abc ltd",
                "consignee": "XYZ EXPORTS",
                "gross_weight": 27000,
            },
        ),
        DatasetRecord(
            sheet_id=sheet.id,
            row_index=4,
            data={
                "supplier": "ABC LTD SERVICES",
                "consignee": "ABC LTD",
                "gross_weight": 30000,
            },
        ),
        DatasetRecord(
            sheet_id=sheet.id,
            row_index=5,
            data={
                "supplier": None,
                "consignee": "UNKNOWN",
                "gross_weight": 32000,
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


def preview_replacement(
    client,
    sheet_id,
    *,
    find_value,
    replacement_value,
    column_names=None,
):
    return client.post(
        f"/api/sheets/{sheet_id}/clean/preview",
        json={
            "operation": "replace_values",
            "column_names": column_names,
            "find_value": find_value,
            "replacement_value": replacement_value,
        },
    )


def apply_replacement(
    client,
    sheet_id,
    fingerprint,
    *,
    find_value,
    replacement_value,
    column_names=None,
):
    return client.post(
        f"/api/sheets/{sheet_id}/clean/apply",
        json={
            "operation": "replace_values",
            "column_names": column_names,
            "find_value": find_value,
            "replacement_value": replacement_value,
            "expected_fingerprint": fingerprint,
        },
    )


def test_replace_values_preview_apply_and_audit(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Replace Values Operations",
    )

    user = create_user(
        db_session,
        "replace-apply@example.com",
        department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    # STEP 1: Preview exact-value replacement.
    preview_response = preview_replacement(
        client,
        sheet.id,
        find_value="ABC LTD",
        replacement_value="ABC LIMITED",
        column_names=["supplier"],
    )

    assert preview_response.status_code == 200

    preview = preview_response.json()

    assert preview["operation"] == "replace_values"
    assert preview["find_value"] == "ABC LTD"
    assert preview["replacement_value"] == "ABC LIMITED"

    # Only two supplier cells contain the exact matching value.
    assert preview["affected_cells"] == 1
    assert preview["affected_rows"] == 1

    assert len(preview["changes"]) == 1

    change = preview["changes"][0]

    assert change["row_index"] == 2
    assert change["column_name"] == "supplier"
    assert change["old_value"] == "ABC LTD"
    assert change["new_value"] == "ABC LIMITED"

    assert len(preview["preview_fingerprint"]) == 64

    # STEP 2: Apply the confirmed preview.
    apply_response = apply_replacement(
        client,
        sheet.id,
        preview["preview_fingerprint"],
        find_value="ABC LTD",
        replacement_value="ABC LIMITED",
        column_names=["supplier"],
    )

    assert apply_response.status_code == 200

    result = apply_response.json()

    assert result["sheet_id"] == sheet.id
    assert result["operation"] == "replace_values"
    assert result["find_value"] == "ABC LTD"
    assert result["replacement_value"] == "ABC LIMITED"
    assert result["affected_cells"] == 1
    assert result["affected_rows"] == 1
    assert result["updated_records"] == 1

    # STEP 3: Verify persisted database values.
    db_session.expire_all()

    records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    assert records[0].data["supplier"] == "ABC LIMITED"

    # Case-sensitive matching: lowercase value stays unchanged.
    assert records[1].data["supplier"] == "abc ltd"

    # Partial match stays unchanged.
    assert records[2].data["supplier"] == "ABC LTD SERVICES"

    assert records[3].data["supplier"] is None

    # Unselected columns remain unchanged.
    assert records[0].data["consignee"] == "ABC LTD"
    assert records[0].data["gross_weight"] == 25000

    # STEP 4: Verify audit history.
    audit_entries = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_type == "dataset_record",
            AuditLog.action == "cleaned",
            AuditLog.entity_id == records[0].id,
        )
        .all()
    )

    assert len(audit_entries) == 1

    audit_entry = audit_entries[0]

    assert audit_entry.record_id == records[0].id
    assert audit_entry.field_name == "supplier"
    assert audit_entry.old_value == "ABC LTD"
    assert audit_entry.new_value == "ABC LIMITED"
    assert audit_entry.user_id == user.id

    # STEP 5: Verify column metadata.
    supplier_column = (
        db_session.query(DatasetColumn)
        .filter(
            DatasetColumn.sheet_id == sheet.id,
            DatasetColumn.column_name == "supplier",
        )
        .one()
    )

    assert supplier_column.null_count == 1
    assert supplier_column.is_unique is True


def test_replace_values_supports_multiple_selected_columns(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Replace Multiple Columns",
    )

    user = create_user(
        db_session,
        "replace-columns@example.com",
        department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    preview_response = preview_replacement(
        client,
        sheet.id,
        find_value="ABC LTD",
        replacement_value="ABC LIMITED",
        column_names=["supplier", "consignee"],
    )

    assert preview_response.status_code == 200

    preview = preview_response.json()

    assert preview["affected_cells"] == 3
    assert preview["affected_rows"] == 2

    apply_response = apply_replacement(
        client,
        sheet.id,
        preview["preview_fingerprint"],
        find_value="ABC LTD",
        replacement_value="ABC LIMITED",
        column_names=["supplier", "consignee"],
    )

    assert apply_response.status_code == 200

    result = apply_response.json()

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

    assert records[0].data["supplier"] == "ABC LIMITED"
    assert records[0].data["consignee"] == "ABC LIMITED"

    assert records[2].data["supplier"] == "ABC LTD SERVICES"
    assert records[2].data["consignee"] == "ABC LIMITED"

    audit_count = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.action == "cleaned",
            AuditLog.entity_type == "dataset_record",
            AuditLog.entity_id.in_(
                [records[0].id, records[2].id]
            ),
        )
        .count()
    )

    assert audit_count == 3


def test_replace_values_supports_empty_replacement(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Replace Empty Value",
    )

    user = create_user(
        db_session,
        "replace-empty@example.com",
        department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    preview_response = preview_replacement(
        client,
        sheet.id,
        find_value="UNKNOWN",
        replacement_value="",
        column_names=["consignee"],
    )

    assert preview_response.status_code == 200

    preview = preview_response.json()

    assert preview["affected_cells"] == 1
    assert preview["changes"][0]["old_value"] == "UNKNOWN"
    assert preview["changes"][0]["new_value"] == ""

    apply_response = apply_replacement(
        client,
        sheet.id,
        preview["preview_fingerprint"],
        find_value="UNKNOWN",
        replacement_value="",
        column_names=["consignee"],
    )

    assert apply_response.status_code == 200
    assert apply_response.json()["affected_cells"] == 1

    db_session.expire_all()

    record = (
        db_session.query(DatasetRecord)
        .filter(
            DatasetRecord.sheet_id == sheet.id,
            DatasetRecord.row_index == 5,
        )
        .one()
    )

    assert record.data["consignee"] == ""

    audit_entry = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.record_id == record.id,
            AuditLog.field_name == "consignee",
            AuditLog.action == "cleaned",
        )
        .one()
    )

    assert audit_entry.old_value == "UNKNOWN"
    assert audit_entry.new_value == ""


def test_replace_values_with_no_matches_creates_no_audit_entries(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Replace No Matches",
    )

    user = create_user(
        db_session,
        "replace-no-match@example.com",
        department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    preview_response = preview_replacement(
        client,
        sheet.id,
        find_value="NOT PRESENT",
        replacement_value="REPLACED",
        column_names=["supplier"],
    )

    assert preview_response.status_code == 200

    preview = preview_response.json()

    assert preview["affected_cells"] == 0
    assert preview["affected_rows"] == 0
    assert preview["changes"] == []

    apply_response = apply_replacement(
        client,
        sheet.id,
        preview["preview_fingerprint"],
        find_value="NOT PRESENT",
        replacement_value="REPLACED",
        column_names=["supplier"],
    )

    assert apply_response.status_code == 200

    result = apply_response.json()

    assert result["affected_cells"] == 0
    assert result["affected_rows"] == 0
    assert result["updated_records"] == 0

    audit_count = (
        db_session.query(AuditLog)
        .filter(AuditLog.action == "cleaned")
        .count()
    )

    assert audit_count == 0


def test_replace_values_rejects_changed_replacement_instructions(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Replace Changed Instructions",
    )

    user = create_user(
        db_session,
        "replace-changed@example.com",
        department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    # Preview one replacement.
    preview_response = preview_replacement(
        client,
        sheet.id,
        find_value="ABC LTD",
        replacement_value="ABC LIMITED",
        column_names=["supplier"],
    )

    assert preview_response.status_code == 200

    fingerprint = preview_response.json()["preview_fingerprint"]

    # Attempt to use the same fingerprint with different instructions.
    apply_response = apply_replacement(
        client,
        sheet.id,
        fingerprint,
        find_value="ABC LTD",
        replacement_value="ABC INTERNATIONAL",
        column_names=["supplier"],
    )

    assert apply_response.status_code == 409

    assert "changed since this preview" in (
        apply_response.json()["detail"].lower()
    )

    # The original record must remain untouched.
    db_session.expire_all()

    record = (
        db_session.query(DatasetRecord)
        .filter(
            DatasetRecord.sheet_id == sheet.id,
            DatasetRecord.row_index == 2,
        )
        .one()
    )

    assert record.data["supplier"] == "ABC LTD"

    # No cleaning audit entry should have been created.
    audit_count = (
        db_session.query(AuditLog)
        .filter(AuditLog.action == "cleaned")
        .count()
    )

    assert audit_count == 0


def test_replace_values_rejects_unknown_columns(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Replace Unknown Columns",
    )

    user = create_user(
        db_session,
        "replace-unknown@example.com",
        department.id,
    )

    sheet = create_cleaning_sheet(db_session, user)

    assert login(client, user.email).status_code == 200

    response = preview_replacement(
        client,
        sheet.id,
        find_value="ABC LTD",
        replacement_value="ABC LIMITED",
        column_names=["missing_column"],
    )

    assert response.status_code == 422

    assert "Unknown worksheet columns" in (
        response.json()["detail"]
    )
