
import { useQuery } from "@tanstack/react-query";

import { getDepartments } from "../api/departments";

export const DEPARTMENT_QUERY_KEY = ["departments"] as const;

export function useDepartments(enabled = true) {
  return useQuery({
    queryKey: DEPARTMENT_QUERY_KEY,
    queryFn: getDepartments,
    enabled,
  });
}
