
export interface Dataset {
  id: number;
  user_id: number | null;
  department_id: number | null;

  name: string;
  original_filename: string;
  file_type: string;

  file_size: number;
  row_count: number;
  column_count: number;

  status: string;
  profile: Record<string, unknown> | null;

  created_at: string;
  updated_at: string;
}

export type DatasetDetail = Dataset;

export interface DatasetUpdateRequest {
  name: string;
}

export interface DatasetSheet {
  id: number;
  dataset_id: number;

  sheet_name: string;
  sheet_index: number;

  row_count: number;
  column_count: number;

  profile: Record<string, unknown> | null;

  created_at: string;
}

export interface DatasetColumn {
  id: number;
  sheet_id: number;

  column_name: string;
  column_index: number;
  data_type: string;

  is_unique: boolean;
  null_count: number;
}

export interface DatasetRecordUpdateRequest {
  changes: Record<string, unknown>;
}

// Request sent when applying the same changes to multiple records.
export interface DatasetBulkRecordUpdateRequest {
  record_ids: number[];
  changes: Record<string, unknown>;
}

// Summary returned after a successful bulk-update operation.
export interface DatasetBulkRecordUpdateResponse {
  sheet_id: number;
  requested_count: number;
  updated_record_count: number;
  unchanged_record_count: number;
  updated_cell_count: number;
  updated_record_ids: number[];
}

export interface DatasetRecord {
  id: number;
  sheet_id: number;

  row_index: number;
  data: Record<string, unknown>;

  created_at: string;
  updated_at: string;
}

export interface PaginationMetadata {
  total_records: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface DatasetListResponse {
  data: Dataset[];
  pagination: PaginationMetadata;
}

export interface DatasetRecordListResponse {
  data: DatasetRecord[];
  pagination: PaginationMetadata;
}

export interface DatasetAuditLog {
  id: number;
  user_id: number | null;
  changed_by_name: string | null;
  action: string | null;
  entity_type: string | null;
  entity_id: number | null;
  field_name: string;
  old_value: unknown | null;
  new_value: unknown | null;
  changed_at: string;
}

export interface DatasetAuditLogListResponse {
  items: DatasetAuditLog[];
  total: number;
  skip: number;
  limit: number;
}

export interface DatasetRecordAuditLog {
  id: number;
  user_id: number | null;
  changed_by_name: string | null;
  action: string | null;
  entity_type: string;
  entity_id: number;
  field_name: string;
  old_value: unknown | null;
  new_value: unknown | null;
  changed_at: string;
}

export interface DatasetRecordAuditLogListResponse {
  items: DatasetRecordAuditLog[];
  total: number;
  skip: number;
  limit: number;
}

export interface DatasetUploadResponse {
  message: string;
  data: unknown;
}

export interface ApiMessageResponse {
  message: string;
  dataset_id?: number;
}
