
import { useEffect, useState } from "react";

import {
  useApplySheetCleaning,
  usePreviewSheetCleaning,
} from "../hooks/useDatasets";

import type { DatasetColumn } from "../types/dataset";

import type {
  CleaningFillValue,
  CleaningTargetDataType,
  DatasetCleaningApplyRequest,
  DatasetCleaningOperation,
  DatasetCleaningPreview,
  DatasetCleaningPreviewRequest,
  DatasetCleaningTextCase,
} from "../types/sheet";

interface SheetCleaningPanelProps {
  sheetId: number;
  columns: DatasetColumn[];
}

type FillValueType = "string" | "integer" | "float" | "boolean";

const CLEANING_OPERATIONS: {
  value: DatasetCleaningOperation;
  label: string;
  description: string;
}[] = [
  {
    value: "trim_whitespace",
    label: "Trim whitespace",
    description: "Remove unnecessary spaces at the beginning and end of text.",
  },
  {
    value: "change_text_case",
    label: "Change text case",
    description: "Convert selected text values to uppercase, lowercase or title case.",
  },
  {
    value: "replace_values",
    label: "Replace values",
    description: "Replace exact matching text values with another value.",
  },
  {
    value: "fill_missing_values",
    label: "Fill missing values",
    description: "Fill empty cells with a value you specify.",
  },
  {
    value: "remove_duplicate_rows",
    label: "Remove duplicate rows",
    description: "Identify and remove duplicate records while retaining the first occurrence.",
  },
  {
    value: "convert_data_type",
    label: "Convert data type",
    description: "Convert selected column values into another supported data type.",
  },
];

const TARGET_DATA_TYPES: {
  value: CleaningTargetDataType;
  label: string;
}[] = [
  { value: "string", label: "Text (String)" },
  { value: "integer", label: "Integer" },
  { value: "float", label: "Decimal (Float)" },
  { value: "boolean", label: "Boolean (True / False)" },
  { value: "date", label: "Date" },
  { value: "datetime", label: "Date and time" },
];

const PREVIEW_DISPLAY_LIMIT = 20;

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
    const message = apiError.response?.data?.message;

    if (typeof detail === "string") return detail;
    if (typeof message === "string") return message;
    if (typeof apiError.message === "string") return apiError.message;
  }

  return "An unexpected error occurred.";
}

function formatValue(value: unknown): string {
  if (value === null || value === undefined) {
    return "null";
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

function formatOperation(value: string): string {
  return CLEANING_OPERATIONS.find(
    (operation) => operation.value === value,
  )?.label ?? value;
}

function parseFillValue(
  value: string,
  valueType: FillValueType,
): CleaningFillValue {
  if (valueType === "string") {
    if (!value.trim()) {
      throw new Error("Please enter a non-empty fill value.");
    }

    return value;
  }

  if (valueType === "boolean") {
    if (value !== "true" && value !== "false") {
      throw new Error("Please select true or false.");
    }

    return value === "true";
  }

  if (value.trim() === "") {
    throw new Error("Please enter a fill value.");
  }

  const parsed = Number(value);

  if (!Number.isFinite(parsed)) {
    throw new Error("Please enter a valid finite number.");
  }

  if (valueType === "integer") {
    if (!Number.isSafeInteger(parsed)) {
      throw new Error("Please enter a valid safe integer.");
    }

    return parsed;
  }

  return parsed;
}

export default function SheetCleaningPanel({
  sheetId,
  columns,
}: SheetCleaningPanelProps) {
  const previewMutation = usePreviewSheetCleaning();
  const applyMutation = useApplySheetCleaning();

  const [operation, setOperation] =
    useState<DatasetCleaningOperation>("trim_whitespace");

  const [selectedColumns, setSelectedColumns] =
    useState<string[]>([]);

  const [textCase, setTextCase] =
    useState<DatasetCleaningTextCase>("uppercase");

  const [findValue, setFindValue] = useState("");
  const [replacementValue, setReplacementValue] = useState("");

  const [fillValue, setFillValue] = useState("");
  const [fillValueType, setFillValueType] =
    useState<FillValueType>("string");

  const [targetDataType, setTargetDataType] =
    useState<CleaningTargetDataType>("string");

  const [preview, setPreview] =
    useState<DatasetCleaningPreview | null>(null);

  const [previewRequest, setPreviewRequest] =
    useState<DatasetCleaningPreviewRequest | null>(null);

  const [localError, setLocalError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  // Clear old preview results whenever the selected worksheet changes.
  useEffect(() => {
    setPreview(null);
    setPreviewRequest(null);
    setSelectedColumns([]);
    setSuccessMessage(null);
    setLocalError(null);

    previewMutation.reset();
    applyMutation.reset();
  }, [sheetId, previewMutation.reset, applyMutation.reset]);

  // Clear a previous preview whenever the employee changes an option.
  function clearPreviousPreview() {
    setPreview(null);
    setPreviewRequest(null);
    setLocalError(null);
    setSuccessMessage(null);

    previewMutation.reset();
    applyMutation.reset();
  }

  function buildPreviewRequest(): DatasetCleaningPreviewRequest {
    const request: DatasetCleaningPreviewRequest = {
      operation,
    };

    // An empty column selection means all worksheet columns.
    if (
      operation !== "remove_duplicate_rows" &&
      selectedColumns.length > 0
    ) {
      request.column_names = selectedColumns;
    }

    if (operation === "change_text_case") {
      request.text_case = textCase;
    }

    if (operation === "replace_values") {
      request.find_value = findValue;
      request.replacement_value = replacementValue;
    }

    if (operation === "fill_missing_values") {
      request.fill_value = parseFillValue(
        fillValue,
        fillValueType,
      );
    }

    if (operation === "convert_data_type") {
      request.target_data_type = targetDataType;
    }

    return request;
  }

  async function handlePreview() {
    clearPreviousPreview();

    try {
      const request = buildPreviewRequest();

      setPreviewRequest(request);

      const result = await previewMutation.mutateAsync({
        sheetId,
        data: request,
      });

      setPreview(result);
    } catch (error) {
      setLocalError(getErrorMessage(error));
      setPreviewRequest(null);
    }
  }

  async function handleApply() {
    if (!preview || !previewRequest) {
      setLocalError("Generate a cleaning preview before applying changes.");
      return;
    }

    if (preview.invalid_count > 0) {
      setLocalError(
        "This operation contains invalid values. Correct the data or change your selection before applying.",
      );
      return;
    }

    if (
      preview.affected_cells === 0 &&
      preview.duplicate_count === 0
    ) {
      setLocalError("There are no changes to apply.");
      return;
    }

    const request: DatasetCleaningApplyRequest = {
      ...previewRequest,
      expected_fingerprint: preview.preview_fingerprint,
    };

    setLocalError(null);
    setSuccessMessage(null);

    try {
      const result = await applyMutation.mutateAsync({
        sheetId,
        data: request,
      });

      setSuccessMessage(result.message);
      setPreview(null);
      setPreviewRequest(null);
    } catch (error) {
      setLocalError(getErrorMessage(error));
    }
  }

  const canApply =
    preview !== null &&
    preview.invalid_count === 0 &&
    (preview.affected_cells > 0 || preview.duplicate_count > 0);

  return (
    <section className="min-w-0 rounded-xl border border-slate-200 bg-white p-4 sm:p-5">
      {/* Panel heading */}
      <div className="mb-5">
        <h3 className="text-lg font-semibold text-slate-900">
          Data Cleaning
        </h3>

        <p className="mt-1 text-sm text-slate-500">
          Prepare and transform worksheet data safely.
          Review proposed changes before applying them.
        </p>
      </div>

      {/* Cleaning operation selection */}
      <div className="space-y-5 rounded-xl border border-slate-200 bg-slate-50 p-4 sm:p-5">
        <div>
          <label
            htmlFor="cleaning-operation"
            className="mb-1.5 block text-sm font-semibold text-slate-700"
          >
            Cleaning operation
          </label>

          <select
            id="cleaning-operation"
            value={operation}
            onChange={(event) => {
              clearPreviousPreview();
              setOperation(
                event.target.value as DatasetCleaningOperation,
              );
            }}
            disabled={previewMutation.isPending || applyMutation.isPending}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-800 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100 disabled:bg-slate-100"
          >
            {CLEANING_OPERATIONS.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>

          <p className="mt-2 text-xs text-slate-500">
            {
              CLEANING_OPERATIONS.find(
                (item) => item.value === operation,
              )?.description
            }
          </p>
        </div>

        {/* Column selection */}
        {operation !== "remove_duplicate_rows" && (
          <div>
            <label
              htmlFor="cleaning-columns"
              className="mb-1.5 block text-sm font-semibold text-slate-700"
            >
              Select columns
            </label>

            <select
              id="cleaning-columns"
              multiple
              size={Math.min(Math.max(columns.length, 3), 6)}
              value={selectedColumns}
              onChange={(event) => {
                clearPreviousPreview();

                setSelectedColumns(
                  Array.from(
                    event.currentTarget.selectedOptions,
                    (option) => option.value,
                  ),
                );
              }}
              disabled={columns.length === 0 || applyMutation.isPending}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100 disabled:bg-slate-100"
            >
              {columns.map((column) => (
                <option key={column.id} value={column.column_name}>
                  {column.column_name}
                </option>
              ))}
            </select>

            <p className="mt-2 text-xs text-slate-500">
              Select multiple columns using Ctrl (Windows) or
              Command (Mac). Leave all columns unselected to process
              the entire worksheet.
            </p>
          </div>
        )}

        {operation === "remove_duplicate_rows" && (
          <div className="rounded-lg border border-blue-200 bg-blue-50 p-3 text-sm text-blue-800">
            Duplicate detection compares all worksheet columns.
            The first occurrence of each row is retained.
          </div>
        )}

        {/* Text case options */}
        {operation === "change_text_case" && (
          <div>
            <label
              htmlFor="cleaning-text-case"
              className="mb-1.5 block text-sm font-semibold text-slate-700"
            >
              Text case
            </label>

            <select
              id="cleaning-text-case"
              value={textCase}
              onChange={(event) => {
                clearPreviousPreview();
                setTextCase(
                  event.target.value as DatasetCleaningTextCase,
                );
              }}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-800 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
            >
              <option value="uppercase">UPPERCASE</option>
              <option value="lowercase">lowercase</option>
              <option value="title_case">Title Case</option>
            </select>
          </div>
        )}

        {/* Exact replacement options */}
        {operation === "replace_values" && (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="cleaning-find-value"
                className="mb-1.5 block text-sm font-semibold text-slate-700"
              >
                Find value
              </label>

              <input
                id="cleaning-find-value"
                type="text"
                value={findValue}
                onChange={(event) => {
                  clearPreviousPreview();
                  setFindValue(event.target.value);
                }}
                disabled={applyMutation.isPending}
                placeholder="Exact value to find"
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100 disabled:bg-slate-100"
              />
            </div>

            <div>
              <label
                htmlFor="cleaning-replacement-value"
                className="mb-1.5 block text-sm font-semibold text-slate-700"
              >
                Replacement value
              </label>

              <input
                id="cleaning-replacement-value"
                type="text"
                value={replacementValue}
                onChange={(event) => {
                  clearPreviousPreview();
                  setReplacementValue(event.target.value);
                }}
                disabled={applyMutation.isPending}
                placeholder="New value"
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100 disabled:bg-slate-100"
              />
            </div>

            <p className="text-xs text-slate-500 sm:col-span-2">
              This operation replaces exact matching text values.
              An empty replacement value is allowed.
            </p>
          </div>
        )}

        {/* Fill missing values options */}
        {operation === "fill_missing_values" && (
          <div className="space-y-4">
            <div>
              <label
                htmlFor="cleaning-fill-type"
                className="mb-1.5 block text-sm font-semibold text-slate-700"
              >
                Fill value type
              </label>

              <select
                id="cleaning-fill-type"
                value={fillValueType}
                onChange={(event) => {
                  clearPreviousPreview();

                  const nextType = event.target.value as FillValueType;

                  setFillValueType(nextType);
                  setFillValue(
                    nextType === "boolean" ? "true" : "",
                  );
                }}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
              >
                <option value="string">Text (String)</option>
                <option value="integer">Integer</option>
                <option value="float">Decimal (Float)</option>
                <option value="boolean">Boolean</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="cleaning-fill-value"
                className="mb-1.5 block text-sm font-semibold text-slate-700"
              >
                Fill value
              </label>

              {fillValueType === "boolean" ? (
                <select
                  id="cleaning-fill-value"
                  value={fillValue}
                  onChange={(event) => {
                    clearPreviousPreview();
                    setFillValue(event.target.value);
                  }}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
                >
                  <option value="true">True</option>
                  <option value="false">False</option>
                </select>
              ) : (
                <input
                  id="cleaning-fill-value"
                  type={
                    fillValueType === "string" ? "text" : "number"
                  }
                  step={fillValueType === "float" ? "any" : "1"}
                  value={fillValue}
                  onChange={(event) => {
                    clearPreviousPreview();
                    setFillValue(event.target.value);
                  }}
                  disabled={applyMutation.isPending}
                  placeholder="Enter the value to fill missing cells"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100 disabled:bg-slate-100"
                />
              )}
            </div>
          </div>
        )}

        {/* Target data type options */}
        {operation === "convert_data_type" && (
          <div>
            <label
              htmlFor="cleaning-target-type"
              className="mb-1.5 block text-sm font-semibold text-slate-700"
            >
              Convert to data type
            </label>

            <select
              id="cleaning-target-type"
              value={targetDataType}
              onChange={(event) => {
                clearPreviousPreview();
                setTargetDataType(
                  event.target.value as CleaningTargetDataType,
                );
              }}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
            >
              {TARGET_DATA_TYPES.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>

            <p className="mt-2 text-xs text-slate-500">
              Values that cannot be converted will be reported in
              the preview. Invalid conversions will not be applied.
            </p>
          </div>
        )}

        {/* Preview action */}
        <div className="border-t border-slate-200 pt-4">
          <button
            type="button"
            onClick={handlePreview}
            disabled={
              previewMutation.isPending ||
              applyMutation.isPending ||
              columns.length === 0
            }
            className="w-full rounded-lg bg-blue-600 px-5 py-3 text-sm font-semibold text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50 sm:w-auto"
          >
            {previewMutation.isPending
              ? "Generating preview..."
              : "Preview changes"}
          </button>

          <p className="mt-2 text-xs text-slate-500">
            Previewing does not modify your worksheet records.
          </p>
        </div>
      </div>

      {/* Error message */}
      {localError && (
        <div
          role="alert"
          className="mt-4 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700"
        >
          {localError}
        </div>
      )}

      {/* Success message */}
      {successMessage && (
        <div
          role="status"
          className="mt-4 rounded-lg border border-green-200 bg-green-50 p-4 text-sm text-green-700"
        >
          {successMessage}
        </div>
      )}

      {/* Preview results */}
      {preview && (
        <div className="mt-6 space-y-5">
          <div className="flex flex-col gap-2 border-b border-slate-200 pb-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h4 className="text-base font-semibold text-slate-900">
                Cleaning preview
              </h4>

              <p className="mt-1 text-sm text-slate-500">
                {formatOperation(preview.operation)}
                {" · "}
                {preview.sheet_name}
              </p>
            </div>

            <span className="w-fit rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-700">
              Preview only
            </span>
          </div>

          {/* Preview summary */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <p className="text-xs text-slate-500">
                Affected cells
              </p>
              <p className="mt-1 text-xl font-bold text-slate-900">
                {preview.affected_cells.toLocaleString()}
              </p>
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <p className="text-xs text-slate-500">
                Affected rows
              </p>
              <p className="mt-1 text-xl font-bold text-slate-900">
                {preview.affected_rows.toLocaleString()}
              </p>
            </div>

            <div className="rounded-lg border border-red-200 bg-red-50 p-3">
              <p className="text-xs text-red-600">
                Invalid values
              </p>
              <p className="mt-1 text-xl font-bold text-red-700">
                {preview.invalid_count.toLocaleString()}
              </p>
            </div>

            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3">
              <p className="text-xs text-amber-700">
                Duplicate rows
              </p>
              <p className="mt-1 text-xl font-bold text-amber-800">
                {preview.duplicate_count.toLocaleString()}
              </p>
            </div>
          </div>

          {preview.results_truncated && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
              The backend has limited the number of preview
              results returned. The summary counts still reflect
              the complete analysis.
            </div>
          )}

          {/* Invalid conversion values */}
          {preview.invalid_values.length > 0 && (
            <div className="rounded-lg border border-red-200 p-4">
              <h5 className="font-semibold text-red-800">
                Invalid values
              </h5>

              <p className="mt-1 text-sm text-red-700">
                {preview.invalid_count} value(s) could not be
                converted. This operation cannot be applied until
                the invalid values are addressed.
              </p>

              <div className="mt-3 space-y-2">
                {preview.invalid_values
                  .slice(0, PREVIEW_DISPLAY_LIMIT)
                  .map((item) => (
                    <div
                      key={`${item.record_id}-${item.column_name}`}
                      className="rounded-lg bg-red-50 p-3 text-sm"
                    >
                      <p className="font-medium text-red-800">
                        Row {item.row_index} · {item.column_name}
                      </p>

                      <p className="mt-1 break-all text-red-700">
                        Value: {formatValue(item.original_value)}
                      </p>

                      <p className="mt-1 text-xs text-red-600">
                        {item.reason}
                      </p>
                    </div>
                  ))}
              </div>

              {preview.invalid_values.length > PREVIEW_DISPLAY_LIMIT && (
                <p className="mt-3 text-xs text-slate-500">
                  Showing the first {PREVIEW_DISPLAY_LIMIT} invalid
                  values.
                </p>
              )}
            </div>
          )}

          {/* Proposed cell changes */}
          {preview.changes.length > 0 && (
            <div>
              <h5 className="mb-3 text-sm font-semibold text-slate-800">
                Proposed cell changes
              </h5>

              <div className="overflow-x-auto rounded-lg border border-slate-200">
                <table className="w-full min-w-[620px] border-collapse text-left text-sm">
                  <thead>
                    <tr className="bg-slate-50">
                      <th className="px-3 py-3 font-semibold text-slate-600">
                        Row
                      </th>
                      <th className="px-3 py-3 font-semibold text-slate-600">
                        Column
                      </th>
                      <th className="px-3 py-3 font-semibold text-slate-600">
                        Original value
                      </th>
                      <th className="px-3 py-3 font-semibold text-slate-600">
                        Proposed value
                      </th>
                    </tr>
                  </thead>

                  <tbody>
                    {preview.changes
                      .slice(0, PREVIEW_DISPLAY_LIMIT)
                      .map((change, index) => (
                        <tr
                          key={`${change.record_id}-${change.column_name}-${index}`}
                          className="border-t border-slate-100"
                        >
                          <td className="px-3 py-3 text-slate-700">
                            {change.row_index}
                          </td>

                          <td className="max-w-48 break-words px-3 py-3 font-medium text-slate-800">
                            {change.column_name}
                          </td>

                          <td className="max-w-64 break-all px-3 py-3 text-slate-600">
                            {formatValue(change.old_value)}
                          </td>

                          <td className="max-w-64 break-all px-3 py-3 font-medium text-green-700">
                            {formatValue(change.new_value)}
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>

              {preview.changes.length > PREVIEW_DISPLAY_LIMIT && (
                <p className="mt-2 text-xs text-slate-500">
                  Showing {PREVIEW_DISPLAY_LIMIT} of{" "}
                  {preview.changes.length.toLocaleString()} returned
                  changes. The summary above shows the total affected
                  cells.
                </p>
              )}
            </div>
          )}

          {/* Duplicate row details */}
          {preview.duplicates.length > 0 && (
            <div>
              <h5 className="mb-3 text-sm font-semibold text-slate-800">
                Duplicate rows to remove
              </h5>

              <div className="space-y-3">
                {preview.duplicates
                  .slice(0, PREVIEW_DISPLAY_LIMIT)
                  .map((duplicate) => (
                    <article
                      key={duplicate.duplicate_record_id}
                      className="rounded-lg border border-amber-200 bg-amber-50 p-4"
                    >
                      <div className="flex flex-wrap gap-x-5 gap-y-2 text-sm">
                        <span className="text-slate-700">
                          Retained row:{" "}
                          <strong>
                            {duplicate.retained_row_index}
                          </strong>
                        </span>

                        <span className="text-amber-800">
                          Duplicate row:{" "}
                          <strong>
                            {duplicate.duplicate_row_index}
                          </strong>
                        </span>
                      </div>

                      <details className="mt-3">
                        <summary className="cursor-pointer text-xs font-medium text-slate-600">
                          View duplicate row data
                        </summary>

                        <pre className="mt-2 overflow-x-auto whitespace-pre-wrap break-words rounded-lg bg-white p-3 text-xs text-slate-700">
                          {JSON.stringify(
                            duplicate.original_data,
                            null,
                            2,
                          )}
                        </pre>
                      </details>
                    </article>
                  ))}
              </div>

              {preview.duplicates.length > PREVIEW_DISPLAY_LIMIT && (
                <p className="mt-2 text-xs text-slate-500">
                  Showing the first {PREVIEW_DISPLAY_LIMIT} duplicate
                  records.
                </p>
              )}
            </div>
          )}

          {/* Empty preview */}
          {preview.invalid_count === 0 &&
            preview.affected_cells === 0 &&
            preview.duplicate_count === 0 && (
              <div className="rounded-lg border border-green-200 bg-green-50 p-4 text-sm text-green-800">
                No changes are necessary. Your selected operation
                did not identify any matching values.
              </div>
            )}

          {/* Apply action */}
          <div className="border-t border-slate-200 pt-5">
            {preview.invalid_count > 0 ? (
              <p className="mb-3 text-sm text-red-700">
                Resolve the invalid values before applying this
                conversion.
              </p>
            ) : (
              <p className="mb-3 text-sm text-slate-500">
                Review the proposed changes carefully. Applying
                them will modify the worksheet and create audit
                history.
              </p>
            )}

            <button
              type="button"
              onClick={handleApply}
              disabled={
                !canApply ||
                applyMutation.isPending ||
                previewMutation.isPending
              }
              className="w-full rounded-lg bg-green-600 px-5 py-3 text-sm font-semibold text-white transition hover:bg-green-700 disabled:cursor-not-allowed disabled:opacity-50 sm:w-auto"
            >
              {applyMutation.isPending
                ? "Applying changes..."
                : "Apply approved changes"}
            </button>

            <p className="mt-2 text-xs text-slate-500">
              Applying changes uses the preview fingerprint to
              ensure that the worksheet has not changed since the
              preview was generated.
            </p>
          </div>
        </div>
      )}
    </section>
  );
}
