
import { useSheetQuality } from "../hooks/useDatasets";

import type {
  DatasetQualitySeverity,
} from "../types/sheet";

interface SheetQualityPanelProps {
  sheetId: number;
}

const SEVERITY_STYLES: Record<DatasetQualitySeverity, string> = {
  error: "border-red-200 bg-red-50 text-red-700",
  warning: "border-amber-200 bg-amber-50 text-amber-800",
  info: "border-blue-200 bg-blue-50 text-blue-700",
};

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

function formatCheckType(value: string): string {
  return value
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function getErrorMessage(error: unknown): string {
  if (error instanceof Error) {
    return error.message;
  }

  return "Unable to retrieve the worksheet quality report.";
}

export default function SheetQualityPanel({
  sheetId,
}: SheetQualityPanelProps) {
  const qualityQuery = useSheetQuality(sheetId);

  const report = qualityQuery.data;

  if (qualityQuery.isPending) {
    return (
      <section className="rounded-xl border border-slate-200 bg-white p-5">
        <h3 className="text-lg font-semibold text-slate-900">
          Data Quality
        </h3>

        <p className="mt-2 text-sm text-slate-500">
          Analyzing worksheet data quality...
        </p>
      </section>
    );
  }

  if (qualityQuery.isError) {
    return (
      <section className="rounded-xl border border-red-200 bg-red-50 p-5">
        <h3 className="text-lg font-semibold text-red-800">
          Unable to load Data Quality
        </h3>

        <p role="alert" className="mt-2 text-sm text-red-700">
          {getErrorMessage(qualityQuery.error)}
        </p>

        <button
          type="button"
          onClick={() => qualityQuery.refetch()}
          disabled={qualityQuery.isFetching}
          className="mt-4 rounded-lg border border-red-300 bg-white px-4 py-2 text-sm font-medium text-red-700 hover:bg-red-100 disabled:cursor-not-allowed disabled:opacity-50"
        >
          Try again
        </button>
      </section>
    );
  }

  if (!report) {
    return null;
  }

  return (
    <section className="min-w-0 rounded-xl border border-slate-200 bg-white p-4 sm:p-5">
      {/* Report heading */}
      <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h3 className="text-lg font-semibold text-slate-900">
            Data Quality
          </h3>

          <p className="mt-1 text-sm text-slate-500">
            Quality analysis for {report.sheet_name}.
          </p>
        </div>

        <button
          type="button"
          onClick={() => qualityQuery.refetch()}
          disabled={qualityQuery.isFetching}
          className="rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {qualityQuery.isFetching ? "Refreshing..." : "Refresh report"}
        </button>
      </div>

      {/* Quality summary */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
            Total issues
          </p>

          <p className="mt-2 text-2xl font-bold text-slate-900">
            {report.total_issues.toLocaleString()}
          </p>

          <p className="mt-1 text-xs text-slate-500">
            Across {report.total_columns} columns
          </p>
        </div>

        <div className="rounded-lg border border-red-200 bg-red-50 p-4">
          <p className="text-xs font-medium uppercase tracking-wide text-red-600">
            Errors
          </p>

          <p className="mt-2 text-2xl font-bold text-red-700">
            {report.error_count.toLocaleString()}
          </p>

          <p className="mt-1 text-xs text-red-600">
            Issues requiring attention
          </p>
        </div>

        <div className="rounded-lg border border-amber-200 bg-amber-50 p-4">
          <p className="text-xs font-medium uppercase tracking-wide text-amber-700">
            Warnings
          </p>

          <p className="mt-2 text-2xl font-bold text-amber-800">
            {report.warning_count.toLocaleString()}
          </p>

          <p className="mt-1 text-xs text-amber-700">
            Potential data concerns
          </p>
        </div>

        <div className="rounded-lg border border-blue-200 bg-blue-50 p-4">
          <p className="text-xs font-medium uppercase tracking-wide text-blue-700">
            Information
          </p>

          <p className="mt-2 text-2xl font-bold text-blue-800">
            {report.info_count.toLocaleString()}
          </p>

          <p className="mt-1 text-xs text-blue-700">
            Additional findings
          </p>
        </div>
      </div>

      {/* Truncation notice */}
      {report.results_truncated && (
        <div
          role="status"
          className="mt-5 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800"
        >
          This report contains more findings than are displayed.
          Some results have been omitted to limit the response size.
        </div>
      )}

      {/* No issues */}
      {report.total_issues === 0 && (
        <div className="mt-5 rounded-lg border border-green-200 bg-green-50 p-5">
          <h4 className="font-semibold text-green-800">
            No quality issues detected
          </h4>

          <p className="mt-1 text-sm text-green-700">
            The analysis did not identify any of the supported
            data quality issues in this worksheet.
          </p>
        </div>
      )}

      {/* Per-column quality statistics */}
      <div className="mt-6">
        <h4 className="mb-3 text-sm font-semibold text-slate-800">
          Column quality statistics
        </h4>

        {report.columns.length === 0 ? (
          <p className="rounded-lg bg-slate-50 p-4 text-sm text-slate-500">
            No column statistics are available.
          </p>
        ) : (
          <div className="max-w-full overflow-x-auto rounded-lg border border-slate-200">
            <table className="w-full min-w-[650px] border-collapse text-left text-sm">
              <thead>
                <tr className="bg-slate-50">
                  <th className="px-4 py-3 font-semibold text-slate-600">
                    Column
                  </th>

                  <th className="px-4 py-3 font-semibold text-slate-600">
                    Data type
                  </th>

                  <th className="px-4 py-3 text-right font-semibold text-slate-600">
                    Missing
                  </th>

                  <th className="px-4 py-3 text-right font-semibold text-slate-600">
                    Invalid
                  </th>

                  <th className="px-4 py-3 text-right font-semibold text-slate-600">
                    Duplicates
                  </th>
                </tr>
              </thead>

              <tbody>
                {report.columns.map((column) => (
                  <tr
                    key={column.column_index}
                    className="border-t border-slate-100 hover:bg-slate-50"
                  >
                    <td className="max-w-64 break-words px-4 py-3 font-medium text-slate-800">
                      {column.column_name}
                    </td>

                    <td className="px-4 py-3 text-slate-600">
                      {column.data_type}
                    </td>

                    <td className="px-4 py-3 text-right tabular-nums text-slate-700">
                      {column.missing_count.toLocaleString()}
                    </td>

                    <td className="px-4 py-3 text-right tabular-nums text-slate-700">
                      {column.invalid_count.toLocaleString()}
                    </td>

                    <td className="px-4 py-3 text-right tabular-nums text-slate-700">
                      {column.duplicate_count.toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Individual quality findings */}
      <div className="mt-6">
        <h4 className="mb-3 text-sm font-semibold text-slate-800">
          Detected quality issues
        </h4>

        {report.issues.length === 0 ? (
          <p className="rounded-lg bg-slate-50 p-4 text-sm text-slate-500">
            No individual quality findings to display.
          </p>
        ) : (
          <div className="space-y-3">
            {report.issues.map((issue, index) => (
              <article
                key={`${issue.check_type}-${issue.column_name ?? "sheet"}-${index}`}
                className="rounded-lg border border-slate-200 p-4"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded-full border px-2.5 py-1 text-xs font-semibold ${
                      SEVERITY_STYLES[issue.severity]
                    }`}
                  >
                    {issue.severity.toUpperCase()}
                  </span>

                  <span className="text-xs font-medium text-slate-500">
                    {formatCheckType(issue.check_type)}
                  </span>

                  {issue.column_name && (
                    <span className="rounded-md bg-slate-100 px-2 py-1 text-xs text-slate-700">
                      {issue.column_name}
                    </span>
                  )}
                </div>

                <p className="mt-3 text-sm leading-relaxed text-slate-800">
                  {issue.message}
                </p>

                <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-xs text-slate-500">
                  <span>
                    Affected:{" "}
                    <strong className="text-slate-700">
                      {issue.affected_count.toLocaleString()}
                    </strong>
                  </span>

                  {issue.affected_row_indices.length > 0 && (
                    <span>
                      Rows:{" "}
                      <strong className="text-slate-700">
                        {issue.affected_row_indices.join(", ")}
                      </strong>
                    </span>
                  )}
                </div>

                {issue.sample_values.length > 0 && (
                  <div className="mt-3 border-t border-slate-100 pt-3">
                    <p className="mb-2 text-xs font-semibold text-slate-600">
                      Sample values
                    </p>

                    <div className="flex flex-wrap gap-2">
                      {issue.sample_values.map((value, valueIndex) => (
                        <span
                          key={valueIndex}
                          className="max-w-full break-all rounded-md bg-slate-50 px-2.5 py-1.5 font-mono text-xs text-slate-700"
                        >
                          {formatValue(value)}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
