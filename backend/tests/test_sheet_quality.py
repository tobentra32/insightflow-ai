
from app.core.security import hash_password
from app.models import (
    Dataset,
    DatasetColumn,
    DatasetRecord,
    DatasetSheet,
    Department,
    User,
)


def create_department(db_session, name):
    department = Department(name=name)
    db_session.add(department)
    db_session.commit()
    db_session.refresh(department)
    return department


def create_user(
    db_session,
    email,
    role,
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


def create_dataset(db_session, user_id, department_id):
    dataset = Dataset(
        user_id=user_id,
        department_id=department_id,
        name="Quality Test Dataset",
        original_filename="quality_test.csv",
        file_type="csv",
        storage_path=None,
        file_size=100,
        row_count=7,
        column_count=3,
        status="completed",
    )

    db_session.add(dataset)
    db_session.commit()
    db_session.refresh(dataset)

    return dataset


def create_quality_sheet(db_session, dataset_id):
    sheet = DatasetSheet(
        dataset_id=dataset_id,
        sheet_name="Quality Test Sheet",
        sheet_index=0,
        row_count=7,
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
            null_count=1,
            is_unique=False,
        ),
        DatasetColumn(
            sheet_id=sheet.id,
            column_name="supplier",
            column_index=1,
            data_type="string",
            null_count=0,
            is_unique=False,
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
        {
            "container_number": "CONT001",
            "supplier": "ABC Minerals",
            "gross_weight": 10,
        },
        {
            "container_number": "CONT002",
            "supplier": "ABC Minerals",
            "gross_weight": 11,
        },
        {
            "container_number": "CONT003",
            "supplier": "XYZ Exports",
            "gross_weight": 12,
        },
        {
            "container_number": "CONT004",
            "supplier": "XYZ Exports",
            "gross_weight": 13,
        },
        {
            "container_number": "CONT005",
            "supplier": "ABC Minerals",
            "gross_weight": 1000,
        },
        {
            "container_number": None,
            "supplier": "XYZ Exports",
            "gross_weight": "heavy",
        },
        {
            "container_number": "CONT001",
            "supplier": "ABC Minerals",
            "gross_weight": 10,
        },
    ]

    db_session.add_all(columns)

    db_session.add_all([
        DatasetRecord(
            sheet_id=sheet.id,
            row_index=index + 2,
            data=record,
        )
        for index, record in enumerate(records)
    ])

    db_session.commit()

    return sheet


def login(client, email):
    return client.post(
        "/api/auth/login",
        json={
            "email": email,
            "password": "InitialPassword123!",
        },
    )


def setup_quality_sheet(
    client,
    db_session,
    email,
    department_name,
):
    department = create_department(
        db_session,
        department_name,
    )

    employee = create_user(
        db_session,
        email,
        "employee",
        department.id,
    )

    dataset = create_dataset(
        db_session,
        employee.id,
        department.id,
    )

    sheet = create_quality_sheet(
        db_session,
        dataset.id,
    )

    assert login(client, email).status_code == 200

    return sheet


def get_quality_report(client, sheet_id):
    return client.get(
        f"/api/sheets/{sheet_id}/quality"
    )


def find_issue(
    report,
    check_type,
    column_name=None,
):
    return next(
        (
            issue
            for issue in report["issues"]
            if issue["check_type"] == check_type
            and issue["column_name"] == column_name
        ),
        None,
    )


def test_quality_endpoint_returns_complete_report(
    client,
    db_session,
):
    sheet = setup_quality_sheet(
        client,
        db_session,
        "quality-complete@example.com",
        "Operations",
    )

    response = get_quality_report(
        client,
        sheet.id,
    )

    assert response.status_code == 200

    report = response.json()

    assert report["sheet_id"] == sheet.id
    assert report["sheet_name"] == "Quality Test Sheet"
    assert report["total_rows"] == 7
    assert report["total_columns"] == 3

    assert report["total_issues"] == 4
    assert report["error_count"] == 2
    assert report["warning_count"] == 2
    assert report["info_count"] == 0

    assert len(report["columns"]) == 3

    assert {
        issue["check_type"]
        for issue in report["issues"]
    } == {
        "missing_values",
        "duplicate_rows",
        "invalid_numeric",
        "numeric_outliers",
    }


def test_quality_endpoint_detects_missing_values(
    client,
    db_session,
):
    sheet = setup_quality_sheet(
        client,
        db_session,
        "quality-missing@example.com",
        "Operations",
    )

    response = get_quality_report(
        client,
        sheet.id,
    )

    assert response.status_code == 200

    report = response.json()

    issue = find_issue(
        report,
        "missing_values",
        "container_number",
    )

    assert issue is not None
    assert issue["severity"] == "warning"
    assert issue["affected_count"] == 1
    assert issue["affected_row_indices"] == [7]

    column = next(
        column
        for column in report["columns"]
        if column["column_name"] == "container_number"
    )

    assert column["missing_count"] == 1


def test_quality_endpoint_detects_duplicate_complete_rows(
    client,
    db_session,
):
    sheet = setup_quality_sheet(
        client,
        db_session,
        "quality-duplicates@example.com",
        "Operations",
    )

    response = get_quality_report(
        client,
        sheet.id,
    )

    assert response.status_code == 200

    issue = find_issue(
        response.json(),
        "duplicate_rows",
    )

    assert issue is not None
    assert issue["severity"] == "error"
    assert issue["affected_count"] == 1

    # Excel row 8 duplicates Excel row 2.
    assert issue["affected_row_indices"] == [8]


def test_quality_endpoint_does_not_flag_repeated_supplier_names(
    client,
    db_session,
):
    sheet = setup_quality_sheet(
        client,
        db_session,
        "quality-suppliers@example.com",
        "Operations",
    )

    response = get_quality_report(
        client,
        sheet.id,
    )

    assert response.status_code == 200

    report = response.json()

    assert find_issue(
        report,
        "duplicate_values",
        "supplier",
    ) is None

    # The repeated supplier names do not create duplicate-row issues
    # unless the entire row is identical.
    duplicate_issue = find_issue(
        report,
        "duplicate_rows",
    )

    assert duplicate_issue is not None
    assert duplicate_issue["affected_count"] == 1


def test_quality_endpoint_detects_invalid_numeric_values(
    client,
    db_session,
):
    sheet = setup_quality_sheet(
        client,
        db_session,
        "quality-numeric@example.com",
        "Operations",
    )

    response = get_quality_report(
        client,
        sheet.id,
    )

    assert response.status_code == 200

    report = response.json()

    issue = find_issue(
        report,
        "invalid_numeric",
        "gross_weight",
    )

    assert issue is not None
    assert issue["severity"] == "error"
    assert issue["affected_count"] == 1
    assert issue["affected_row_indices"] == [7]


def test_quality_endpoint_detects_numeric_outliers(
    client,
    db_session,
):
    sheet = setup_quality_sheet(
        client,
        db_session,
        "quality-outliers@example.com",
        "Operations",
    )

    response = get_quality_report(
        client,
        sheet.id,
    )

    assert response.status_code == 200

    issue = find_issue(
        response.json(),
        "numeric_outliers",
        "gross_weight",
    )

    assert issue is not None
    assert issue["severity"] == "warning"
    assert issue["affected_count"] == 1
    assert issue["affected_row_indices"] == [6]


def test_quality_endpoint_requires_authentication(
    client,
    db_session,
):
    department = create_department(
        db_session,
        "Operations",
    )

    employee = create_user(
        db_session,
        "quality-unauth@example.com",
        "employee",
        department.id,
    )

    dataset = create_dataset(
        db_session,
        employee.id,
        department.id,
    )

    sheet = create_quality_sheet(
        db_session,
        dataset.id,
    )

    response = get_quality_report(
        client,
        sheet.id,
    )

    assert response.status_code == 401


def test_employee_cannot_access_another_department_quality_report(
    client,
    db_session,
):
    operations = create_department(
        db_session,
        "Operations",
    )

    shipping = create_department(
        db_session,
        "Shipping",
    )

    operations_user = create_user(
        db_session,
        "quality-operations@example.com",
        "employee",
        operations.id,
    )

    shipping_user = create_user(
        db_session,
        "quality-shipping@example.com",
        "employee",
        shipping.id,
    )

    dataset = create_dataset(
        db_session,
        shipping_user.id,
        shipping.id,
    )

    sheet = create_quality_sheet(
        db_session,
        dataset.id,
    )

    assert login(
        client,
        operations_user.email,
    ).status_code == 200

    response = get_quality_report(
        client,
        sheet.id,
    )

    assert response.status_code == 404


def test_quality_endpoint_does_not_modify_database_records_or_metadata(
    client,
    db_session,
):
    sheet = setup_quality_sheet(
        client,
        db_session,
        "quality-readonly@example.com",
        "Operations",
    )

    records_before = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index.asc())
        .all()
    )

    columns_before = (
        db_session.query(DatasetColumn)
        .filter(DatasetColumn.sheet_id == sheet.id)
        .order_by(DatasetColumn.column_index.asc())
        .all()
    )

    original_record_data = [
        dict(record.data)
        for record in records_before
    ]

    original_column_metadata = [
        (
            column.column_name,
            column.null_count,
            column.is_unique,
        )
        for column in columns_before
    ]

    response = get_quality_report(
        client,
        sheet.id,
    )

    assert response.status_code == 200

    db_session.expire_all()

    records_after = (
        db_session.query(DatasetRecord)
        .filter(DatasetRecord.sheet_id == sheet.id)
        .order_by(DatasetRecord.row_index.asc())
        .all()
    )

    columns_after = (
        db_session.query(DatasetColumn)
        .filter(DatasetColumn.sheet_id == sheet.id)
        .order_by(DatasetColumn.column_index.asc())
        .all()
    )

    assert [
        dict(record.data)
        for record in records_after
    ] == original_record_data

    assert [
        (
            column.column_name,
            column.null_count,
            column.is_unique,
        )
        for column in columns_after
    ] == original_column_metadata
