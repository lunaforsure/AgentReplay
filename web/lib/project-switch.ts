/**
 * When switching the active project from an item-specific detail page,
 * return the corresponding project-level list route so we don't keep
 * showing a "Not Found" page for the previous project's item.
 * Returns `null` when the current route is already project-agnostic.
 */
export function projectSwitchTarget(pathname: string, projectId: string): string | null {
  if (pathname.startsWith("/runs/")) return "/";
  if (pathname.startsWith("/agents/")) return "/agents";
  if (pathname.startsWith("/incidents/")) return "/incidents";
  if (pathname.startsWith("/dashboard/")) return `/dashboard/${encodeURIComponent(projectId)}`;
  return null;
}
