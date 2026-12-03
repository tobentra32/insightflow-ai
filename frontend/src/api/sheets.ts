
import { apiClient } from "./client";

import type {
  DatasetRecordAuditLogListResponse,
} from "../types/dataset";

import type {
  DatasetCleaningApplyRequest,
  DatasetCleaningApplyResponse,
  DatasetCleaningPreview,
  DatasetCleaningPreviewRequest,
  DatasetSheetQuality,
} from "../types/sheet";

// ---------------------------------------------------------
// DATA QUALITY
// ---------------------------------------------------------

// Retrieve the data quality report for a worksheet.
export async function getSheetQuality(
  sheetId: number,
): Promise<DatasetSheetQuality> {
  const response = await apiClient.get<DatasetSheetQuality>(
    `/api/sheets/${sheetId}/quality`,
  );

  return response.data;
}

// ---------------------------------------------------------
// DATA CLEANING
// ---------------------------------------------------------

// Preview a cleaning operation without modifying worksheet data.
export async function previewSheetCleaning(
  sheetId: number,
  data: DatasetCleaningPreviewRequest,
): Promise<DatasetCleaningPreview> {
  const response = await apiClient.post<DatasetCleaningPreview>(
    `/api/sheets/${sheetId}/clean/preview`,
    data,
  );

  return response.data;
}

// Apply a previously previewed cleaning operation.
export async function applySheetCleaning(
  sheetId: number,
  data: DatasetCleaningApplyRequest,
): Promise<DatasetCleaningApplyResponse> {
  const response = await apiClient.post<DatasetCleaningApplyResponse>(
    `/api/sheets/${sheetId}/clean/apply`,
    data,
  );

  return response.data;
}

// ---------------------------------------------------------
// RECORD AUDIT HISTORY
// ---------------------------------------------------------

// Retrieve the change history for one worksheet record.
export async function getSheetRecordAuditLogs(
  sheetId: number,
  recordId: number,
  skip = 0,
  limit = 50,
): Promise<DatasetRecordAuditLogListResponse> {
  const response = await apiClient.get<DatasetRecordAuditLogListResponse>(
    `/api/sheets/${sheetId}/records/${recordId}/audit-logs`,
    {
      params: {
        skip,
        limit,
      },
    },
  );

  return response.data;
}
