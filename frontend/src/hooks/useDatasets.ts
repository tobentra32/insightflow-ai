
import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import {
  applySheetCleaning,
  getSheetQuality,
  getSheetRecordAuditLogs,
  previewSheetCleaning,
} from "../api/sheets";

import {
  bulkUpdateSheetRecords,
  deleteDataset,
  getDataset,
  getDatasetAuditLogs,
  getDatasets,
  getDatasetSheets,
  getSheetColumns,
  getSheetProfile,
  getSheetRecords,
  updateDataset,
  updateSheetRecord,
  uploadDataset,
} from "../api/datasets";

import type { SheetRecordFilters } from "../api/datasets";

import type {
  DatasetBulkRecordUpdateRequest,
  DatasetRecordUpdateRequest,
  DatasetUpdateRequest,
} from "../types/dataset";

import type {
  DatasetCleaningApplyRequest,
  DatasetCleaningPreviewRequest,
} from "../types/sheet";

// Central location for all dataset-related query keys.
export const DATASET_QUERY_KEYS = {
  all: ["datasets"] as const,

  lists: () => [...DATASET_QUERY_KEYS.all, "list"] as const,

  list: (page: number, pageSize: number) =>
    [...DATASET_QUERY_KEYS.lists(), { page, pageSize }] as const,

  details: () => [...DATASET_QUERY_KEYS.all, "detail"] as const,

  detail: (datasetId: number) =>
    [...DATASET_QUERY_KEYS.details(), datasetId] as const,

  sheets: (datasetId: number) =>
    [...DATASET_QUERY_KEYS.all, "sheets", datasetId] as const,

  columns: (sheetId: number) =>
    [...DATASET_QUERY_KEYS.all, "columns", sheetId] as const,

  profile: (sheetId: number) =>
    [...DATASET_QUERY_KEYS.all, "profile", sheetId] as const,

  quality: (sheetId: number) =>
    [...DATASET_QUERY_KEYS.all, "quality", sheetId] as const,

  records: (
    sheetId: number,
    page: number,
    pageSize: number,
    sortBy: string | null,
    sortOrder: "asc" | "desc",
    filters?: SheetRecordFilters,
  ) =>
    [
      ...DATASET_QUERY_KEYS.all,
      "records",
      sheetId,
      {
        page,
        pageSize,
        sortBy,
        sortOrder,
        filters: JSON.stringify(filters ?? {}),
      },
    ] as const,

  auditLogs: (datasetId: number, skip: number, limit: number) =>
    [
      ...DATASET_QUERY_KEYS.all,
      "audit-logs",
      datasetId,
      { skip, limit },
    ] as const,

  recordAuditLogs: (
    sheetId: number,
    recordId: number,
    skip: number,
    limit: number,
  ) =>
    [
      ...DATASET_QUERY_KEYS.all,
      "record-audit-logs",
      sheetId,
      recordId,
      { skip, limit },
    ] as const,
};

// Retrieve the paginated dataset library.
export function useDatasets(page = 1, pageSize = 10) {
  return useQuery({
    queryKey: DATASET_QUERY_KEYS.list(page, pageSize),

    queryFn: () =>
      getDatasets({
        page,
        page_size: pageSize,
      }),
  });
}

// Retrieve one dataset.
export function useDataset(datasetId: number) {
  return useQuery({
    queryKey: DATASET_QUERY_KEYS.detail(datasetId),

    queryFn: () => getDataset(datasetId),

    enabled: datasetId > 0,
  });
}

// Retrieve the worksheets belonging to a dataset.
export function useDatasetSheets(datasetId: number) {
  return useQuery({
    queryKey: DATASET_QUERY_KEYS.sheets(datasetId),

    queryFn: () => getDatasetSheets(datasetId),

    enabled: datasetId > 0,
  });
}

// Retrieve the columns belonging to a worksheet.
export function useSheetColumns(sheetId: number) {
  return useQuery({
    queryKey: DATASET_QUERY_KEYS.columns(sheetId),

    queryFn: () => getSheetColumns(sheetId),

    enabled: sheetId > 0,
  });
}

// Retrieve profiling statistics for a worksheet.
export function useSheetProfile(sheetId: number) {
  return useQuery({
    queryKey: DATASET_QUERY_KEYS.profile(sheetId),

    queryFn: () => getSheetProfile(sheetId),

    enabled: sheetId > 0,

    staleTime: 30_000,
  });
}

// Retrieve data quality analysis for a worksheet.
export function useSheetQuality(sheetId: number) {
  return useQuery({
    queryKey: DATASET_QUERY_KEYS.quality(sheetId),

    queryFn: () => getSheetQuality(sheetId),

    enabled: sheetId > 0,

    staleTime: 30_000,
  });
}

// Retrieve a page of worksheet records with optional sorting and filtering.
export function useSheetRecords(
  sheetId: number,
  page = 1,
  pageSize = 25,
  sortBy: string | null = null,
  sortOrder: "asc" | "desc" = "asc",
  filters?: SheetRecordFilters,
) {
  return useQuery({
    queryKey: DATASET_QUERY_KEYS.records(
      sheetId,
      page,
      pageSize,
      sortBy,
      sortOrder,
      filters,
    ),

    queryFn: () =>
      getSheetRecords(sheetId, {
        page,
        page_size: pageSize,
        sort_by: sortBy ?? undefined,
        sort_order: sortOrder,
        filters,
      }),

    enabled: sheetId > 0,
  });
}

// Retrieve dataset audit history.
export function useDatasetAuditLogs(
  datasetId: number,
  skip = 0,
  limit = 50,
) {
  return useQuery({
    queryKey: DATASET_QUERY_KEYS.auditLogs(
      datasetId,
      skip,
      limit,
    ),

    queryFn: () =>
      getDatasetAuditLogs(datasetId, skip, limit),

    enabled: datasetId > 0,
  });
}

// Retrieve audit history for one worksheet record.
export function useSheetRecordAuditLogs(
  sheetId: number,
  recordId: number,
  skip = 0,
  limit = 50,
) {
  return useQuery({
    queryKey: DATASET_QUERY_KEYS.recordAuditLogs(
      sheetId,
      recordId,
      skip,
      limit,
    ),

    queryFn: () =>
      getSheetRecordAuditLogs(
        sheetId,
        recordId,
        skip,
        limit,
      ),

    enabled: sheetId > 0 && recordId > 0,

    staleTime: 30_000,
  });
}

// Preview a cleaning operation without modifying worksheet data.
export function usePreviewSheetCleaning() {
  return useMutation({
    mutationFn: ({
      sheetId,
      data,
    }: {
      sheetId: number;
      data: DatasetCleaningPreviewRequest;
    }) => previewSheetCleaning(sheetId, data),
  });
}

// Apply a previously previewed cleaning operation.
export function useApplySheetCleaning() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      sheetId,
      data,
    }: {
      sheetId: number;
      data: DatasetCleaningApplyRequest;
    }) => applySheetCleaning(sheetId, data),

    onSuccess: async (_response, variables) => {
      const sheetId = variables.sheetId;

      // Refresh every cached records page, sorting variation,
      // and filter variation for this worksheet.
      const invalidations = [
        queryClient.invalidateQueries({
          queryKey: [
            ...DATASET_QUERY_KEYS.all,
            "records",
            sheetId,
          ],
        }),

        // Refresh audit history for records in this worksheet.
        queryClient.invalidateQueries({
          queryKey: [
            ...DATASET_QUERY_KEYS.all,
            "record-audit-logs",
            sheetId,
          ],
        }),

        // Cleaning can change column statistics and metadata.
        queryClient.invalidateQueries({
          queryKey: DATASET_QUERY_KEYS.columns(sheetId),
        }),

        // Refresh the worksheet profile.
        queryClient.invalidateQueries({
          queryKey: DATASET_QUERY_KEYS.profile(sheetId),
        }),

        // Refresh the data quality report.
        queryClient.invalidateQueries({
          queryKey: DATASET_QUERY_KEYS.quality(sheetId),
        }),

        // Duplicate removal can change worksheet row counts.
        queryClient.invalidateQueries({
          queryKey: [
            ...DATASET_QUERY_KEYS.all,
            "sheets",
          ],
        }),

        // Refresh dataset details and library counts.
        queryClient.invalidateQueries({
          queryKey: DATASET_QUERY_KEYS.details(),
        }),

        queryClient.invalidateQueries({
          queryKey: DATASET_QUERY_KEYS.lists(),
        }),
      ];

      await Promise.all(invalidations);
    },
  });
}

// Upload a new dataset.
export function useUploadDataset() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: uploadDataset,

    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: DATASET_QUERY_KEYS.lists(),
      });
    },
  });
}

// Rename an existing dataset.
export function useUpdateDataset() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      datasetId,
      data,
    }: {
      datasetId: number;
      data: DatasetUpdateRequest;
    }) => updateDataset(datasetId, data),

    onSuccess: async (updatedDataset, variables) => {
      queryClient.setQueryData(
        DATASET_QUERY_KEYS.detail(variables.datasetId),
        updatedDataset,
      );

      await queryClient.invalidateQueries({
        queryKey: DATASET_QUERY_KEYS.lists(),
      });
    },
  });
}

// Update an individual worksheet record.
export function useUpdateSheetRecord() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      sheetId,
      recordId,
      data,
    }: {
      sheetId: number;
      recordId: number;
      data: DatasetRecordUpdateRequest;
    }) => updateSheetRecord(sheetId, recordId, data),

    onSuccess: async (_updatedRecord, variables) => {
      // Refresh every cached page, sorting variation, and filter variation.
      await queryClient.invalidateQueries({
        queryKey: [
          ...DATASET_QUERY_KEYS.all,
          "records",
          variables.sheetId,
        ],
      });

      // Refresh related metadata and profiling after a record edit.
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: [...DATASET_QUERY_KEYS.all, "sheets"],
        }),
        queryClient.invalidateQueries({
          queryKey: DATASET_QUERY_KEYS.details(),
        }),
        queryClient.invalidateQueries({
          queryKey: DATASET_QUERY_KEYS.profile(variables.sheetId),
        }),
        queryClient.invalidateQueries({
          queryKey: DATASET_QUERY_KEYS.quality(variables.sheetId),
        }),
        queryClient.invalidateQueries({
          queryKey: [
            ...DATASET_QUERY_KEYS.all,
            "record-audit-logs",
            variables.sheetId,
          ],
        }),
      ]);
    },
  });
}

// Apply the same changes to multiple worksheet records.
export function useBulkUpdateSheetRecords() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      sheetId,
      data,
    }: {
      sheetId: number;
      data: DatasetBulkRecordUpdateRequest;
    }) => bulkUpdateSheetRecords(sheetId, data),

    onSuccess: async (_response, variables) => {
      const sheetId = variables.sheetId;

      // Refresh every cached records page, sorting variation,
      // and filter variation for this worksheet.
      const invalidations = [
        queryClient.invalidateQueries({
          queryKey: [
            ...DATASET_QUERY_KEYS.all,
            "records",
            sheetId,
          ],
        }),

        // Refresh record audit histories for this worksheet.
        queryClient.invalidateQueries({
          queryKey: [
            ...DATASET_QUERY_KEYS.all,
            "record-audit-logs",
            sheetId,
          ],
        }),

        // Bulk editing may change column uniqueness and null counts.
        queryClient.invalidateQueries({
          queryKey: DATASET_QUERY_KEYS.columns(sheetId),
        }),

        // Refresh the worksheet profiling statistics.
        queryClient.invalidateQueries({
          queryKey: DATASET_QUERY_KEYS.profile(sheetId),
        }),

        // Refresh the data quality report.
        queryClient.invalidateQueries({
          queryKey: DATASET_QUERY_KEYS.quality(sheetId),
        }),

        // Refresh worksheet and dataset information.
        queryClient.invalidateQueries({
          queryKey: [
            ...DATASET_QUERY_KEYS.all,
            "sheets",
          ],
        }),

        queryClient.invalidateQueries({
          queryKey: DATASET_QUERY_KEYS.details(),
        }),

        queryClient.invalidateQueries({
          queryKey: DATASET_QUERY_KEYS.lists(),
        }),
      ];

      await Promise.all(invalidations);
    },
  });
}

// Delete an existing dataset.
export function useDeleteDataset() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: deleteDataset,

    onSuccess: async (_response, datasetId) => {
      await queryClient.invalidateQueries({
        queryKey: DATASET_QUERY_KEYS.lists(),
      });

      queryClient.removeQueries({
        queryKey: DATASET_QUERY_KEYS.detail(datasetId),
      });

      queryClient.removeQueries({
        queryKey: DATASET_QUERY_KEYS.sheets(datasetId),
      });

      queryClient.removeQueries({
        queryKey: [...DATASET_QUERY_KEYS.all, "audit-logs", datasetId],
      });
    },
  });
}
