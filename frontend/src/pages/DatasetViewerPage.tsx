import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import DashboardLayout from "../components/DashboardLayout";
import SheetQualityPanel from "../components/SheetQualityPanel";
import SheetCleaningPanel from "../components/SheetCleaningPanel";
import SheetRecordAuditHistory from "../components/SheetRecordAuditHistory";
import SheetBulkEditPanel from "../components/SheetBulkEditPanel";

import {
  useDataset,
  useDatasetSheets,
  useSheetColumns,
  useSheetProfile,
  useSheetRecords,
  useUpdateSheetRecord,
} from "../hooks/useDatasets";

import type {
  RecordFilterOperator,
  SheetRecordFilters,
} from "../api/datasets";

interface DraftFilter {
  id: number;
  column: string;
  operator: RecordFilterOperator;
  value: string;
}

const FILTER_OPERATORS: {
  value: RecordFilterOperator;
  label: string;
}[] = [
    { value: "eq", label: "Equals" },
    { value: "ne", label: "Does not equal" },
    { value: "contains", label: "Contains text" },
    { value: "gt", label: "Greater than" },
    { value: "gte", label: "Greater than or equal" },
    { value: "lt", label: "Less than" },
    { value: "lte", label: "Less than or equal" },
    { value: "isnull", label: "Is empty / not empty" },
  ];

function getErrorMessage(error: unknown): string {
  if (error && typeof error === "object") {
    const apiError = error as {
      message?: string;
      response?: {
        data?: {
          detail?: unknown;
          message?: unknown;
        };
      };
    };

    const detail = apiError.response?.data?.detail;
    const apiMessage = apiError.response?.data?.message;

    if (typeof detail === "string") return detail;
    if (typeof apiMessage === "string") return apiMessage;
    if (typeof apiError.message === "string") return apiError.message;
  }

  return "An unexpected error occurred.";
}

function formatCellValue(value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return "—";
  }

  if (typeof value === "object") {
    try {
      return JSON.stringify(value);
    } catch {
      return "[Unable to display value]";
    }
  }

  return String(value);
}

function formatEditValue(value: unknown): string {
  if (value === null || value === undefined) {
    return "";
  }

  if (typeof value === "object") {
    return JSON.stringify(value);
  }

  return String(value);
}

function formatProfileNumber(value: number | null): string {
  if (value === null || !Number.isFinite(value)) {
    return "—";
  }

  return value.toLocaleString(undefined, {
    maximumFractionDigits: 4,
  });
}

function formatPercentage(value: number): string {
  if (!Number.isFinite(value)) {
    return "—";
  }

  return `${value.toFixed(2)}%`;
}

function parseEditedValue(
  editedValue: string,
  originalValue: unknown,
): unknown {
  if (originalValue === null || originalValue === undefined) {
    return editedValue === "" ? null : editedValue;
  }

  if (typeof originalValue === "number") {
    if (editedValue.trim() === "") {
      return null;
    }

    const parsed = Number(editedValue);

    if (!Number.isFinite(parsed)) {
      throw new Error("Please enter a valid number.");
    }

    return parsed;
  }

  if (typeof originalValue === "boolean") {
    const normalized = editedValue.trim().toLowerCase();

    if (normalized === "true") return true;
    if (normalized === "false") return false;

    throw new Error('Boolean values must be either "true" or "false".');
  }

  if (typeof originalValue === "object") {
    if (editedValue.trim() === "") {
      return null;
    }

    try {
      return JSON.parse(editedValue);
    } catch {
      throw new Error("Please enter valid JSON.");
    }
  }

  return editedValue;
}

export default function DatasetViewerPage() {
  const { datasetId: datasetIdParam } = useParams();

  const datasetId = Number(datasetIdParam);
  const isValidDatasetId =
    Number.isInteger(datasetId) && datasetId > 0;

  const [selectedSheetId, setSelectedSheetId] =
    useState<number | null>(null);

  const [page, setPage] = useState(1);
  const pageSize = 25;

  const [sortBy, setSortBy] = useState<string | null>(null);
  const [sortOrder, setSortOrder] = useState<"asc" | "desc">("asc");

  const [editingRecordId, setEditingRecordId] =
    useState<number | null>(null);

  const [selectedRecordIds, setSelectedRecordIds] =
    useState<number[]>([]);

  const [auditRecord, setAuditRecord] = useState<{
    id: number;
    rowIndex: number;
  } | null>(null);

  const [editValues, setEditValues] = useState<
    Record<string, string>
  >({});

  const [editError, setEditError] = useState<string | null>(null);
  const [editSuccess, setEditSuccess] = useState<string | null>(null);

  // Draft filters are edited locally and are not sent to the API yet.
  const [draftFilters, setDraftFilters] = useState<DraftFilter[]>([]);

  // Applied filters are sent to the backend when records are retrieved.
  const [appliedFilters, setAppliedFilters] =
    useState<SheetRecordFilters>({});

  const [filterError, setFilterError] = useState<string | null>(null);

  const [nextFilterId, setNextFilterId] = useState(1);

  const updateRecordMutation = useUpdateSheetRecord();

  const datasetQuery = useDataset(
    isValidDatasetId ? datasetId : 0,
  );

  const sheetsQuery = useDatasetSheets(
    isValidDatasetId ? datasetId : 0,
  );

  const sheets = sheetsQuery.data ?? [];

  const selectedSheet =
    sheets.find((sheet) => sheet.id === selectedSheetId) ??
    sheets[0] ??
    null;

  const sheetId = selectedSheet?.id ?? 0;

  const columnsQuery = useSheetColumns(sheetId);

  const columns = [...(columnsQuery.data ?? [])].sort(
    (a, b) => a.column_index - b.column_index,
  );

  // Retrieve profiling statistics for the selected worksheet.
  const profileQuery = useSheetProfile(sheetId);

  const profile = profileQuery.data;

  const missingCells =
    profile?.columns.reduce(
      (total, column) => total + column.missing_count,
      0,
    ) ?? 0;

  const totalCells =
    profile?.columns.reduce(
      (total, column) => total + column.total_values,
      0,
    ) ?? 0;

  const missingPercentage =
    totalCells > 0 ? (missingCells / totalCells) * 100 : 0;

  const recordsQuery = useSheetRecords(
    sheetId,
    page,
    pageSize,
    sortBy,
    sortOrder,
    appliedFilters,
  );

  const records = recordsQuery.data?.data ?? [];
  const pagination = recordsQuery.data?.pagination;

  function clearBulkSelection() {
    setSelectedRecordIds([]);
  }

  function handleToggleRecordSelection(
    recordId: number,
    checked: boolean,
  ) {
    setSelectedRecordIds((current) => {
      if (checked) {
        return current.includes(recordId)
          ? current
          : [...current, recordId];
      }

      return current.filter((id) => id !== recordId);
    });
  }

  function cancelEditing() {
    setEditingRecordId(null);
    setEditValues({});
    setEditError(null);
  }

  function handleSheetChange(nextSheetId: number) {
    cancelEditing();
    clearBulkSelection();
    setEditSuccess(null);
    setSelectedSheetId(nextSheetId);
    setPage(1);
    setSortBy(null);
    setSortOrder("asc");
    setDraftFilters([]);
    setAppliedFilters({});
    setFilterError(null);
  }

  function handleSort(columnName: string) {
    cancelEditing();
    clearBulkSelection();
    setEditSuccess(null);

    if (sortBy === columnName) {
      setSortOrder((current) =>
        current === "asc" ? "desc" : "asc",
      );
    } else {
      setSortBy(columnName);
      setSortOrder("asc");
    }

    setPage(1);
  }

  function handleSortSelection(value: string) {
    if (value === "") {
      clearBulkSelection();
      setSortBy(null);
      setSortOrder("asc");
      setPage(1);
      return;
    }

    handleSort(value);
  }

  function handleAddFilter() {
    if (columns.length === 0) return;

    setDraftFilters((current) => [
      ...current,
      {
        id: nextFilterId,
        column: columns[0].column_name,
        operator: "contains",
        value: "",
      },
    ]);

    setNextFilterId((current) => current + 1);
    setFilterError(null);
  }

  function handleDraftFilterChange(
    filterId: number,
    field: keyof Omit<DraftFilter, "id">,
    value: string,
  ) {
    setDraftFilters((current) =>
      current.map((filter) => {
        if (filter.id !== filterId) return filter;

        if (field === "operator") {
          const operator = value as RecordFilterOperator;

          return {
            ...filter,
            operator,
            value: operator === "isnull" ? "true" : "",
          };
        }

        return {
          ...filter,
          [field]: value,
        };
      }),
    );

    setFilterError(null);
  }

  function handleRemoveDraftFilter(filterId: number) {
    setDraftFilters((current) =>
      current.filter((filter) => filter.id !== filterId),
    );

    setFilterError(null);
  }

  function buildFilters(): SheetRecordFilters {
    const result: SheetRecordFilters = {};
    const usedConditions = new Set<string>();

    for (const filter of draftFilters) {
      if (!filter.column) {
        throw new Error("Please select a column for every filter.");
      }

      if (
        filter.operator !== "isnull" &&
        filter.value.trim() === ""
      ) {
        throw new Error(
          `Please enter a value for the filter on "${filter.column}".`,
        );
      }

      const conditionKey = `${filter.column}::${filter.operator}`;

      if (usedConditions.has(conditionKey)) {
        throw new Error(
          `You have added the same "${filter.operator}" condition more than once for "${filter.column}".`,
        );
      }

      usedConditions.add(conditionKey);

      let value: string | number | boolean;

      if (filter.operator === "isnull") {
        value = filter.value === "true";
      } else if (
        ["gt", "gte", "lt", "lte"].includes(filter.operator)
      ) {
        const parsed = Number(filter.value);

        if (
          filter.value.trim() === "" ||
          !Number.isFinite(parsed)
        ) {
          throw new Error(
            `"${filter.column}" requires a valid finite number for this comparison.`,
          );
        }

        value = parsed;
      } else {
        value = filter.value;
      }

      if (!result[filter.column]) {
        result[filter.column] = {};
      }

      result[filter.column][filter.operator] = value;
    }

    return result;
  }

  function handleApplyFilters() {
    try {
      const filters = buildFilters();

      cancelEditing();
      clearBulkSelection();
      setEditSuccess(null);
      setAppliedFilters(filters);
      setPage(1);
      setFilterError(null);
    } catch (error) {
      setFilterError(
        error instanceof Error
          ? error.message
          : "Unable to apply filters.",
      );
    }
  }

  function handleClearFilters() {
    cancelEditing();
    clearBulkSelection();
    setEditSuccess(null);
    setDraftFilters([]);
    setAppliedFilters({});
    setFilterError(null);
    setPage(1);
  }

  function handleStartEditing(recordId: number) {
    clearBulkSelection();

    const record = records.find((item) => item.id === recordId);

    if (!record) return;

    setEditingRecordId(recordId);

    setEditValues(
      Object.fromEntries(
        columns.map((column) => [
          column.column_name,
          formatEditValue(record.data[column.column_name]),
        ]),
      ),
    );

    setEditError(null);
    setEditSuccess(null);
  }

  function handleEditValueChange(
    columnName: string,
    value: string,
  ) {
    setEditValues((current) => ({
      ...current,
      [columnName]: value,
    }));
  }

  async function handleSaveRecord(recordId: number) {
    const record = records.find((item) => item.id === recordId);

    if (!record) {
      setEditError("The selected record could not be found.");
      return;
    }

    setEditError(null);
    setEditSuccess(null);

    try {
      const changes: Record<string, unknown> = {};

      for (const column of columns) {
        const columnName = column.column_name;
        const originalValue = record.data[columnName];
        const editedValue = editValues[columnName] ?? "";

        const parsedValue = parseEditedValue(
          editedValue,
          originalValue,
        );

        if (
          JSON.stringify(parsedValue) !==
          JSON.stringify(originalValue)
        ) {
          changes[columnName] = parsedValue;
        }
      }

      if (Object.keys(changes).length === 0) {
        setEditError("No changes were made to this record.");
        return;
      }

      await updateRecordMutation.mutateAsync({
        sheetId,
        recordId,
        data: { changes },
      });

      setEditingRecordId(null);
      setEditValues({});
      setEditSuccess(
        `Record ${record.row_index} was updated successfully.`,
      );
    } catch (error) {
      setEditError(getErrorMessage(error));
    }
  }

  if (!isValidDatasetId) {
    return (
      <DashboardLayout title="Dataset Viewer">
        <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-700">
          Invalid dataset ID.
        </div>
      </DashboardLayout>
    );
  }

  if (datasetQuery.isPending || sheetsQuery.isPending) {
    return (
      <DashboardLayout title="Dataset Viewer">
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
          Loading dataset...
        </div>
      </DashboardLayout>
    );
  }

  if (datasetQuery.isError || sheetsQuery.isError) {
    return (
      <DashboardLayout title="Dataset Viewer">
        <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-700">
          {getErrorMessage(datasetQuery.error ?? sheetsQuery.error)}
        </div>
      </DashboardLayout>
    );
  }

  const dataset = datasetQuery.data;

  if (!dataset) {
    return (
      <DashboardLayout title="Dataset Viewer">
        <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-700">
          Dataset not found.
        </div>
      </DashboardLayout>
    );
  }

  const totalSheets = sheets.length;

  const totalRows = sheets.reduce(
    (total, sheet) => total + sheet.row_count,
    0,
  );

  const totalColumns = sheets.reduce(
    (total, sheet) => total + sheet.column_count,
    0,
  );

  const activeFilterCount = Object.values(appliedFilters).reduce(
    (total, conditions) => total + Object.keys(conditions ?? {}).length,
    0,
  );

  return (
    <DashboardLayout title="Dataset Viewer">
      <div className="min-w-0 space-y-6">
        {/* Dataset heading */}
        <div className="flex min-w-0 flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0">
            <Link
              to="/datasets"
              className="text-sm font-medium text-blue-600 hover:text-blue-700"
            >
              ← Back to datasets
            </Link>

            <h2 className="mt-2 break-words text-2xl font-bold text-slate-900 sm:text-3xl">
              {dataset.name}
            </h2>

            <p className="mt-1 break-all text-sm text-slate-500">
              {dataset.original_filename}
            </p>
          </div>
        </div>

        {/* Dataset statistics */}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 sm:gap-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4 sm:p-5">
            <p className="text-sm font-medium text-slate-500">
              Worksheets
            </p>
            <p className="mt-2 text-2xl font-bold text-slate-900">
              {totalSheets}
            </p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4 sm:p-5">
            <p className="text-sm font-medium text-slate-500">
              Total rows
            </p>
            <p className="mt-2 text-2xl font-bold text-slate-900">
              {totalRows.toLocaleString()}
            </p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4 sm:p-5">
            <p className="text-sm font-medium text-slate-500">
              Total columns
            </p>
            <p className="mt-2 text-2xl font-bold text-slate-900">
              {totalColumns.toLocaleString()}
            </p>
          </div>
        </div>

        {/* Worksheet selection */}
        <section className="min-w-0 rounded-xl border border-slate-200 bg-white p-4 sm:p-5">
          <div className="mb-4">
            <h3 className="text-lg font-semibold text-slate-900">
              Worksheets
            </h3>

            <p className="mt-1 text-sm text-slate-500">
              Select a worksheet to view its records.
            </p>
          </div>

          {sheets.length === 0 ? (
            <p className="text-sm text-slate-500">
              This dataset has no worksheets.
            </p>
          ) : (
            <div className="flex flex-wrap gap-2">
              {sheets.map((sheet) => {
                const isSelected = sheet.id === sheetId;

                return (
                  <button
                    key={sheet.id}
                    type="button"
                    onClick={() => handleSheetChange(sheet.id)}
                    className={`max-w-full rounded-lg px-4 py-2.5 text-sm font-medium transition ${isSelected
                      ? "bg-blue-600 text-white"
                      : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                      }`}
                  >
                    <span className="break-words">
                      {sheet.sheet_name}
                    </span>
                  </button>
                );
              })}
            </div>
          )}
        </section>

        {/* Worksheet records */}
        {selectedSheet && (
          <section className="min-w-0 rounded-xl border border-slate-200 bg-white p-4 sm:p-5">
            <div className="mb-5 flex min-w-0 flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
              <div className="min-w-0">
                <h3 className="break-words text-lg font-semibold text-slate-900">
                  {selectedSheet.sheet_name}
                </h3>

                <p className="mt-1 text-sm text-slate-500">
                  {selectedSheet.row_count.toLocaleString()} rows ·{" "}
                  {selectedSheet.column_count.toLocaleString()} columns
                </p>
              </div>

              {sortBy && (
                <div className="rounded-lg bg-blue-50 px-3 py-2 text-sm text-blue-800">
                  Sorted by <strong>{sortBy}</strong>{" "}
                  ({sortOrder === "asc" ? "ascending" : "descending"})
                </div>
              )}
            </div>

            {/* Data profiling */}
            <section className="mb-6 rounded-xl border border-slate-200 bg-white p-4 sm:p-5">
              <div className="mb-4">
                <h4 className="text-base font-semibold text-slate-900">
                  Data Profile
                </h4>
                <p className="mt-1 text-sm text-slate-500">
                  A summary of data quality and column statistics for this worksheet.
                </p>
              </div>

              {profileQuery.isPending ? (
                <div className="rounded-lg bg-slate-50 px-4 py-8 text-center text-sm text-slate-500">
                  Calculating worksheet profile...
                </div>
              ) : profileQuery.isError ? (
                <div
                  role="alert"
                  className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700"
                >
                  Unable to load the data profile:{" "}
                  {getErrorMessage(profileQuery.error)}
                </div>
              ) : profile ? (
                <>
                  {/* Profile summary cards */}
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
                    <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
                      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                        Total rows
                      </p>
                      <p className="mt-2 text-2xl font-bold text-slate-900">
                        {profile.total_rows.toLocaleString()}
                      </p>
                    </div>

                    <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
                      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                        Total columns
                      </p>
                      <p className="mt-2 text-2xl font-bold text-slate-900">
                        {profile.total_columns.toLocaleString()}
                      </p>
                    </div>

                    <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
                      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                        Missing cells
                      </p>
                      <p className="mt-2 text-2xl font-bold text-slate-900">
                        {missingCells.toLocaleString()}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">
                        {formatPercentage(missingPercentage)} of all cells
                      </p>
                    </div>

                    <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
                      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                        Non-missing cells
                      </p>
                      <p className="mt-2 text-2xl font-bold text-slate-900">
                        {(totalCells - missingCells).toLocaleString()}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">
                        {formatPercentage(100 - missingPercentage)} of all cells
                      </p>
                    </div>
                  </div>

                  {/* Per-column profile table */}
                  <div className="mt-5">
                    <h5 className="mb-3 text-sm font-semibold text-slate-800">
                      Column statistics
                    </h5>

                    {profile.columns.length === 0 ? (
                      <p className="rounded-lg bg-slate-50 p-4 text-sm text-slate-500">
                        No column statistics are available for this worksheet.
                      </p>
                    ) : (
                      <div className="max-w-full overflow-x-auto rounded-lg border border-slate-200">
                        <table className="w-full min-w-[1050px] border-collapse text-left text-sm">
                          <thead>
                            <tr className="bg-slate-50">
                              <th className="border-b border-slate-200 px-4 py-3 font-semibold text-slate-600">
                                Column
                              </th>
                              <th className="border-b border-slate-200 px-4 py-3 font-semibold text-slate-600">
                                Data type
                              </th>
                              <th className="border-b border-slate-200 px-4 py-3 text-right font-semibold text-slate-600">
                                Missing
                              </th>
                              <th className="border-b border-slate-200 px-4 py-3 text-right font-semibold text-slate-600">
                                Missing %
                              </th>
                              <th className="border-b border-slate-200 px-4 py-3 text-right font-semibold text-slate-600">
                                Distinct values
                              </th>
                              <th className="border-b border-slate-200 px-4 py-3 text-right font-semibold text-slate-600">
                                Distinct %
                              </th>
                              <th className="border-b border-slate-200 px-4 py-3 text-right font-semibold text-slate-600">
                                Minimum
                              </th>
                              <th className="border-b border-slate-200 px-4 py-3 text-right font-semibold text-slate-600">
                                Maximum
                              </th>
                              <th className="border-b border-slate-200 px-4 py-3 text-right font-semibold text-slate-600">
                                Average
                              </th>
                            </tr>
                          </thead>

                          <tbody>
                            {profile.columns.map((column) => {
                              const hasNumericStatistics =
                                column.numeric_min !== null ||
                                column.numeric_max !== null ||
                                column.numeric_average !== null;

                              return (
                                <tr
                                  key={column.column_index}
                                  className="border-b border-slate-100 last:border-b-0 hover:bg-slate-50"
                                >
                                  <td className="max-w-64 whitespace-pre-wrap break-words px-4 py-3 font-medium text-slate-800">
                                    {column.column_name}
                                  </td>

                                  <td className="px-4 py-3 text-slate-600">
                                    <span className="rounded-md bg-slate-100 px-2 py-1 text-xs font-medium">
                                      {column.data_type}
                                    </span>
                                  </td>

                                  <td className="px-4 py-3 text-right tabular-nums text-slate-700">
                                    {column.missing_count.toLocaleString()}
                                  </td>

                                  <td className="px-4 py-3 text-right tabular-nums text-slate-700">
                                    {formatPercentage(column.missing_percentage)}
                                  </td>

                                  <td className="px-4 py-3 text-right tabular-nums text-slate-700">
                                    {column.unique_count.toLocaleString()}
                                  </td>

                                  <td className="px-4 py-3 text-right tabular-nums text-slate-700">
                                    {formatPercentage(column.unique_percentage)}
                                  </td>

                                  <td className="px-4 py-3 text-right tabular-nums text-slate-700">
                                    {hasNumericStatistics
                                      ? formatProfileNumber(column.numeric_min)
                                      : "—"}
                                  </td>

                                  <td className="px-4 py-3 text-right tabular-nums text-slate-700">
                                    {hasNumericStatistics
                                      ? formatProfileNumber(column.numeric_max)
                                      : "—"}
                                  </td>

                                  <td className="px-4 py-3 text-right tabular-nums text-slate-700">
                                    {hasNumericStatistics
                                      ? formatProfileNumber(column.numeric_average)
                                      : "—"}
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    )}

                    <p className="mt-3 text-xs text-slate-500">
                      Distinct values counts different non-missing values in a column.
                      Numeric statistics are shown only when available.
                    </p>
                  </div>
                </>
              ) : (
                <div className="rounded-lg bg-slate-50 px-4 py-8 text-center text-sm text-slate-500">
                  No profile information is available for this worksheet.
                </div>
              )}
            </section>

            {/* Data quality analysis */}
            <SheetQualityPanel sheetId={sheetId} />
            {/* Data cleaning operations */}
            <SheetCleaningPanel
              sheetId={sheetId}
              columns={columns}
            />

            {editSuccess && (
              <div
                role="status"
                className="mb-4 rounded-lg border border-green-200 bg-green-50 p-3 text-sm text-green-700"
              >
                {editSuccess}
              </div>
            )}

            {editError && (
              <div
                role="alert"
                className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700"
              >
                {editError}
              </div>
            )}

            {/* Advanced filters */}
            <div className="mb-6 rounded-xl border border-slate-200 bg-slate-50 p-4 sm:p-5">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div>
                  <h4 className="font-semibold text-slate-900">
                    Filter records
                  </h4>
                  <p className="mt-1 text-sm text-slate-500">
                    Add conditions to find specific records. All applied
                    conditions must match.
                  </p>
                </div>

                <span className="w-fit rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-600">
                  {activeFilterCount} active{" "}
                  {activeFilterCount === 1 ? "filter" : "filters"}
                </span>
              </div>

              {draftFilters.length > 0 && (
                <div className="mt-4 space-y-3">
                  {draftFilters.map((filter, index) => (
                    <div
                      key={filter.id}
                      className="grid min-w-0 grid-cols-1 gap-3 rounded-lg border border-slate-200 bg-white p-3 sm:grid-cols-2 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1.2fr)_minmax(0,1.2fr)_auto]"
                    >
                      <div className="min-w-0">
                        <label
                          htmlFor={`filter-column-${filter.id}`}
                          className="mb-1.5 block text-xs font-medium text-slate-600"
                        >
                          Column {index + 1}
                        </label>

                        <select
                          id={`filter-column-${filter.id}`}
                          value={filter.column}
                          onChange={(event) =>
                            handleDraftFilterChange(
                              filter.id,
                              "column",
                              event.target.value,
                            )
                          }
                          className="w-full min-w-0 rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-800 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
                        >
                          {columns.map((column) => (
                            <option
                              key={column.id}
                              value={column.column_name}
                            >
                              {column.column_name}
                            </option>
                          ))}
                        </select>
                      </div>

                      <div className="min-w-0">
                        <label
                          htmlFor={`filter-operator-${filter.id}`}
                          className="mb-1.5 block text-xs font-medium text-slate-600"
                        >
                          Condition
                        </label>

                        <select
                          id={`filter-operator-${filter.id}`}
                          value={filter.operator}
                          onChange={(event) =>
                            handleDraftFilterChange(
                              filter.id,
                              "operator",
                              event.target.value,
                            )
                          }
                          className="w-full min-w-0 rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-800 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
                        >
                          {FILTER_OPERATORS.map((operator) => (
                            <option
                              key={operator.value}
                              value={operator.value}
                            >
                              {operator.label}
                            </option>
                          ))}
                        </select>
                      </div>

                      <div className="min-w-0">
                        <label
                          htmlFor={`filter-value-${filter.id}`}
                          className="mb-1.5 block text-xs font-medium text-slate-600"
                        >
                          Value
                        </label>

                        {filter.operator === "isnull" ? (
                          <select
                            id={`filter-value-${filter.id}`}
                            value={filter.value}
                            onChange={(event) =>
                              handleDraftFilterChange(
                                filter.id,
                                "value",
                                event.target.value,
                              )
                            }
                            className="w-full min-w-0 rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-800 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
                          >
                            <option value="true">Is empty</option>
                            <option value="false">Is not empty</option>
                          </select>
                        ) : (
                          <input
                            id={`filter-value-${filter.id}`}
                            type={
                              ["gt", "gte", "lt", "lte"].includes(
                                filter.operator,
                              )
                                ? "number"
                                : "text"
                            }
                            step={
                              ["gt", "gte", "lt", "lte"].includes(
                                filter.operator,
                              )
                                ? "any"
                                : undefined
                            }
                            value={filter.value}
                            onChange={(event) =>
                              handleDraftFilterChange(
                                filter.id,
                                "value",
                                event.target.value,
                              )
                            }
                            placeholder={
                              filter.operator === "contains"
                                ? "Enter text to find"
                                : "Enter filter value"
                            }
                            className="w-full min-w-0 rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-800 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
                          />
                        )}
                      </div>

                      <div className="flex items-end">
                        <button
                          type="button"
                          onClick={() =>
                            handleRemoveDraftFilter(filter.id)
                          }
                          aria-label={`Remove filter ${index + 1}`}
                          className="w-full rounded-lg border border-red-200 px-3 py-2.5 text-sm font-medium text-red-700 hover:bg-red-50 lg:w-auto"
                        >
                          Remove
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {filterError && (
                <p
                  role="alert"
                  className="mt-3 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700"
                >
                  {filterError}
                </p>
              )}

              <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:flex-wrap">
                <button
                  type="button"
                  onClick={handleAddFilter}
                  disabled={columns.length === 0}
                  className="rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  + Add condition
                </button>

                <button
                  type="button"
                  onClick={handleApplyFilters}
                  disabled={columns.length === 0}
                  className="rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Apply filters
                </button>

                <button
                  type="button"
                  onClick={handleClearFilters}
                  disabled={
                    draftFilters.length === 0 &&
                    activeFilterCount === 0
                  }
                  className="rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Clear all
                </button>
              </div>

              {activeFilterCount > 0 && (
                <div className="mt-4 border-t border-slate-200 pt-3">
                  <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Currently applied conditions
                  </p>

                  <div className="flex flex-wrap gap-2">
                    {Object.entries(appliedFilters).flatMap(
                      ([column, conditions]) =>
                        Object.entries(conditions ?? {}).map(
                          ([operator, value]) => {
                            const description =
                              operator === "isnull"
                                ? `${column} ${value ? "is empty" : "is not empty"}`
                                : `${column} ${operator} ${String(value)}`;

                            return (
                              <span
                                key={`${column}-${operator}`}
                                className="max-w-full break-words rounded-lg border border-blue-200 bg-blue-50 px-3 py-1.5 text-xs text-blue-800"
                              >
                                {description}
                              </span>
                            );
                          },
                        ),
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Sorting control for mobile and tablet */}
            <div className="mb-5 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:hidden">
              <div>
                <label
                  htmlFor="mobile-sort-column"
                  className="mb-1.5 block text-sm font-medium text-slate-700"
                >
                  Sort by column
                </label>

                <select
                  id="mobile-sort-column"
                  value={sortBy ?? ""}
                  onChange={(event) =>
                    handleSortSelection(event.target.value)
                  }
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-800 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
                >
                  <option value="">Default order</option>
                  {columns.map((column) => (
                    <option
                      key={column.id}
                      value={column.column_name}
                    >
                      {column.column_name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="mobile-sort-order"
                  className="mb-1.5 block text-sm font-medium text-slate-700"
                >
                  Sort direction
                </label>

                <select
                  id="mobile-sort-order"
                  value={sortOrder}
                  onChange={(event) => {
                    clearBulkSelection();
                    setSortOrder(
                      event.target.value as "asc" | "desc",
                    );
                    setPage(1);
                  }}
                  disabled={!sortBy}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-800 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100 disabled:bg-slate-100"
                >
                  <option value="asc">Ascending</option>
                  <option value="desc">Descending</option>
                </select>
              </div>
            </div>

            {/* Bulk record editing. Selection is limited to the loaded page. */}
            {!columnsQuery.isPending &&
              !recordsQuery.isPending &&
              !columnsQuery.isError &&
              !recordsQuery.isError &&
              columns.length > 0 &&
              records.length > 0 &&
              editingRecordId === null && (
                <SheetBulkEditPanel
                  sheetId={sheetId}
                  records={records}
                  columns={columns}
                  selectedRecordIds={selectedRecordIds}
                  onSelectionChange={setSelectedRecordIds}
                  onSuccess={(message) => {
                    setEditSuccess(message);
                    setEditError(null);
                  }}
                />
              )}

            {columnsQuery.isPending || recordsQuery.isPending ? (
              <div className="py-12 text-center text-sm text-slate-500">
                Loading worksheet records...
              </div>
            ) : columnsQuery.isError || recordsQuery.isError ? (
              <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
                {getErrorMessage(
                  columnsQuery.error ?? recordsQuery.error,
                )}
              </div>
            ) : columns.length === 0 ? (
              <div className="py-12 text-center text-sm text-slate-500">
                No columns found in this worksheet.
              </div>
            ) : records.length === 0 ? (
              <div className="py-12 text-center text-sm text-slate-500">
                {activeFilterCount > 0
                  ? "No records match your applied filters. Try changing or clearing your filters."
                  : "No records found in this worksheet."}
              </div>
            ) : (
              <>
                {/* Desktop and large tablet: detailed table */}
                <div className="hidden lg:block">
                  <div className="mb-3 flex items-center justify-between gap-3">
                    <p className="text-sm font-medium text-slate-700">
                      Worksheet records
                    </p>

                    <p className="text-xs text-slate-500">
                      Scroll horizontally if the worksheet has many columns.
                      Cell values wrap so their full contents remain visible.
                    </p>
                  </div>

                  <div className="max-w-full overflow-x-auto rounded-lg border border-slate-200">
                    <table className="w-full min-w-[900px] table-auto border-collapse text-left text-sm">
                      <thead>
                        <tr className="bg-slate-50">
                          <th className="sticky left-0 z-20 w-12 border-b border-r border-slate-200 bg-slate-50 px-3 py-3">
                            <span className="sr-only">Select record</span>
                          </th>
                          <th className="sticky left-12 z-10 min-w-20 border-b border-r border-slate-200 bg-slate-50 px-4 py-3 font-semibold text-slate-600">
                            Row
                          </th>

                          {columns.map((column) => (
                            <th
                              key={column.id}
                              aria-sort={
                                sortBy === column.column_name
                                  ? sortOrder === "asc"
                                    ? "ascending"
                                    : "descending"
                                  : "none"
                              }
                              className="min-w-40 max-w-80 border-b border-slate-200 px-4 py-3 font-semibold text-slate-600"
                            >
                              <button
                                type="button"
                                onClick={() =>
                                  handleSort(column.column_name)
                                }
                                title={`Sort by ${column.column_name}`}
                                aria-label={`Sort by ${column.column_name}`}
                                className="inline-flex items-center gap-2 text-left hover:text-blue-600"
                              >
                                <span className="break-words">
                                  {column.column_name}
                                </span>

                                <span
                                  aria-hidden="true"
                                  className={
                                    sortBy === column.column_name
                                      ? "shrink-0 font-bold text-blue-600"
                                      : "shrink-0 text-slate-400"
                                  }
                                >
                                  {sortBy === column.column_name
                                    ? sortOrder === "asc"
                                      ? "↑"
                                      : "↓"
                                    : "↕"}
                                </span>
                              </button>
                            </th>
                          ))}

                          <th className="min-w-36 border-b border-slate-200 px-4 py-3 font-semibold text-slate-600">
                            Actions
                          </th>
                        </tr>
                      </thead>

                      <tbody>
                        {records.map((record) => {
                          const isEditing =
                            editingRecordId === record.id;

                          return (
                            <tr
                              key={record.id}
                              className="border-b border-slate-100 last:border-b-0 hover:bg-slate-50"
                            >
                              <td className="sticky left-0 z-10 border-r border-slate-200 bg-white px-3 py-3 align-top">
                                <input
                                  type="checkbox"
                                  checked={selectedRecordIds.includes(record.id)}
                                  onChange={(event) =>
                                    handleToggleRecordSelection(
                                      record.id,
                                      event.target.checked,
                                    )
                                  }
                                  disabled={
                                    editingRecordId !== null ||
                                    updateRecordMutation.isPending
                                  }
                                  aria-label={`Select spreadsheet row ${record.row_index} for bulk editing`}
                                  className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500 disabled:cursor-not-allowed disabled:opacity-40"
                                />
                              </td>
                              <td className="sticky left-12 z-10 border-r border-slate-200 bg-white px-4 py-3 align-top font-medium text-slate-500">
                                {record.row_index}
                              </td>

                              {columns.map((column) => {
                                const columnName = column.column_name;
                                const cellValue =
                                  record.data[columnName];

                                return (
                                  <td
                                    key={column.id}
                                    className="max-w-80 px-4 py-3 align-top text-slate-700"
                                  >
                                    {isEditing ? (
                                      <input
                                        type="text"
                                        aria-label={`Edit ${columnName}, row ${record.row_index}`}
                                        value={
                                          editValues[columnName] ?? ""
                                        }
                                        onChange={(event) =>
                                          handleEditValueChange(
                                            columnName,
                                            event.target.value,
                                          )
                                        }
                                        disabled={
                                          updateRecordMutation.isPending
                                        }
                                        className="w-full min-w-36 rounded-md border border-slate-300 bg-white px-2 py-2 text-sm text-slate-900 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100 disabled:bg-slate-100"
                                      />
                                    ) : (
                                      <span className="block whitespace-normal break-words [overflow-wrap:anywhere]">
                                        {formatCellValue(cellValue)}
                                      </span>
                                    )}
                                  </td>
                                );
                              })}

                              <td className="px-4 py-3 align-top">
                                {isEditing ? (
                                  <div className="flex flex-wrap items-center gap-2">
                                    <button
                                      type="button"
                                      onClick={() =>
                                        handleSaveRecord(record.id)
                                      }
                                      disabled={
                                        updateRecordMutation.isPending
                                      }
                                      className="rounded-md bg-blue-600 px-3 py-2 text-xs font-medium text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
                                    >
                                      {updateRecordMutation.isPending
                                        ? "Saving..."
                                        : "Save"}
                                    </button>

                                    <button
                                      type="button"
                                      onClick={cancelEditing}
                                      disabled={
                                        updateRecordMutation.isPending
                                      }
                                      className="rounded-md border border-slate-300 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
                                    >
                                      Cancel
                                    </button>
                                  </div>
                                ) : (
                                  <div className="flex flex-wrap gap-2">
                                    <button
                                      type="button"
                                      onClick={() => handleStartEditing(record.id)}
                                      disabled={
                                        editingRecordId !== null ||
                                        updateRecordMutation.isPending
                                      }
                                      className="rounded-md border border-blue-200 px-3 py-2 text-xs font-medium text-blue-700 hover:bg-blue-50 disabled:cursor-not-allowed disabled:opacity-40"
                                    >
                                      Edit record
                                    </button>

                                    <button
                                      type="button"
                                      onClick={() =>
                                        setAuditRecord({
                                          id: record.id,
                                          rowIndex: record.row_index,
                                        })
                                      }
                                      disabled={
                                        editingRecordId !== null ||
                                        updateRecordMutation.isPending
                                      }
                                      className="rounded-md border border-slate-300 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                                    >
                                      View history
                                    </button>
                                  </div>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Mobile and tablet: full-detail record cards */}
                <div className="space-y-4 lg:hidden">
                  <div>
                    <p className="text-sm font-medium text-slate-700">
                      Worksheet records
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      Each record displays all {columns.length} columns.
                    </p>
                  </div>

                  {records.map((record) => {
                    const isEditing =
                      editingRecordId === record.id;

                    return (
                      <article
                        key={record.id}
                        className="min-w-0 overflow-hidden rounded-xl border border-slate-200 bg-white"
                      >
                        <div className="flex items-center justify-between gap-3 border-b border-slate-200 bg-slate-50 px-4 py-3">
                          <div className="flex min-w-0 items-center gap-3">
                            <input
                              type="checkbox"
                              checked={selectedRecordIds.includes(record.id)}
                              onChange={(event) =>
                                handleToggleRecordSelection(
                                  record.id,
                                  event.target.checked,
                                )
                              }
                              disabled={
                                isEditing ||
                                updateRecordMutation.isPending
                              }
                              aria-label={`Select spreadsheet row ${record.row_index} for bulk editing`}
                              className="h-4 w-4 shrink-0 rounded border-slate-300 text-blue-600 focus:ring-blue-500 disabled:cursor-not-allowed disabled:opacity-40"
                            />
                            <div>
                              <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                                Spreadsheet row
                              </p>
                              <p className="mt-0.5 text-base font-semibold text-slate-900">
                                #{record.row_index}
                              </p>
                            </div>
                          </div>

                          {!isEditing && (
                            <div className="flex flex-wrap gap-2">
                              <button
                                type="button"
                                onClick={() => handleStartEditing(record.id)}
                                disabled={
                                  editingRecordId !== null ||
                                  updateRecordMutation.isPending
                                }
                                className="shrink-0 rounded-lg border border-blue-200 bg-white px-3 py-2 text-sm font-medium text-blue-700 hover:bg-blue-50 disabled:cursor-not-allowed disabled:opacity-40"
                              >
                                Edit
                              </button>

                              <button
                                type="button"
                                onClick={() =>
                                  setAuditRecord({
                                    id: record.id,
                                    rowIndex: record.row_index,
                                  })
                                }
                                className="shrink-0 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                              >
                                History
                              </button>
                            </div>
                          )}
                        </div>

                        <div className="grid grid-cols-1 gap-3 p-4 sm:grid-cols-2">
                          {columns.map((column) => {
                            const columnName = column.column_name;
                            const cellValue =
                              record.data[columnName];

                            return (
                              <div
                                key={column.id}
                                className="min-w-0 rounded-lg bg-slate-50 p-3"
                              >
                                <p className="mb-2 break-words text-xs font-semibold uppercase tracking-wide text-slate-500">
                                  {columnName}
                                </p>

                                {isEditing ? (
                                  <input
                                    type="text"
                                    aria-label={`Edit ${columnName}, row ${record.row_index}`}
                                    value={
                                      editValues[columnName] ?? ""
                                    }
                                    onChange={(event) =>
                                      handleEditValueChange(
                                        columnName,
                                        event.target.value,
                                      )
                                    }
                                    disabled={
                                      updateRecordMutation.isPending
                                    }
                                    className="w-full min-w-0 rounded-md border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100 disabled:bg-slate-100"
                                  />
                                ) : (
                                  <p className="whitespace-pre-wrap break-words text-sm leading-relaxed text-slate-800 [overflow-wrap:anywhere]">
                                    {formatCellValue(cellValue)}
                                  </p>
                                )}
                              </div>
                            );
                          })}
                        </div>

                        {isEditing && (
                          <div className="flex flex-wrap gap-2 border-t border-slate-200 bg-slate-50 p-4">
                            <button
                              type="button"
                              onClick={() =>
                                handleSaveRecord(record.id)
                              }
                              disabled={
                                updateRecordMutation.isPending
                              }
                              className="flex-1 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
                            >
                              {updateRecordMutation.isPending
                                ? "Saving..."
                                : "Save changes"}
                            </button>

                            <button
                              type="button"
                              onClick={cancelEditing}
                              disabled={
                                updateRecordMutation.isPending
                              }
                              className="flex-1 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
                            >
                              Cancel
                            </button>
                          </div>
                        )}
                      </article>
                    );
                  })}
                </div>

                {/* Pagination */}
                <div className="mt-6 flex min-w-0 flex-col gap-4 border-t border-slate-200 pt-5 lg:flex-row lg:items-center lg:justify-between">
                  <p className="text-sm text-slate-500">
                    Showing{" "}
                    <strong className="text-slate-700">
                      {records.length.toLocaleString()}
                    </strong>{" "}
                    records on this page
                    {pagination
                      ? ` of ${pagination.total_records.toLocaleString()} total records`
                      : ""}
                  </p>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        cancelEditing();
                        clearBulkSelection();
                        setEditSuccess(null);
                        setPage((current) =>
                          Math.max(1, current - 1),
                        );
                      }}
                      disabled={!pagination || page <= 1}
                      className="flex-1 rounded-lg border border-slate-200 px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40 sm:flex-none"
                    >
                      Previous
                    </button>

                    <span className="min-w-24 text-center text-sm text-slate-600">
                      Page {pagination?.page ?? page} of{" "}
                      {pagination?.total_pages ?? 1}
                    </span>

                    <button
                      type="button"
                      onClick={() => {
                        cancelEditing();
                        clearBulkSelection();
                        setEditSuccess(null);
                        setPage((current) => current + 1);
                      }}
                      disabled={
                        !pagination ||
                        page >= pagination.total_pages
                      }
                      className="flex-1 rounded-lg border border-slate-200 px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40 sm:flex-none"
                    >
                      Next
                    </button>
                  </div>
                </div>
              </>
            )}
          </section>
        )}
      </div>

      {/* Record audit history */}
      {auditRecord && (
        <SheetRecordAuditHistory
          sheetId={sheetId}
          recordId={auditRecord.id}
          rowIndex={auditRecord.rowIndex}
          onClose={() => setAuditRecord(null)}
        />
      )}
    </DashboardLayout>
  );
}
