"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useSyncExternalStore } from "react";

// Empty hides the link.
const REPO = "https://github.com/shravanpadhar/TenProof";
const LINKS = [["/", "Ask"], ["/evals", "Results"], ["/how-it-works", "How it works"]] as const;

function subscribe(notify: () => void) {
  window.addEventListener("themechange", notify);
  return () => window.removeEventListener("themechange", notify);
}
function ThemeSwitch() {
  const theme = useSyncExternalStore(subscribe, () => document.documentElement.dataset.theme ?? "system", () => "system");
  function change(value: string) {
    if (value === "system") delete document.documentElement.dataset.theme;
    else document.documentElement.dataset.theme = value;
    try {
      if (value === "system") localStorage.removeItem("theme");
      else localStorage.setItem("theme", value);
    } catch {
      // Storage can be blocked. The choice then lasts until the page is reloaded.
    }
    window.dispatchEvent(new Event("themechange"));
  }
  return (
    <label className="flex items-center gap-2 text-sm text-muted">
      Theme
      <select value={theme} onChange={(e) => change(e.target.value)} className="min-h-11 rounded-sm border border-edge bg-surface px-2 text-ink">
        <option value="system">System</option>
        <option value="light">Light</option>
        <option value="dark">Dark</option>
      </select>
    </label>
  );
}

export function SiteHeader() {
  const path = usePathname();
  return (
    <header className="border-b border-rule bg-surface">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:bg-surface focus:p-3">Skip to content</a>
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 px-4 py-1 sm:px-6">
        <Link href="/" className="tap text-lg font-semibold text-ink no-underline">TenProof</Link>
        <nav aria-label="Main" className="flex gap-x-5 text-[0.9375rem]">
          {LINKS.map(([href, label]) => (
            <Link key={href} href={href} aria-current={path === href ? "page" : undefined}
              className="tap border-b-2 border-transparent text-ink no-underline hover:border-edge aria-[current=page]:border-ok">
              {label}
            </Link>
          ))}
        </nav>
      </div>
    </header>
  );
}

export function SiteFooter() {
  return (
    <footer className="mt-16 border-t border-rule">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-4 text-sm text-muted sm:px-6">
        <p>Not investment advice. Data from SEC EDGAR. Not affiliated with the SEC or the companies.</p>
        <div className="flex items-center gap-6">
          {REPO ? <a href={REPO} className="tap">Source code</a> : null}
          <ThemeSwitch />
        </div>
      </div>
    </footer>
  );
}
