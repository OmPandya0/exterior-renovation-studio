export type NavigationView = "project" | "measurements" | "quantities" | "cost-estimate";
export type RouteTarget = { view: NavigationView; projectId: string; imageId?: string } | null;

export function routeTargetFromLocation(hash: string, storedProjectId: string | null): RouteTarget {
  const match = hash.match(/^#(project|measurements|quantities|cost-estimate)\/([^/]+)(?:\/image\/([^/]+))?$/);
  if (match) return { view: match[1] as NavigationView, projectId: match[2], ...(match[3] ? { imageId: match[3] } : {}) };
  return storedProjectId ? { view: "project", projectId: storedProjectId } : null;
}

export function routeHash(target: Exclude<RouteTarget, null>): string {
  return `#${target.view}/${target.projectId}${target.imageId ? `/image/${target.imageId}` : ""}`;
}

export function projectForRoute<T extends { id: string }>(projects: T[], target: RouteTarget): T | null {
  return target ? projects.find((project) => project.id === target.projectId) ?? null : null;
}
