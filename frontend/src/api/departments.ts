
import { apiClient } from "./client";

import type { Department } from "../types/department";

export async function getDepartments(): Promise<Department[]> {
  const response = await apiClient.get<Department[]>(
    "/api/admin/departments",
  );

  return response.data;
}
