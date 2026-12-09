import { describe, expect, it } from "vitest";
import { projectForRoute, routeHash, routeTargetFromLocation } from "./appNavigation";

describe("persistent project navigation", () => {
  it("restores a direct Measurements route from its project id", () => {
    const route = routeTargetFromLocation("#measurements/project-2", null);
    expect(route).toEqual({ view: "measurements", projectId: "project-2" });
    expect(routeHash(route!)).toBe("#measurements/project-2");
  });

  it("uses the persisted project when the hash is absent and switches cleanly", () => {
    const route = routeTargetFromLocation("", "project-1");
    expect(projectForRoute([{ id: "project-1" }, { id: "project-2" }], route)).toEqual({ id: "project-1" });
    const switched = routeTargetFromLocation("#measurements/project-2", "project-1");
    expect(projectForRoute([{ id: "project-1" }, { id: "project-2" }], switched)).toEqual({ id: "project-2" });
  });

  it("returns no project for an invalid id instead of showing stale data", () => {
    const route = routeTargetFromLocation("#measurements/missing", null);
    expect(projectForRoute([{ id: "project-1" }], route)).toBeNull();
  });

  it("restores the selected image from a project URL", () => {
    const route = routeTargetFromLocation("#project/project-1/image/image-2", null);
    expect(route).toEqual({ view: "project", projectId: "project-1", imageId: "image-2" });
    expect(routeHash(route!)).toBe("#project/project-1/image/image-2");
  });
});
