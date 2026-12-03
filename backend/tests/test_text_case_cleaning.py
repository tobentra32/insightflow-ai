
import pytest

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
        name="Text Case Test Dataset",
        original_filename="text_case.csv",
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
        sheet_name="Suppliers",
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
            column_name="supplier",
            column_index=0,
            data_type="string",
            null_count=1,
            is_unique=True,
        ),
        DatasetColumn(
            sheet_id=sheet.id,
            column_name="container_number",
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
                "supplier": "  AbC Minerals  ",
                "container_number": "cMAU1000001",
                "gross_weight": 25000,
            },
        ),
        DatasetRecord(
            sheet_id=sheet.id,
            row_index=3,
            data={
                "supplier": "ONE Logistics",
                "container_number": "CMAU1000002",
                "gross_weight": 27000,
            },
        ),
        DatasetRecord(
            sheet_id=sheet.id,
            row_index=4,
            data={
                "supplier": None,
                "container_number": "CMAU1000003",
                "gross_weight": 30000,
            },
        ),
    ]

    db_session.add_all(columns)
    db_session.add_all(records)
    db_session.commit()
    db_session.refresh(sheet)

    return sheet


def login(client, email):
    return client.post(
        "/api/auth/login",
        json={
            "email": email,
            "password": "InitialPassword123!",
        },
    )


@pytest.mark.parametrize(
    "text_case,expected_first,expected_second",
    [
        (
            "uppercase",
            "  ABC MINERALS  ",
            "ONE LOGISTICS",
        ),
        (
            "lowercase",
            "  abc minerals  ",
            "one logistics",
        ),
        (
            "title_case",
            "  Abc Minerals  ",
            "One Logistics",
        ),
    ],
)
def test_change_text_case_preview_apply_and_audit(
    client,
    db_session,
    text_case,
    expected_first,
    expected_second,
):
    department = create_department(
        db_session,
        f"Text Case {text_case}",
    )

    user = create_user(
        db_session,
        f"text-case-{text_case}@example.com",
        department.id,
    )

    sheet = create_cleaning_sheet(
        db_session,
        user,
    )

    assert login(client, user.email).status_code == 200

    # STEP 1: Generate the preview.
    preview_response = client.post(
        f"/api/sheets/{sheet.id}/clean/preview",
        json={
            "operation": "change_text_case",
            "text_case": text_case,
            "column_names": ["supplier"],
        },
    )

    assert preview_response.status_code == 200

    preview = preview_response.json()

    assert preview["operation"] == "change_text_case"
    assert preview["text_case"] == text_case
    assert preview["affected_cells"] == 2
    assert preview["affected_rows"] == 2
    assert len(preview["changes"]) == 2

    assert len(preview["preview_fingerprint"]) == 64

    # Confirm the proposed preview values.
    changes_by_row = {
        change["row_index"]: change
        for change in preview["changes"]
    }

    assert changes_by_row[2]["old_value"] == "  AbC Minerals  "
    assert changes_by_row[2]["new_value"] == expected_first

    assert changes_by_row[3]["old_value"] == "ONE Logistics"
    assert changes_by_row[3]["new_value"] == expected_second

    # STEP 2: Apply the previously previewed operation.
    apply_response = client.post(
        f"/api/sheets/{sheet.id}/clean/apply",
        json={
            "operation": "change_text_case",
            "text_case": text_case,
            "column_names": ["supplier"],
            "expected_fingerprint": preview["preview_fingerprint"],
        },
    )

    assert apply_response.status_code == 200

    result = apply_response.json()

    assert result["sheet_id"] == sheet.id
    assert result["operation"] == "change_text_case"
    assert result["text_case"] == text_case
    assert result["affected_cells"] == 2
    assert result["affected_rows"] == 2
    assert result["updated_records"] == 2

    # STEP 3: Verify actual persisted database values.
    db_session.expire_all()

    records = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index)
        .all()
    )

    assert records[0].data["supplier"] == expected_first
    assert records[1].data["supplier"] == expected_second
    assert records[2].data["supplier"] is None

    # Only the selected supplier column should be modified.
    assert records[0].data["container_number"] == "cMAU1000001"
    assert records[1].data["container_number"] == "CMAU1000002"

    assert records[0].data["gross_weight"] == 25000
    assert records[1].data["gross_weight"] == 27000

    # STEP 4: Verify audit history.
    audit_entries = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_type == "dataset_record",
            AuditLog.action == "cleaned",
            AuditLog.entity_id.in_(
                [record.id for record in records]
            ),
        )
        .all()
    )

    assert len(audit_entries) == 2

    changes_by_record = {
        entry.record_id: entry
        for entry in audit_entries
    }

    first_audit = changes_by_record[records[0].id]

    assert first_audit.field_name == "supplier"
    assert first_audit.old_value == "  AbC Minerals  "
    assert first_audit.new_value == expected_first
    assert first_audit.user_id == user.id

    second_audit = changes_by_record[records[1].id]

    assert second_audit.field_name == "supplier"
    assert second_audit.old_value == "ONE Logistics"
    assert second_audit.new_value == expected_second
    assert second_audit.user_id == user.id

    # STEP 5: Verify column metadata remains accurate.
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


def test_change_text_case_requires_text_case_option(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Text Case Missing Option",
    )

    user = create_user(
        db_session,
        "text-case-missing@example.com",
        department.id,
    )

    sheet = create_cleaning_sheet(
        db_session,
        user,
    )

    assert login(client, user.email).status_code == 200

    response = client.post(
        f"/api/sheets/{sheet.id}/clean/preview",
        json={
            "operation": "change_text_case",
            "column_names": ["supplier"],
        },
    )

    assert response.status_code == 422


def test_change_text_case_rejects_invalid_option(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Text Case Invalid Option",
    )

    user = create_user(
        db_session,
        "text-case-invalid@example.com",
        department.id,
    )

    sheet = create_cleaning_sheet(
        db_session,
        user,
    )

    assert login(client, user.email).status_code == 200

    response = client.post(
        f"/api/sheets/{sheet.id}/clean/preview",
        json={
            "operation": "change_text_case",
            "text_case": "capitalize_everything",
            "column_names": ["supplier"],
        },
    )

    assert response.status_code == 422
