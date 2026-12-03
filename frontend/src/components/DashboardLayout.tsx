
import { useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { useAuth } from "../hooks/useAuth";

interface DashboardLayoutProps {
  title: string;
  children: ReactNode;
}

const navigationItems = [
  { label: "Overview", icon: "◫", path: "/dashboard" },
  { label: "Datasets", icon: "▤", path: "/datasets" },
  { label: "BL Verification", icon: "▧", path: null },
  { label: "Shipment Tracking", icon: "⇄", path: null },
  { label: "Analytics", icon: "▥", path: null },
];

export default function DashboardLayout({
  title,
  children,
}: DashboardLayoutProps) {
  const navigate = useNavigate();
  const location = useLocation();

  const { user, logoutMutation } = useAuth();

  const [logoutError, setLogoutError] = useState("");
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);

  function isActivePath(path: string | null) {
    if (!path) {
      return false;
    }

    return (
      location.pathname === path ||
      location.pathname.startsWith(`${path}/`)
    );
  }

  async function handleLogout() {
    setLogoutError("");
    setIsMobileMenuOpen(false);

    try {
      await logoutMutation.mutateAsync();
      navigate("/login", { replace: true });
    } catch {
      setLogoutError(
        "Unable to log out. Please check your connection and try again.",
      );
    }
  }

  function closeMobileMenu() {
    setIsMobileMenuOpen(false);
  }

  return (
    <div className="flex min-h-screen bg-slate-50">
      {/* Desktop sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col border-r border-slate-200 bg-white md:flex">
        <div className="flex h-20 shrink-0 items-center gap-3 border-b border-slate-100 px-6">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-blue-700 font-extrabold text-white">
            IF
          </div>

          <div className="min-w-0">
            <h1 className="font-bold tracking-tight text-slate-900">
              InsightFlow AI
            </h1>

            <p className="text-xs text-slate-500">
              Logistics Intelligence
            </p>
          </div>
        </div>

        <nav className="flex-1 space-y-2 px-4 py-6">
          <p className="mb-4 px-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
            Workspace
          </p>

          {navigationItems.map((item) => {
            const active = isActivePath(item.path);

            if (!item.path) {
              return (
                <div
                  key={item.label}
                  className="flex items-center gap-3 rounded-lg px-3 py-3 text-sm font-medium text-slate-400"
                >
                  <span className="text-lg">{item.icon}</span>
                  <span>{item.label}</span>

                  <span className="ml-auto text-[10px] text-slate-400">
                    Soon
                  </span>
                </div>
              );
            }

            return (
              <Link
                key={item.label}
                to={item.path}
                aria-current={active ? "page" : undefined}
                className={`flex items-center gap-3 rounded-lg px-3 py-3 text-sm font-medium transition ${
                  active
                    ? "bg-blue-50 text-blue-700"
                    : "text-slate-500 hover:bg-slate-50 hover:text-slate-800"
                }`}
              >
                <span className="text-lg">{item.icon}</span>
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-slate-100 p-4">
          <p className="text-xs leading-5 text-slate-400">
            InsightFlow AI
            <br />
            Internal Operations Platform
          </p>
        </div>
      </aside>

      {/* Main application area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Responsive header */}
        <header className="relative z-20 flex min-h-20 flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-3 sm:px-6 lg:px-8">
          <div className="min-w-0 flex-1">
            <p className="text-xs font-medium text-slate-400">
              Workspace
            </p>

            <h2 className="truncate text-base font-bold text-slate-900 sm:text-lg">
              {title}
            </h2>
          </div>

          <div className="flex shrink-0 items-center gap-2 sm:gap-4">
            {/* Mobile navigation button */}
            <button
              type="button"
              onClick={() =>
                setIsMobileMenuOpen((previous) => !previous)
              }
              aria-expanded={isMobileMenuOpen}
              aria-controls="mobile-navigation"
              aria-label={
                isMobileMenuOpen
                  ? "Close navigation menu"
                  : "Open navigation menu"
              }
              className="flex h-10 items-center gap-2 rounded-lg border border-slate-200 px-3 text-sm font-medium text-slate-600 transition hover:bg-slate-50 md:hidden"
            >
              <span className="text-lg">
                {isMobileMenuOpen ? "✕" : "☰"}
              </span>

              <span className="hidden xs:inline">
                {isMobileMenuOpen ? "Close" : "Menu"}
              </span>
            </button>

            {/* User information */}
            <div className="hidden text-right sm:block">
              <p className="max-w-40 truncate text-sm font-semibold text-slate-800">
                {user?.name}
              </p>

              <p className="text-xs capitalize text-slate-500">
                {user?.role}
              </p>
            </div>

            {/* User avatar */}
            <div
              aria-label={`Signed in as ${user?.name ?? "User"}`}
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-blue-100 text-sm font-bold text-blue-700 sm:h-10 sm:w-10"
            >
              {user?.name?.charAt(0).toUpperCase() ?? "U"}
            </div>

            {/* Logout */}
            <button
              type="button"
              onClick={handleLogout}
              disabled={logoutMutation.isPending}
              className="rounded-lg border border-slate-200 px-2.5 py-2 text-xs font-medium text-slate-600 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50 sm:px-3 sm:text-sm"
            >
              {logoutMutation.isPending ? "Signing out..." : "Logout"}
            </button>
          </div>
        </header>

        {/* Mobile navigation panel */}
        {isMobileMenuOpen && (
          <nav
            id="mobile-navigation"
            aria-label="Mobile navigation"
            className="relative z-10 border-b border-slate-200 bg-white px-4 py-4 shadow-sm md:hidden"
          >
            <p className="mb-3 px-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
              Workspace
            </p>

            <div className="space-y-1">
              {navigationItems.map((item) => {
                const active = isActivePath(item.path);

                if (!item.path) {
                  return (
                    <div
                      key={item.label}
                      className="flex items-center gap-3 rounded-lg px-3 py-3 text-sm font-medium text-slate-400"
                    >
                      <span className="text-lg">{item.icon}</span>
                      <span>{item.label}</span>

                      <span className="ml-auto text-[10px]">
                        Soon
                      </span>
                    </div>
                  );
                }

                return (
                  <Link
                    key={item.label}
                    to={item.path}
                    onClick={closeMobileMenu}
                    aria-current={active ? "page" : undefined}
                    className={`flex items-center gap-3 rounded-lg px-3 py-3 text-sm font-medium transition ${
                      active
                        ? "bg-blue-50 text-blue-700"
                        : "text-slate-500 hover:bg-slate-50 hover:text-slate-800"
                    }`}
                  >
                    <span className="text-lg">{item.icon}</span>
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </div>
          </nav>
        )}

        {/* Page content */}
        <main className="min-w-0 flex-1 space-y-6 p-4 sm:space-y-8 sm:p-6 lg:p-8">
          {logoutError && (
            <div
              role="alert"
              className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
            >
              {logoutError}
            </div>
          )}

          {children}
        </main>
      </div>
    </div>
  );
}
