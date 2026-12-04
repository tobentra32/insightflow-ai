
import { useState } from "react";

import { useBulkUpdateSheetRecords } from "../hooks/useDatasets";

import type {
  DatasetColumn,
  DatasetRecord,
} from "../types/dataset";

interface SheetBulkEditPanelProps {
  sheetId: number;
  records: DatasetRecord[];
  columns: DatasetColumn[];
  selectedRecordIds: number[];
  onSelectionChange: (recordIds: number[]) => void;
  onSuccess: (message: string) => void;
}

function parseBulkEditedValue(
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

    if (typeof detail === "string") {
      return detail;
    }

    if (
      detail &&
      typeof detail === "object" &&
      "message" in detail &&
      typeof detail.message === "string"
    ) {
      return detail.message;
    }

    if (typeof apiMessage === "string") {
      return apiMessage;
    }

    if (typeof apiError.message === "string") {
      return apiError.message;
    }
  }

  return "An unexpected error occurred.";
}

export default function SheetBulkEditPanel({
  sheetId,
  records,
  columns,
  selectedRecordIds,
  onSelectionChange,
  onSuccess,
}: SheetBulkEditPanelProps) {
  const bulkUpdateMutation = useBulkUpdateSheetRecords();

  const [columnToAdd, setColumnToAdd] = useState("");
  const [selectedColumnNames, setSelectedColumnNames] =
    useState<string[]>([]);

  const [editValues, setEditValues] = useState<Record<string, string>>(
    {},
  );

  const [error, setError] = useState<string | null>(null);

  const selectedRecords = records.filter((record) =>
    selectedRecordIds.includes(record.id),
  );

  const allPageRecordsSelected =
    records.length > 0 &&
    records.every((record) =>
      selectedRecordIds.includes(record.id),
    );

  const availableColumns = columns.filter(
    (column) =>
      !selectedColumnNames.includes(column.column_name),
  );

  function handleSelectCurrentPage(checked: boolean) {
    onSelectionChange(
      checked ? records.map((record) => record.id) : [],
    );

    setError(null);
  }

  function handleClearSelection() {
    onSelectionChange([]);
    setSelectedColumnNames([]);
    setEditValues({});
    setColumnToAdd("");
    setError(null);
  }

  function handleAddColumn() {
    if (!columnToAdd) {
      return;
    }

    if (selectedColumnNames.includes(columnToAdd)) {
      return;
    }

    setSelectedColumnNames((current) => [
      ...current,
      columnToAdd,
    ]);

    setEditValues((current) => ({
      ...current,
      [columnToAdd]: "",
    }));

    setColumnToAdd("");
    setError(null);
  }

  function handleRemoveColumn(columnName: string) {
    setSelectedColumnNames((current) =>
      current.filter((name) => name !== columnName),
    );

    setEditValues((current) => {
      const updated = { ...current };
      delete updated[columnName];
      return updated;
    });

    setError(null);
  }

  function handleValueChange(
    columnName: string,
    value: string,
  ) {
    setEditValues((current) => ({
      ...current,
      [columnName]: value,
    }));

    setError(null);
  }

  async function handleApplyBulkUpdate() {
    setError(null);

    if (selectedRecordIds.length === 0) {
      setError("Please select at least one record.");
      return;
    }

    if (selectedRecordIds.length > 500) {
      setError("You cannot update more than 500 records at once.");
      return;
    }

    if (selectedRecords.length !== selectedRecordIds.length) {
      setError(
        "Some selected records are no longer available. Clear your selection and try again.",
      );
      return;
    }

    if (selectedColumnNames.length === 0) {
      setError("Please select at least one column to update.");
      return;
    }

    try {
      const referenceRecord = selectedRecords[0];

      const changes: Record<string, unknown> = {};

      for (const columnName of selectedColumnNames) {
        const originalValue = selectedRecords
          .map((record) => record.data[columnName])
          .find(
            (value) => value !== null && value !== undefined,
          );

        changes[columnName] = parseBulkEditedValue(
          editValues[columnName] ?? "",
          originalValue ?? referenceRecord.data[columnName],
        );
      }

      const response = await bulkUpdateMutation.mutateAsync({
        sheetId,
        data: {
          record_ids: selectedRecordIds,
          changes,
        },
      });

      onSuccess(
        response.updated_record_count === 0
          ? `Bulk update completed. All ${response.requested_count} selected records were already up to date.`
          : `Bulk update completed: ${response.updated_record_count} records updated, ${response.unchanged_record_count} unchanged, and ${response.updated_cell_count} cells changed.`,
      );

      handleClearSelection();
    } catch (updateError) {
      setError(getErrorMessage(updateError));
    }
  }

  return (
    <section className="mb-5 rounded-xl border border-blue-200 bg-blue-50/50 p-4 sm:p-5">
      <div className="flex min-w-0 flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <h4 className="font-semibold text-slate-900">
            Select records for bulk editing
          </h4>

          <p className="mt-1 text-sm text-slate-600">
            Select records on this page and apply the same changes
            to all of them.
          </p>
        </div>

        <span className="w-fit rounded-full border border-blue-200 bg-white px-3 py-1.5 text-xs font-semibold text-blue-700">
          {selectedRecordIds.length} selected
        </span>
      </div>

      <div className="mt-4 flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
        <label className="flex items-center gap-2 text-sm font-medium text-slate-700">
          <input
            type="checkbox"
            checked={allPageRecordsSelected}
            onChange={(event) =>
              handleSelectCurrentPage(event.target.checked)
            }
            disabled={
              records.length === 0 ||
              bulkUpdateMutation.isPending
            }
            className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
          />

          Select all {records.length} records on this page
        </label>

        <button
          type="button"
          onClick={handleClearSelection}
          disabled={
            selectedRecordIds.length === 0 ||
            bulkUpdateMutation.isPending
          }
          className="w-fit rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-40"
        >
          Clear selection
        </button>
      </div>

      {selectedRecordIds.length > 0 && (
        <div className="mt-5 border-t border-blue-200 pt-5">
          <div className="mb-4">
            <h5 className="font-semibold text-slate-900">
              Bulk edit selected records
            </h5>

            <p className="mt-1 text-sm text-slate-600">
              The values you enter will be applied to all{" "}
              <strong>{selectedRecordIds.length}</strong> selected
              records. Only actual changes will be saved and audited.
            </p>
          </div>

          <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
            <div className="min-w-0 flex-1">
              <label
                htmlFor="bulk-edit-column"
                className="mb-1.5 block text-sm font-medium text-slate-700"
              >
                Choose a column
              </label>

              <select
                id="bulk-edit-column"
                value={columnToAdd}
                onChange={(event) =>
                  setColumnToAdd(event.target.value)
                }
                disabled={
                  availableColumns.length === 0 ||
                  bulkUpdateMutation.isPending
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-800 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100 disabled:bg-slate-100"
              >
                <option value="">Select a column</option>

                {availableColumns.map((column) => (
                  <option
                    key={column.id}
                    value={column.column_name}
                  >
                    {column.column_name}
                  </option>
                ))}
              </select>
            </div>

            <button
              type="button"
              onClick={handleAddColumn}
              disabled={
                !columnToAdd ||
                bulkUpdateMutation.isPending
              }
              className="rounded-lg border border-blue-300 bg-white px-4 py-2.5 text-sm font-medium text-blue-700 hover:bg-blue-100 disabled:cursor-not-allowed disabled:opacity-40"
            >
              Add column
            </button>
          </div>

          {selectedColumnNames.length > 0 ? (
            <div className="mt-4 space-y-3">
              {selectedColumnNames.map((columnName) => (
                <div
                  key={columnName}
                  className="grid min-w-0 grid-cols-1 gap-3 rounded-lg border border-slate-200 bg-white p-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end"
                >
                  <div className="min-w-0">
                    <label
                      htmlFor={`bulk-value-${columnName}`}
                      className="mb-1.5 block text-sm font-medium text-slate-700"
                    >
                      New value for {columnName}
                    </label>

                    <input
                      id={`bulk-value-${columnName}`}
                      type="text"
                      value={editValues[columnName] ?? ""}
                      onChange={(event) =>
                        handleValueChange(
                          columnName,
                          event.target.value,
                        )
                      }
                      placeholder="Enter the new value"
                      disabled={bulkUpdateMutation.isPending}
                      className="w-full min-w-0 rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-800 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100 disabled:bg-slate-100"
                    />
                  </div>

                  <button
                    type="button"
                    onClick={() =>
                      handleRemoveColumn(columnName)
                    }
                    disabled={bulkUpdateMutation.isPending}
                    className="rounded-lg border border-red-200 px-3 py-2.5 text-sm font-medium text-red-700 hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    Remove
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <p className="mt-4 rounded-lg border border-dashed border-slate-300 bg-white p-4 text-sm text-slate-500">
              No columns selected yet. Choose a column above to
              start preparing your bulk update.
            </p>
          )}

          {error && (
            <div
              role="alert"
              className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700"
            >
              {error}
            </div>
          )}

          <div className="mt-5 flex flex-col gap-3 border-t border-blue-200 pt-4 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-xs text-slate-500">
              Maximum 500 records per request. Every changed cell
              is recorded in the audit history.
            </p>

            <button
              type="button"
              onClick={handleApplyBulkUpdate}
              disabled={
                selectedRecordIds.length === 0 ||
                selectedColumnNames.length === 0 ||
                bulkUpdateMutation.isPending
              }
              className="rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {bulkUpdateMutation.isPending
                ? "Applying changes..."
                : `Apply to ${selectedRecordIds.length} records`}
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
