
import { useState } from "react";
import { Link } from "react-router-dom";
import DashboardLayout from "../components/DashboardLayout";
import { useDatasets } from "../hooks/useDatasets";

function formatFileSize(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`;
  }

  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }

  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatDate(value: string): string {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "Unknown date";
  }

  return date.toLocaleDateString();
}

function getErrorMessage(error: Error | null): string {
  return error?.message ?? "An unexpected error occurred.";
}

export default function DatasetLibraryPage() {
  const [page, setPage] = useState(1);
  const pageSize = 10;

  const datasetsQuery = useDatasets(page, pageSize);

  const datasets = datasetsQuery.data?.data ?? [];
  const pagination = datasetsQuery.data?.pagination;

  const totalPages = pagination?.total_pages ?? 0;

  return (
    <DashboardLayout title="Dataset Library">
      <section className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Dataset Library
          </h1>

          <p className="mt-2 text-sm text-slate-500">
            View and manage your uploaded operational datasets.
          </p>
        </div>

        <Link
          to="/datasets/upload"
          className="rounded-lg bg-blue-700 px-5 py-2.5 text-center text-sm font-semibold text-white transition hover:bg-blue-800"
        >
          Upload dataset
        </Link>
      </section>

      <section className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-sm font-medium text-slate-500">
            Total datasets
          </p>

          <p className="mt-3 text-2xl font-bold text-slate-900">
            {pagination?.total_records ?? "—"}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-sm font-medium text-slate-500">
            Current page
          </p>

          <p className="mt-3 text-2xl font-bold text-slate-900">
            {pagination ? `${pagination.page} / ${Math.max(totalPages, 1)}` : "—"}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-sm font-medium text-slate-500">
            Datasets on this page
          </p>

          <p className="mt-3 text-2xl font-bold text-slate-900">
            {datasets.length}
          </p>
        </div>
      </section>

      <section className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-col gap-2 border-b border-slate-100 px-5 py-5 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="font-bold text-slate-900">
              All datasets
            </h2>

            <p className="mt-1 text-xs text-slate-500">
              Your accessible uploaded workbooks and files.
            </p>
          </div>

          <button
            type="button"
            onClick={() => datasetsQuery.refetch()}
            disabled={datasetsQuery.isFetching}
            className="w-fit rounded-lg border border-slate-200 px-3 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-50 disabled:opacity-50"
          >
            {datasetsQuery.isFetching ? "Refreshing..." : "Refresh"}
          </button>
        </div>

        {datasetsQuery.isPending ? (
          <div className="px-5 py-16 text-center">
            <p className="text-sm font-medium text-slate-700">
              Loading datasets...
            </p>

            <p className="mt-2 text-xs text-slate-400">
              Please wait while we retrieve your data.
            </p>
          </div>
        ) : datasetsQuery.isError ? (
          <div className="px-5 py-12 text-center">
            <h3 className="font-semibold text-red-700">
              Unable to load datasets
            </h3>

            <p className="mx-auto mt-2 max-w-lg text-sm text-slate-500">
              {getErrorMessage(datasetsQuery.error)}
            </p>

            <button
              type="button"
              onClick={() => datasetsQuery.refetch()}
              className="mt-5 rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white transition hover:bg-blue-800"
            >
              Try again
            </button>
          </div>
        ) : datasets.length === 0 ? (
          <div className="px-5 py-16 text-center">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-blue-50 text-xl text-blue-700">
              ▤
            </div>

            <h3 className="mt-4 font-semibold text-slate-900">
              No datasets yet
            </h3>

            <p className="mt-2 text-sm text-slate-500">
              Uploaded Excel and CSV files will appear here.
            </p>
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[850px] text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-5 py-4 font-semibold">Dataset</th>
                    <th className="px-5 py-4 font-semibold">File type</th>
                    <th className="px-5 py-4 font-semibold">Size</th>
                    <th className="px-5 py-4 font-semibold">Rows</th>
                    <th className="px-5 py-4 font-semibold">Columns</th>
                    <th className="px-5 py-4 font-semibold">Status</th>
                    <th className="px-5 py-4 font-semibold">Uploaded</th>
                  </tr>
                </thead>

                <tbody className="divide-y divide-slate-100">
                  {datasets.map((dataset) => (
                    <tr
                      key={dataset.id}
                      className="transition hover:bg-slate-50"
                    >
                      <td className="px-5 py-4">
                        <Link
                          to={`/datasets/${dataset.id}`}
                          className="font-semibold text-blue-700 hover:text-blue-900 hover:underline"
                        >
                          {dataset.name}
                        </Link>

                        <p className="mt-1 text-xs text-slate-400">
                          {dataset.original_filename}
                        </p>
                      </td>

                      <td className="px-5 py-4 uppercase text-slate-600">
                        {dataset.file_type}
                      </td>

                      <td className="px-5 py-4 text-slate-600">
                        {formatFileSize(dataset.file_size)}
                      </td>

                      <td className="px-5 py-4 tabular-nums text-slate-600">
                        {dataset.row_count.toLocaleString()}
                      </td>

                      <td className="px-5 py-4 tabular-nums text-slate-600">
                        {dataset.column_count.toLocaleString()}
                      </td>

                      <td className="px-5 py-4">
                        <span className="inline-flex rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium capitalize text-slate-700">
                          {dataset.status}
                        </span>
                      </td>

                      <td className="px-5 py-4 whitespace-nowrap text-slate-600">
                        {formatDate(dataset.created_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="flex flex-col gap-3 border-t border-slate-100 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-xs text-slate-500">
                Showing {datasets.length} of {pagination?.total_records ?? 0} datasets
              </p>

              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={() => setPage((current) => Math.max(1, current - 1))}
                  disabled={page <= 1 || datasetsQuery.isFetching}
                  className="rounded-lg border border-slate-200 px-3 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  Previous
                </button>

                <span className="text-xs font-medium text-slate-500">
                  Page {pagination?.page ?? page} of {Math.max(totalPages, 1)}
                </span>

                <button
                  type="button"
                  onClick={() => setPage((current) => current + 1)}
                  disabled={
                    page >= totalPages || datasetsQuery.isFetching
                  }
                  className="rounded-lg border border-slate-200 px-3 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  Next
                </button>
              </div>
            </div>
          </>
        )}
      </section>
    </DashboardLayout>
  );
}
