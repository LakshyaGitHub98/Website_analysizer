"use client";

import { usePathname } from "next/navigation";

export function MainNav() {
  const path = usePathname();
  return <nav aria-label="Main navigation">
    <a href="/" aria-current={path === "/" ? "page" : undefined}>Analyzer</a>
    <a href="/workspace/" aria-current={path.startsWith("/workspace") ? "page" : undefined}>Workspace</a>
  </nav>;
}
