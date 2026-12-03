
import {
  useState,
  type ChangeEvent,
  type FormEvent,
} from "react";
import axios from "axios";
import { Link, useNavigate } from "react-router-dom";

import DashboardLayout from "../components/DashboardLayout";
import { useAuth } from "../hooks/useAuth";
import { useUploadDataset } from "../hooks/useDatasets";
import { useDepartments } from "../hooks/useDepartments";

const MAX_FILE_SIZE = 50 * 1024 * 1024;

const ALLOWED_EXTENSIONS = [
  ".xlsx",
  ".xlsm",
  ".xls",
  ".csv",
];

function getErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;

    if (typeof detail === "string") {
      return detail;
    }

    if (typeof detail?.message === "string") {
      return detail.message;
    }

    return error.message || "The upload failed. Please try again.";
  }

  if (error instanceof Error) {
    return error.message;
  }

  return "An unexpected error occurred.";
}

function validateFile(file: File): string | null {
  const extension = file.name
    .slice(file.name.lastIndexOf("."))
    .toLowerCase();

  if (!ALLOWED_EXTENSIONS.includes(extension)) {
    return "Unsupported file type. Select an Excel or CSV file.";
  }

  if (file.size === 0) {
    return "The selected file is empty.";
  }

  if (file.size > MAX_FILE_SIZE) {
    return "The file exceeds the maximum allowed size of 50 MB.";
  }

  return null;
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`;
  }

  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }

  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export default function DatasetUploadPage() {
  const navigate = useNavigate();

  const { user } = useAuth();

  const uploadMutation = useUploadDataset();

  const isAdmin = user?.role === "admin";

  const departmentsQuery = useDepartments(isAdmin);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [datasetName, setDatasetName] = useState("");
  const [departmentId, setDepartmentId] = useState("");
  const [fileError, setFileError] = useState<string | null>(null);
  const [progress, setProgress] = useState(0);

  const employeeHasDepartment =
    isAdmin || (user !== null && user.department_id !== null);

  function handleFileChange(
    event: ChangeEvent<HTMLInputElement>,
  ) {
    const file = event.target.files?.[0] ?? null;

    setFileError(null);
    setSelectedFile(null);

    if (!file) {
      return;
    }

    const validationError = validateFile(file);

    if (validationError) {
      setFileError(validationError);
      event.target.value = "";
      return;
    }

    setSelectedFile(file);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!selectedFile) {
      setFileError("Please select a file to upload.");
      return;
    }

    const validationError = validateFile(selectedFile);

    if (validationError) {
      setFileError(validationError);
      return;
    }

    if (!employeeHasDepartment) {
      setFileError(
        "Your account does not have a department assigned. Please contact an administrator.",
      );
      return;
    }

    if (
      isAdmin &&
      departmentId !== "" &&
      !departmentsQuery.data?.some(
        (department) => department.id === Number(departmentId),
      )
    ) {
      setFileError(
        "Please select a valid department or leave the department unassigned.",
      );
      return;
    }

    setFileError(null);
    setProgress(0);

    try {
      await uploadMutation.mutateAsync({
        file: selectedFile,
        name: datasetName.trim() || undefined,
        ...(isAdmin && departmentId !== ""
          ? { department_id: Number(departmentId) }
          : {}),
        onUploadProgress: setProgress,
      });

      navigate("/datasets", {
        replace: true,
      });
    } catch {
      // The mutation error is displayed below.
    }
  }

  return (
    <DashboardLayout title="Upload Dataset">
      <div className="mx-auto max-w-3xl space-y-6">
        <div>
          <Link
            to="/datasets"
            className="text-sm font-medium text-blue-700 hover:text-blue-800"
          >
            ← Back to Dataset Library
          </Link>

          <h1 className="mt-4 text-2xl font-bold tracking-tight text-slate-900">
            Upload a Dataset
          </h1>

          <p className="mt-2 text-sm text-slate-500">
            Upload an Excel workbook or CSV file to begin working
            with your operational data.
          </p>
        </div>

        <form
          onSubmit={handleSubmit}
          className="space-y-6 rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
        >
          <div>
            <label
              htmlFor="dataset-file"
              className="mb-2 block text-sm font-semibold text-slate-700"
            >
              Select file
            </label>

            <label
              htmlFor="dataset-file"
              className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 px-6 py-10 text-center transition hover:border-blue-400 hover:bg-blue-50"
            >
              <span className="text-3xl text-blue-700">
                ↑
              </span>

              <span className="mt-3 text-sm font-semibold text-slate-800">
                Choose an Excel or CSV file
              </span>

              <span className="mt-2 text-xs text-slate-500">
                XLSX, XLSM, XLS or CSV · Maximum 50 MB
              </span>

              <input
                id="dataset-file"
                type="file"
                accept=".xlsx,.xlsm,.xls,.csv"
                onChange={handleFileChange}
                disabled={uploadMutation.isPending}
                className="sr-only"
              />
            </label>

            {selectedFile && (
              <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="break-all text-sm font-medium text-slate-800">
                  {selectedFile.name}
                </p>

                <p className="mt-1 text-xs text-slate-500">
                  {formatFileSize(selectedFile.size)}
                </p>
              </div>
            )}

            {fileError && (
              <p className="mt-2 text-sm text-red-600">
                {fileError}
              </p>
            )}
          </div>

          <div>
            <label
              htmlFor="dataset-name"
              className="mb-2 block text-sm font-semibold text-slate-700"
            >
              Dataset name
              <span className="ml-2 font-normal text-slate-400">
                Optional
              </span>
            </label>

            <input
              id="dataset-name"
              type="text"
              value={datasetName}
              onChange={(event) => setDatasetName(event.target.value)}
              placeholder="e.g. November 2026 Shipment Records"
              maxLength={255}
              disabled={uploadMutation.isPending}
              className="w-full rounded-lg border border-slate-300 px-4 py-3 text-sm text-slate-800 outline-none transition placeholder:text-slate-400 focus:border-blue-500 focus:ring-2 focus:ring-blue-100 disabled:bg-slate-100"
            />

            <p className="mt-2 text-xs text-slate-500">
              Leave this empty to use the original filename.
            </p>
          </div>

          {isAdmin && (
            <div>
              <label
                htmlFor="department"
                className="mb-2 block text-sm font-semibold text-slate-700"
              >
                Assign department
                <span className="ml-2 font-normal text-slate-400">
                  Optional
                </span>
              </label>

              <select
                id="department"
                value={departmentId}
                onChange={(event) => setDepartmentId(event.target.value)}
                disabled={
                  uploadMutation.isPending ||
                  departmentsQuery.isPending ||
                  departmentsQuery.isError
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-4 py-3 text-sm text-slate-800 outline-none transition focus:border-blue-500 focus:ring-2 focus:ring-blue-100 disabled:bg-slate-100"
              >
                <option value="">
                  No department assigned
                </option>

                {departmentsQuery.data?.map((department) => (
                  <option
                    key={department.id}
                    value={department.id}
                  >
                    {department.name}
                  </option>
                ))}
              </select>

              {departmentsQuery.isPending && (
                <p className="mt-2 text-xs text-slate-500">
                  Loading departments...
                </p>
              )}

              {departmentsQuery.isError && (
                <p className="mt-2 text-sm text-red-600">
                  Unable to load departments. You can still upload
                  without assigning one.
                </p>
              )}

              <p className="mt-2 text-xs text-slate-500">
                Administrators can assign the dataset to a department
                or leave it unassigned.
              </p>
            </div>
          )}

          {!isAdmin && (
            <div className="rounded-lg border border-blue-100 bg-blue-50 p-4">
              <p className="text-sm font-semibold text-blue-900">
                Department assignment
              </p>

              <p className="mt-1 text-sm text-blue-800">
                This dataset will automatically be assigned to
                your account's department.
              </p>
            </div>
          )}

          {!employeeHasDepartment && (
            <p className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
              Your account does not have a department assigned.
              Contact an administrator before uploading.
            </p>
          )}

          {uploadMutation.isPending && (
            <div>
              <div className="mb-2 flex items-center justify-between">
                <span className="text-sm font-medium text-slate-700">
                  Uploading file...
                </span>

                <span className="text-sm font-semibold tabular-nums text-blue-700">
                  {progress}%
                </span>
              </div>

              <div
                className="h-2 overflow-hidden rounded-full bg-slate-100"
                role="progressbar"
                aria-label="File upload progress"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={progress}
              >
                <div
                  className="h-full rounded-full bg-blue-600 transition-all duration-200"
                  style={{ width: `${progress}%` }}
                />
              </div>

              <p className="mt-2 text-xs text-slate-500">
                Please keep this page open while your file is uploading
                and being processed.
              </p>
            </div>
          )}

          {uploadMutation.isError && (
            <div
              role="alert"
              className="rounded-lg border border-red-200 bg-red-50 p-4"
            >
              <p className="text-sm font-semibold text-red-800">
                Upload failed
              </p>

              <p className="mt-1 text-sm text-red-700">
                {getErrorMessage(uploadMutation.error)}
              </p>
            </div>
          )}

          <div className="flex flex-col-reverse gap-3 border-t border-slate-100 pt-5 sm:flex-row sm:justify-end">
            <Link
              to="/datasets"
              className="rounded-lg border border-slate-300 px-5 py-3 text-center text-sm font-semibold text-slate-700 transition hover:bg-slate-50"
            >
              Cancel
            </Link>

            <button
              type="submit"
              disabled={
                uploadMutation.isPending ||
                !selectedFile ||
                !employeeHasDepartment
              }
              className="rounded-lg bg-blue-700 px-6 py-3 text-sm font-semibold text-white transition hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {uploadMutation.isPending
                ? "Uploading..."
                : "Upload dataset"}
            </button>
          </div>
        </form>
      </div>
    </DashboardLayout>
  );
}
