
from types import SimpleNamespace

from app.services.data_quality import analyze_sheet_quality


def make_sheet():
    return SimpleNamespace(
        id=1,
        sheet_name="Quality Test Sheet",
    )


def make_column(
    name,
    index,
    data_type="string",
):
    return SimpleNamespace(
        column_name=name,
        column_index=index,
        data_type=data_type,
    )


def make_record(row_index, data):
    return SimpleNamespace(
        row_index=row_index,
        data=data,
    )


def analyze(columns, records):
    return analyze_sheet_quality(
        sheet=make_sheet(),
        columns=columns,
        records=records,
    )


def find_issue(report, check_type, column_name=None):
    return next(
        (
            issue
            for issue in report.issues
            if issue.check_type == check_type
            and issue.column_name == column_name
        ),
        None,
    )


def test_detects_missing_values():
    columns = [
        make_column("container_number", 0),
    ]

    records = [
        make_record(2, {"container_number": "CONT001"}),
        make_record(3, {"container_number": None}),
        make_record(4, {"container_number": ""}),
        make_record(5, {"container_number": "   "}),
    ]

    report = analyze(columns, records)

    issue = find_issue(
        report,
        "missing_values",
        "container_number",
    )

    assert issue is not None
    assert issue.severity == "warning"
    assert issue.affected_count == 3
    assert issue.affected_row_indices == [3, 4, 5]

    column = report.columns[0]

    assert column.missing_count == 3


def test_detects_duplicate_complete_rows():
    columns = [
        make_column("container_number", 0),
        make_column("supplier", 1),
    ]

    records = [
        make_record(
            2,
            {
                "container_number": "CONT001",
                "supplier": "Supplier A",
            },
        ),
        make_record(
            3,
            {
                "container_number": "CONT002",
                "supplier": "Supplier B",
            },
        ),
        make_record(
            4,
            {
                "container_number": "CONT001",
                "supplier": "Supplier A",
            },
        ),
    ]

    report = analyze(columns, records)

    issue = find_issue(
        report,
        "duplicate_rows",
    )

    assert issue is not None
    assert issue.severity == "error"
    assert issue.affected_count == 1
    assert issue.affected_row_indices == [4]


def test_does_not_flag_legitimate_repeated_supplier_values():
    columns = [
        make_column("container_number", 0),
        make_column("supplier", 1),
    ]

    records = [
        make_record(
            2,
            {
                "container_number": "CONT001",
                "supplier": "Supplier A",
            },
        ),
        make_record(
            3,
            {
                "container_number": "CONT002",
                "supplier": "Supplier A",
            },
        ),
        make_record(
            4,
            {
                "container_number": "CONT003",
                "supplier": "Supplier A",
            },
        ),
    ]

    report = analyze(columns, records)

    assert find_issue(
        report,
        "duplicate_rows",
    ) is None

    assert find_issue(
        report,
        "duplicate_values",
        "supplier",
    ) is None


def test_detects_invalid_numeric_values():
    columns = [
        make_column("gross_weight", 0, "number"),
    ]

    records = [
        make_record(2, {"gross_weight": 1000}),
        make_record(3, {"gross_weight": "not-a-number"}),
        make_record(4, {"gross_weight": True}),
        make_record(5, {"gross_weight": "1500.50"}),
        make_record(6, {"gross_weight": None}),
    ]

    report = analyze(columns, records)

    issue = find_issue(
        report,
        "invalid_numeric",
        "gross_weight",
    )

    assert issue is not None
    assert issue.severity == "error"
    assert issue.affected_count == 2
    assert issue.affected_row_indices == [3, 4]

    column = report.columns[0]

    assert column.invalid_count == 2
    assert column.missing_count == 1


def test_detects_numeric_outliers():
    columns = [
        make_column("gross_weight", 0, "number"),
    ]

    records = [
        make_record(2, {"gross_weight": 10}),
        make_record(3, {"gross_weight": 11}),
        make_record(4, {"gross_weight": 12}),
        make_record(5, {"gross_weight": 13}),
        make_record(6, {"gross_weight": 1000}),
    ]

    report = analyze(columns, records)

    issue = find_issue(
        report,
        "numeric_outliers",
        "gross_weight",
    )

    assert issue is not None
    assert issue.severity == "warning"
    assert issue.affected_count == 1
    assert issue.affected_row_indices == [6]


def test_uses_original_worksheet_row_indices():
    columns = [
        make_column("container_number", 0),
    ]

    records = [
        make_record(8, {"container_number": None}),
        make_record(15, {"container_number": "CONT002"}),
        make_record(27, {"container_number": ""}),
    ]

    report = analyze(columns, records)

    issue = find_issue(
        report,
        "missing_values",
        "container_number",
    )

    assert issue is not None
    assert issue.affected_row_indices == [8, 27]


def test_empty_worksheet_returns_valid_report():
    columns = [
        make_column("container_number", 0),
        make_column("gross_weight", 1, "number"),
    ]

    report = analyze(columns, [])

    assert report.sheet_id == 1
    assert report.sheet_name == "Quality Test Sheet"
    assert report.total_rows == 0
    assert report.total_columns == 2
    assert report.total_issues == 0
    assert report.error_count == 0
    assert report.warning_count == 0
    assert report.issues == []


def test_report_counts_issues_by_severity():
    columns = [
        make_column("container_number", 0),
        make_column("gross_weight", 1, "number"),
    ]

    records = [
        make_record(
            2,
            {
                "container_number": "CONT001",
                "gross_weight": 10,
            },
        ),
        make_record(
            3,
            {
                "container_number": "CONT001",
                "gross_weight": 10,
            },
        ),
        make_record(
            4,
            {
                "container_number": None,
                "gross_weight": "invalid",
            },
        ),
        make_record(
            5,
            {
                "container_number": "CONT004",
                "gross_weight": 1000,
            },
        ),
        make_record(
            6,
            {
                "container_number": "CONT005",
                "gross_weight": 11,
            },
        ),
        make_record(
            7,
            {
                "container_number": "CONT006",
                "gross_weight": 12,
            },
        ),
        make_record(
            8,
            {
                "container_number": "CONT007",
                "gross_weight": 13,
            },
        ),
    ]

    report = analyze(columns, records)

    assert report.total_issues == len(report.issues)

    assert report.error_count == sum(
        issue.severity == "error"
        for issue in report.issues
    )

    assert report.warning_count == sum(
        issue.severity == "warning"
        for issue in report.issues
    )

    assert report.info_count == 0
