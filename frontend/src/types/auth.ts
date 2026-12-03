
export interface AuthUser {
  id: number;
  name: string;
  email: string;
  role: string;
  department_id: number | null;
  is_active: boolean;
  must_change_password: boolean;
  created_at: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface LoginResponse {
  message: string;
  user: AuthUser;
}

export interface ChangePasswordRequest {
  current_password: string;
  new_password: string;
}

export interface ApiMessageResponse {
  message: string;
}
