
import { useState } from "react";
import type { FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import axios from "axios";

import { useAuth } from "../hooks/useAuth";

interface ApiErrorResponse {
  detail?: string;
  message?: string;
}

function EyeIcon({ visible }: { visible: boolean }) {
  return visible ? (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="h-5 w-5"
      aria-hidden="true"
    >
      <path d="M3 3l18 18" />
      <path d="M10.6 10.6a2 2 0 002.8 2.8" />
      <path d="M9.9 5.2A10.8 10.8 0 0112 5c5 0 8.3 4.2 9.5 6.1a1.7 1.7 0 010 1.8 15.5 15.5 0 01-3.1 3.5" />
      <path d="M6.2 6.2a15.5 15.5 0 00-3.7 4.9 1.7 1.7 0 000 1.8C3.7 14.8 7 19 12 19a10.8 10.8 0 004.1-.8" />
    </svg>
  ) : (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="h-5 w-5"
      aria-hidden="true"
    >
      <path d="M2.5 12s3.5-7 9.5-7 9.5 7 9.5 7-3.5 7-9.5 7-9.5-7-9.5-7z" />
      <circle cx="12" cy="12" r="3" />
    </svg>
  );
}

export default function ChangePasswordPage() {
  const navigate = useNavigate();

  const { changePasswordMutation } = useAuth();

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const [showCurrentPassword, setShowCurrentPassword] = useState(false);
  const [showNewPassword, setShowNewPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

  const [errorMessage, setErrorMessage] = useState("");

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrorMessage("");

    if (newPassword.length < 12) {
      setErrorMessage(
        "Your new password must contain at least 12 characters.",
      );
      return;
    }

    if (newPassword !== confirmPassword) {
      setErrorMessage("The new passwords do not match.");
      return;
    }

    try {
      await changePasswordMutation.mutateAsync({
        current_password: currentPassword,
        new_password: newPassword,
      });

      navigate("/dashboard", { replace: true });
    } catch (error) {
      if (axios.isAxiosError<ApiErrorResponse>(error)) {
        setErrorMessage(
          error.response?.data?.detail ??
            error.response?.data?.message ??
            "Password change failed. Please try again.",
        );
      } else {
        setErrorMessage(
          "An unexpected error occurred. Please try again.",
        );
      }
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-gradient-to-br from-blue-50 via-slate-50 to-slate-100 px-5 py-10">
      <section className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-xl shadow-slate-200/60 sm:p-10">

        {/* Brand */}
        <div className="mb-8 flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-blue-700 text-lg font-extrabold text-white shadow-lg shadow-blue-700/20">
            IF
          </div>

          <div>
            <h1 className="text-xl font-bold tracking-tight text-slate-900">
              InsightFlow AI
            </h1>

            <p className="mt-1 text-xs text-slate-500">
              Logistics Intelligence Platform
            </p>
          </div>
        </div>

        {/* Heading */}
        <div className="mb-7">
          <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-amber-50 text-amber-600">
            <span className="text-xl font-bold">!</span>
          </div>

          <h2 className="text-2xl font-bold tracking-tight text-slate-900">
            Change your password
          </h2>

          <p className="mt-2 text-sm leading-6 text-slate-500">
            For security, you must replace your temporary password
            before continuing to your workspace.
          </p>
        </div>

        {/* Password form */}
        <form onSubmit={handleSubmit} className="space-y-5">

          {/* Current password */}
          <div>
            <label
              htmlFor="current-password"
              className="mb-2 block text-sm font-semibold text-slate-700"
            >
              Current password
            </label>

            <div className="relative">
              <input
                id="current-password"
                type={showCurrentPassword ? "text" : "password"}
                value={currentPassword}
                onChange={(event) =>
                  setCurrentPassword(event.target.value)
                }
                autoComplete="current-password"
                required
                disabled={changePasswordMutation.isPending}
                className="w-full rounded-lg border border-slate-300 px-4 py-3 pr-12 text-sm outline-none transition focus:border-blue-600 focus:ring-4 focus:ring-blue-100 disabled:bg-slate-100"
              />

              <button
                type="button"
                onClick={() =>
                  setShowCurrentPassword((previous) => !previous)
                }
                disabled={changePasswordMutation.isPending}
                aria-label={
                  showCurrentPassword
                    ? "Hide current password"
                    : "Show current password"
                }
                aria-pressed={showCurrentPassword}
                title={
                  showCurrentPassword
                    ? "Hide password"
                    : "Show password"
                }
                className="absolute inset-y-0 right-0 flex items-center px-4 text-slate-500 transition hover:text-blue-700 focus:outline-none focus:text-blue-700 disabled:cursor-not-allowed"
              >
                <EyeIcon visible={showCurrentPassword} />
              </button>
            </div>
          </div>

          {/* New password */}
          <div>
            <label
              htmlFor="new-password"
              className="mb-2 block text-sm font-semibold text-slate-700"
            >
              New password
            </label>

            <div className="relative">
              <input
                id="new-password"
                type={showNewPassword ? "text" : "password"}
                value={newPassword}
                onChange={(event) => setNewPassword(event.target.value)}
                autoComplete="new-password"
                minLength={12}
                maxLength={128}
                required
                disabled={changePasswordMutation.isPending}
                className="w-full rounded-lg border border-slate-300 px-4 py-3 pr-12 text-sm outline-none transition focus:border-blue-600 focus:ring-4 focus:ring-blue-100 disabled:bg-slate-100"
              />

              <button
                type="button"
                onClick={() =>
                  setShowNewPassword((previous) => !previous)
                }
                disabled={changePasswordMutation.isPending}
                aria-label={
                  showNewPassword
                    ? "Hide new password"
                    : "Show new password"
                }
                aria-pressed={showNewPassword}
                title={
                  showNewPassword ? "Hide password" : "Show password"
                }
                className="absolute inset-y-0 right-0 flex items-center px-4 text-slate-500 transition hover:text-blue-700 focus:outline-none focus:text-blue-700 disabled:cursor-not-allowed"
              >
                <EyeIcon visible={showNewPassword} />
              </button>
            </div>

            <p className="mt-2 text-xs text-slate-400">
              Use at least 12 characters.
            </p>
          </div>

          {/* Confirm new password */}
          <div>
            <label
              htmlFor="confirm-password"
              className="mb-2 block text-sm font-semibold text-slate-700"
            >
              Confirm new password
            </label>

            <div className="relative">
              <input
                id="confirm-password"
                type={showConfirmPassword ? "text" : "password"}
                value={confirmPassword}
                onChange={(event) =>
                  setConfirmPassword(event.target.value)
                }
                autoComplete="new-password"
                minLength={12}
                maxLength={128}
                required
                disabled={changePasswordMutation.isPending}
                className="w-full rounded-lg border border-slate-300 px-4 py-3 pr-12 text-sm outline-none transition focus:border-blue-600 focus:ring-4 focus:ring-blue-100 disabled:bg-slate-100"
              />

              <button
                type="button"
                onClick={() =>
                  setShowConfirmPassword((previous) => !previous)
                }
                disabled={changePasswordMutation.isPending}
                aria-label={
                  showConfirmPassword
                    ? "Hide confirmation password"
                    : "Show confirmation password"
                }
                aria-pressed={showConfirmPassword}
                title={
                  showConfirmPassword
                    ? "Hide password"
                    : "Show password"
                }
                className="absolute inset-y-0 right-0 flex items-center px-4 text-slate-500 transition hover:text-blue-700 focus:outline-none focus:text-blue-700 disabled:cursor-not-allowed"
              >
                <EyeIcon visible={showConfirmPassword} />
              </button>
            </div>
          </div>

          {errorMessage && (
            <div
              role="alert"
              className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm leading-5 text-red-700"
            >
              {errorMessage}
            </div>
          )}

          <button
            type="submit"
            disabled={
              changePasswordMutation.isPending ||
              !currentPassword ||
              !newPassword ||
              !confirmPassword
            }
            className="w-full rounded-lg bg-blue-700 px-4 py-3.5 text-sm font-semibold text-white shadow-md shadow-blue-700/20 transition hover:bg-blue-800 focus:outline-none focus:ring-4 focus:ring-blue-200 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {changePasswordMutation.isPending
              ? "Updating password..."
              : "Update password"}
          </button>
        </form>

        <div className="mt-7 border-t border-slate-100 pt-5">
          <p className="text-center text-xs leading-5 text-slate-400">
            Your account security is managed by InsightFlow AI.
          </p>
        </div>
      </section>
    </main>
  );
}
