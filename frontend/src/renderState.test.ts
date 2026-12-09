import { describe, expect, it } from "vitest";

import { scopeRendersToImage, shouldApplyImageScopedResponse } from "./renderState";
import type { Render } from "./api";

const render = (id: string, image_asset_id: string) => ({ id, image_asset_id } as Render);

describe("image-scoped render state", () => {
  it("clears foreign-image renders from a response", () => {
    expect(scopeRendersToImage([render("old", "image-a"), render("current", "image-b")], "image-b").map((item) => item.id)).toEqual(["current"]);
  });

  it("rejects a delayed response after switching images or starting a newer request", () => {
    expect(shouldApplyImageScopedResponse("image-a", "image-b", 1, 2)).toBe(false);
    expect(shouldApplyImageScopedResponse("image-b", "image-b", 1, 2)).toBe(false);
    expect(shouldApplyImageScopedResponse("image-b", "image-b", 2, 2)).toBe(true);
  });
});
