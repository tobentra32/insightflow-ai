
import axios from "axios";
import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import {
  changePassword as changePasswordRequest,
  getCurrentUser,
  login as loginRequest,
  logout as logoutRequest,
} from "../api/auth";

import type {
  AuthUser,
  ChangePasswordRequest,
  LoginRequest,
} from "../types/auth";

export const AUTH_QUERY_KEY = ["auth", "me"] as const;

export function useAuth() {
  const queryClient = useQueryClient();

  // 1. Retrieve the currently authenticated employee.
  const currentUserQuery = useQuery<AuthUser | null>({
    queryKey: AUTH_QUERY_KEY,

    queryFn: async () => {
      try {
        return await getCurrentUser();
      } catch (error) {
        // A 401 means there is no valid authenticated session.
        if (
          axios.isAxiosError(error) &&
          error.response?.status === 401
        ) {
          return null;
        }

        // Network errors and server errors must remain visible.
        throw error;
      }
    },
  });

  // 2. Authenticate an employee.
  const loginMutation = useMutation({
    mutationFn: (credentials: LoginRequest) =>
      loginRequest(credentials),

    onSuccess: (response) => {
      queryClient.setQueryData<AuthUser | null>(
        AUTH_QUERY_KEY,
        response.user,
      );
    },
  });

  // 3. Log out the employee.
  const logoutMutation = useMutation({
    mutationFn: () => logoutRequest(),

    onSuccess: () => {
      // Remove cached application data after logout.
      queryClient.clear();

      queryClient.setQueryData<AuthUser | null>(
        AUTH_QUERY_KEY,
        null,
      );
    },
  });

  // 4. Change the employee's password.
  const changePasswordMutation = useMutation({
    mutationFn: (payload: ChangePasswordRequest) =>
      changePasswordRequest(payload),

    onSuccess: () => {
      queryClient.setQueryData<AuthUser | null>(
        AUTH_QUERY_KEY,
        (currentUser) => {
          if (!currentUser) {
            return currentUser;
          }

          return {
            ...currentUser,
            must_change_password: false,
          };
        },
      );
    },
  });

  const user = currentUserQuery.data ?? null;

  return {
    user,

    isAuthenticated: user !== null,
    isLoading: currentUserQuery.isPending,
    isUnauthenticated:
      currentUserQuery.isSuccess && user === null,

    isError: currentUserQuery.isError,
    error: currentUserQuery.error,

    loginMutation,
    logoutMutation,
    changePasswordMutation,

    refetchUser: currentUserQuery.refetch,
  };
}
