
import { apiClient } from "./client";

import type {
  ApiMessageResponse,
  AuthUser,
  ChangePasswordRequest,
  LoginRequest,
  LoginResponse,
} from "../types/auth";

export async function login(
  credentials: LoginRequest,
): Promise<LoginResponse> {
  const response = await apiClient.post<LoginResponse>(
    "/api/auth/login",
    credentials,
  );

  return response.data;
}

export async function logout(): Promise<ApiMessageResponse> {
  const response = await apiClient.post<ApiMessageResponse>(
    "/api/auth/logout",
  );

  return response.data;
}

export async function getCurrentUser(): Promise<AuthUser> {
  const response = await apiClient.get<AuthUser>("/api/auth/me");

  return response.data;
}

export async function changePassword(
  payload: ChangePasswordRequest,
): Promise<ApiMessageResponse> {
  const response = await apiClient.post<ApiMessageResponse>(
    "/api/auth/change-password",
    payload,
  );

  return response.data;
}
