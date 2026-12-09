import type { Render } from "./api";

export function scopeRendersToImage(renders: Render[], imageId: string): Render[] {
  return renders.filter((render) => render.image_asset_id === imageId);
}

export function shouldApplyImageScopedResponse(requestImageId: string, activeImageId: string, requestVersion: number, currentVersion: number): boolean {
  return requestImageId === activeImageId && requestVersion === currentVersion;
}
