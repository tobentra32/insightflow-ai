
import { useState } from "react";

import { useSheetRecordAuditLogs } from "../hooks/useDatasets";

interface SheetRecordAuditHistoryProps {
  sheetId: number;
  recordId: number;
  rowIndex: number;
  onClose: () => void;
}

function formatAuditValue(value: unknown): string {
  if (value === null || value === undefined) {
    return "null";
  }

  if (typeof value === "object") {
    try {
      return JSON.stringify(value, null, 2);
    } catch {
      return "[Unable to display value]";
    }
  }

  return String(value);
}

function formatAction(action: string | null): string {
  if (!action) return "Change";

  return action
    .split("_")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

function formatDate(value: string): string {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return value;
  }

  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "medium",
  }).format(date);
}

function getErrorMessage(error: unknown): string {
  if (
    error &&
    typeof error === "object" &&
    "response" in error
  ) {
    const apiError = error as {
      response?: {
        data?: {
          detail?: unknown;
        };
      };
      message?: string;
    };

    if (typeof apiError.response?.data?.detail === "string") {
      return apiError.response.data.detail;
    }

    if (typeof apiError.message === "string") {
      return apiError.message;
    }
  }

  if (error instanceof Error) {
    return error.message;
  }

  return "Unable to retrieve this record's audit history.";
}

export default function SheetRecordAuditHistory({
  sheetId,
  recordId,
  rowIndex,
  onClose,
}: SheetRecordAuditHistoryProps) {
  const [skip, setSkip] = useState(0);
  const limit = 10;

  const auditQuery = useSheetRecordAuditLogs(
    sheetId,
    recordId,
    skip,
    limit,
  );

  const history = auditQuery.data;
  const entries = history?.items ?? [];

  const hasPrevious = skip > 0;
  const hasNext = history
    ? skip + entries.length < history.total
    : false;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-3 sm:p-6"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) {
          onClose();
        }
      }}
    >
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="record-audit-title"
        className="flex max-h-[90vh] w-full max-w-4xl flex-col overflow-hidden rounded-xl bg-white shadow-xl"
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-4 border-b border-slate-200 p-4 sm:p-6">
          <div>
            <h3
              id="record-audit-title"
              className="text-lg font-semibold text-slate-900"
            >
              Record audit history
            </h3>

            <p className="mt-1 text-sm text-slate-500">
              Worksheet row {rowIndex} · Record ID {recordId}
            </p>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close audit history"
            className="rounded-lg border border-slate-200 px-3 py-2 text-sm font-medium text-slate-600 hover:bg-slate-50"
          >
            Close
          </button>
        </div>

        {/* Refresh and content */}
        <div className="min-h-0 flex-1 overflow-y-auto p-4 sm:p-6">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-slate-500">
              {history
                ? `${history.total.toLocaleString()} audit ${
                    history.total === 1 ? "entry" : "entries"
                  }`
                : "Change history"}
            </p>

            <button
              type="button"
              onClick={() => auditQuery.refetch()}
              disabled={auditQuery.isFetching}
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {auditQuery.isFetching ? "Refreshing..." : "Refresh"}
            </button>
          </div>

          {/* Loading */}
          {auditQuery.isPending && (
            <div className="rounded-lg bg-slate-50 p-8 text-center text-sm text-slate-500">
              Loading record history...
            </div>
          )}

          {/* Error */}
          {auditQuery.isError && (
            <div
              role="alert"
              className="rounded-lg border border-red-200 bg-red-50 p-4"
            >
              <p className="text-sm text-red-700">
                {getErrorMessage(auditQuery.error)}
              </p>

              <button
                type="button"
                onClick={() => auditQuery.refetch()}
                className="mt-3 rounded-lg border border-red-300 bg-white px-3 py-2 text-xs font-medium text-red-700 hover:bg-red-100"
              >
                Try again
              </button>
            </div>
          )}

          {/* Empty history */}
          {auditQuery.isSuccess && entries.length === 0 && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-8 text-center">
              <h4 className="font-semibold text-slate-800">
                No audit history found
              </h4>

              <p className="mt-2 text-sm text-slate-500">
                No recorded changes were found for this worksheet record.
              </p>
            </div>
          )}

          {/* Audit entries */}
          {entries.length > 0 && (
            <div className="space-y-4">
              {entries.map((entry) => (
                <article
                  key={entry.id}
                  className="rounded-xl border border-slate-200 p-4 sm:p-5"
                >
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                    <div>
                      <h4 className="font-semibold text-slate-900">
                        {formatAction(entry.action)}
                      </h4>

                      <p className="mt-1 text-xs text-slate-500">
                        Field changed:{" "}
                        <strong className="text-slate-700">
                          {entry.field_name}
                        </strong>
                      </p>
                    </div>

                    <span className="text-xs text-slate-500">
                      {formatDate(entry.changed_at)}
                    </span>
                  </div>

                  {/* Old and new values */}
                  <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div className="min-w-0 rounded-lg border border-red-100 bg-red-50 p-3">
                      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-red-700">
                        Previous value
                      </p>

                      <pre className="whitespace-pre-wrap break-words text-sm text-red-800">
                        {formatAuditValue(entry.old_value)}
                      </pre>
                    </div>

                    <div className="min-w-0 rounded-lg border border-green-100 bg-green-50 p-3">
                      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-green-700">
                        New value
                      </p>

                      <pre className="whitespace-pre-wrap break-words text-sm text-green-800">
                        {formatAuditValue(entry.new_value)}
                      </pre>
                    </div>
                  </div>

                  {/* User information */}
                  <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-slate-100 pt-3 text-xs text-slate-500">
                    <span>
                      Changed by:{" "}
                      <strong className="text-slate-700">
                        {entry.changed_by_name ??
                          (entry.user_id !== null
                            ? `User #${entry.user_id}`
                            : "Unknown")}
                      </strong>
                    </span>

                    <span>
                      Audit ID:{" "}
                      <strong className="text-slate-700">
                        {entry.id}
                      </strong>
                    </span>
                  </div>
                </article>
              ))}
            </div>
          )}
        </div>

        {/* Pagination */}
        {history && history.total > limit && (
          <div className="flex items-center justify-between gap-3 border-t border-slate-200 p-4 sm:px-6">
            <p className="text-xs text-slate-500">
              Showing {skip + 1}–
              {Math.min(skip + entries.length, history.total)} of{" "}
              {history.total.toLocaleString()}
            </p>

            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setSkip((current) => Math.max(0, current - limit))}
                disabled={!hasPrevious || auditQuery.isFetching}
                className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
              >
                Previous
              </button>

              <button
                type="button"
                onClick={() => setSkip((current) => current + limit)}
                disabled={!hasNext || auditQuery.isFetching}
                className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
