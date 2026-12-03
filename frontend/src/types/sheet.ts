
export type DatasetCleaningOperation =
  | "trim_whitespace"
  | "change_text_case"
  | "replace_values"
  | "fill_missing_values"
  | "remove_duplicate_rows"
  | "convert_data_type";

export type DatasetCleaningTextCase =
  | "uppercase"
  | "lowercase"
  | "title_case";

export type CleaningTargetDataType =
  | "string"
  | "integer"
  | "float"
  | "boolean"
  | "date"
  | "datetime";

export type CleaningFillValue = string | number | boolean;

// ---------------------------------------------------------
// DATA QUALITY TYPES
// ---------------------------------------------------------

export interface DatasetColumnQuality {
  column_name: string;
  column_index: number;
  data_type: string;

  missing_count: number;
  invalid_count: number;
  duplicate_count: number;
}

export type DatasetQualityCheckType =
  | "missing_values"
  | "duplicate_rows"
  | "duplicate_values"
  | "invalid_numeric"
  | "numeric_outliers";

export type DatasetQualitySeverity =
  | "error"
  | "warning"
  | "info";

export interface DatasetQualityIssue {
  check_type: DatasetQualityCheckType;
  severity: DatasetQualitySeverity;

  column_name: string | null;
  message: string;

  affected_count: number;
  affected_row_indices: number[];

  sample_values: unknown[];
}

export interface DatasetSheetQuality {
  sheet_id: number;
  sheet_name: string;

  total_rows: number;
  total_columns: number;

  total_issues: number;
  error_count: number;
  warning_count: number;
  info_count: number;

  results_truncated: boolean;

  columns: DatasetColumnQuality[];
  issues: DatasetQualityIssue[];
}

// ---------------------------------------------------------
// DATA CLEANING REQUEST TYPES
// ---------------------------------------------------------

export interface DatasetCleaningPreviewRequest {
  operation: DatasetCleaningOperation;

  column_names?: string[] | null;

  text_case?: DatasetCleaningTextCase | null;

  find_value?: string | null;
  replacement_value?: string | null;

  fill_value?: CleaningFillValue | null;

  target_data_type?: CleaningTargetDataType | null;
}

export interface DatasetCleaningApplyRequest
  extends DatasetCleaningPreviewRequest {
  expected_fingerprint: string;
}

// ---------------------------------------------------------
// DATA CLEANING PREVIEW TYPES
// ---------------------------------------------------------

export interface DatasetCleaningChange {
  record_id: number;
  row_index: number;
  column_name: string;

  old_value: unknown;
  new_value: unknown;
}

export interface DatasetCleaningInvalidValue {
  record_id: number;
  row_index: number;
  column_name: string;

  original_value: unknown;
  reason: string;
}

export interface DatasetDuplicateRow {
  duplicate_record_id: number;
  duplicate_row_index: number;

  retained_record_id: number;
  retained_row_index: number;

  original_data: Record<string, unknown>;
}

export interface DatasetCleaningPreview {
  sheet_id: number;
  sheet_name: string;

  operation: DatasetCleaningOperation;

  text_case: DatasetCleaningTextCase | null;

  find_value: string | null;
  replacement_value: string | null;

  fill_value: CleaningFillValue | null;

  target_data_type: CleaningTargetDataType | null;

  total_rows: number;
  total_columns: number;

  affected_cells: number;
  affected_rows: number;

  results_truncated: boolean;

  preview_fingerprint: string;

  changes: DatasetCleaningChange[];

  invalid_count: number;
  invalid_values: DatasetCleaningInvalidValue[];

  duplicate_count: number;
  duplicates: DatasetDuplicateRow[];
}

// ---------------------------------------------------------
// DATA CLEANING APPLY RESPONSE
// ---------------------------------------------------------

export interface DatasetCleaningApplyResponse {
  sheet_id: number;

  operation: DatasetCleaningOperation;

  text_case: DatasetCleaningTextCase | null;

  find_value: string | null;
  replacement_value: string | null;

  fill_value: CleaningFillValue | null;

  target_data_type: CleaningTargetDataType | null;

  affected_cells: number;
  affected_rows: number;
  updated_records: number;

  deleted_records?: number;

  message: string;
}
