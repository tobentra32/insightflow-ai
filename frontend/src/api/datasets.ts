
import { apiClient } from "./client";

import type {
  ApiMessageResponse,
  DatasetAuditLogListResponse,
  DatasetBulkRecordUpdateRequest,
  DatasetBulkRecordUpdateResponse,
  DatasetColumn,
  DatasetDetail,
  DatasetListResponse,
  DatasetRecord,
  DatasetRecordListResponse,
  DatasetRecordUpdateRequest,
  DatasetSheet,
  DatasetUpdateRequest,
  DatasetUploadResponse,
} from "../types/dataset";

export type RecordFilterOperator =
  | "eq"
  | "ne"
  | "contains"
  | "gt"
  | "gte"
  | "lt"
  | "lte"
  | "isnull";

export type RecordFilterValue =
  | string
  | number
  | boolean
  | null;

export type SheetRecordFilters = Record<
  string,
  Partial<Record<RecordFilterOperator, RecordFilterValue>>
>;

// Profiling statistics for one worksheet column.
export interface DatasetColumnProfile {
  column_name: string;
  column_index: number;
  data_type: string;

  total_values: number;
  missing_count: number;
  missing_percentage: number;

  unique_count: number;
  unique_percentage: number;

  numeric_min: number | null;
  numeric_max: number | null;
  numeric_average: number | null;
}

// Complete profiling results for one worksheet.
export interface DatasetSheetProfile {
  sheet_id: number;
  sheet_name: string;

  total_rows: number;
  total_columns: number;

  columns: DatasetColumnProfile[];
}

interface GetDatasetsParams {
  page?: number;
  page_size?: number;
}

interface GetSheetRecordsParams {
  page?: number;
  page_size?: number;
  sort_by?: string;
  sort_order?: "asc" | "desc";
  filters?: SheetRecordFilters;
}

interface UploadDatasetParams {
  file: File;
  name?: string;
  department_id?: number;
  onUploadProgress?: (percentage: number) => void;
}

export async function getDatasets(
  params: GetDatasetsParams = {},
): Promise<DatasetListResponse> {
  const response = await apiClient.get<DatasetListResponse>(
    "/api/datasets",
    { params },
  );

  return response.data;
}

export async function getDataset(
  datasetId: number,
): Promise<DatasetDetail> {
  const response = await apiClient.get<DatasetDetail>(
    `/api/datasets/${datasetId}`,
  );

  return response.data;
}

export async function getDatasetSheets(
  datasetId: number,
): Promise<DatasetSheet[]> {
  const response = await apiClient.get<DatasetSheet[]>(
    `/api/datasets/${datasetId}/sheets`,
  );

  return response.data;
}

export async function getSheetColumns(
  sheetId: number,
): Promise<DatasetColumn[]> {
  const response = await apiClient.get<DatasetColumn[]>(
    `/api/sheets/${sheetId}/columns`,
  );

  return response.data;
}

// Retrieve calculated profiling statistics for a worksheet.
export async function getSheetProfile(
  sheetId: number,
): Promise<DatasetSheetProfile> {
  const response = await apiClient.get<DatasetSheetProfile>(
    `/api/sheets/${sheetId}/profile`,
  );

  return response.data;
}

export async function getSheetRecords(
  sheetId: number,
  params: GetSheetRecordsParams = {},
): Promise<DatasetRecordListResponse> {
  const { filters, ...queryParams } = params;

  const response = await apiClient.get<DatasetRecordListResponse>(
    `/api/sheets/${sheetId}/records`,
    {
      params: {
        ...queryParams,
        filters: filters && Object.keys(filters).length > 0
          ? JSON.stringify(filters)
          : undefined,
      },
    },
  );

  return response.data;
}

// Update selected fields in an existing worksheet record.
export async function updateSheetRecord(
  sheetId: number,
  recordId: number,
  data: DatasetRecordUpdateRequest,
): Promise<DatasetRecord> {
  const response = await apiClient.patch<DatasetRecord>(
    `/api/sheets/${sheetId}/records/${recordId}`,
    data,
  );

  return response.data;
}

// Apply the same cell changes to multiple worksheet records.
export async function bulkUpdateSheetRecords(
  sheetId: number,
  data: DatasetBulkRecordUpdateRequest,
): Promise<DatasetBulkRecordUpdateResponse> {
  const response =
    await apiClient.post<DatasetBulkRecordUpdateResponse>(
      `/api/sheets/${sheetId}/records/bulk-update`,
      data,
    );

  return response.data;
}

export async function getDatasetAuditLogs(
  datasetId: number,
  skip = 0,
  limit = 50,
): Promise<DatasetAuditLogListResponse> {
  const response = await apiClient.get<DatasetAuditLogListResponse>(
    `/api/datasets/${datasetId}/audit-logs`,
    { params: { skip, limit } },
  );

  return response.data;
}

export async function uploadDataset(
  params: UploadDatasetParams,
): Promise<DatasetUploadResponse> {
  const formData = new FormData();

  formData.append("file", params.file);

  if (params.name?.trim()) {
    formData.append("name", params.name.trim());
  }

  if (params.department_id !== undefined) {
    formData.append("department_id", String(params.department_id));
  }

  const response = await apiClient.post<DatasetUploadResponse>(
    "/api/datasets/upload",
    formData,
    {
      onUploadProgress: (event) => {
        const total = event.total ?? params.file.size;

        if (total <= 0) {
          return;
        }

        const percentage = Math.min(
          100,
          Math.round((event.loaded / total) * 100),
        );

        params.onUploadProgress?.(percentage);
      },
    },
  );

  return response.data;
}

export async function updateDataset(
  datasetId: number,
  data: DatasetUpdateRequest,
): Promise<DatasetDetail> {
  const response = await apiClient.patch<DatasetDetail>(
    `/api/datasets/${datasetId}`,
    data,
  );

  return response.data;
}

export async function deleteDataset(
  datasetId: number,
): Promise<ApiMessageResponse> {
  const response = await apiClient.delete<ApiMessageResponse>(
    `/api/datasets/${datasetId}`,
  );

  return response.data;
}
