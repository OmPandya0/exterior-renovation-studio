export function grayscaleRgbaToColoredAlpha(source: Uint8ClampedArray, red = 226, green = 162, blue = 60): Uint8ClampedArray {
  const output = new Uint8ClampedArray(source.length);
  for (let index = 0; index < source.length; index += 4) {
    const luminance = Math.round((source[index] + source[index + 1] + source[index + 2]) / 3);
    output[index] = red;
    output[index + 1] = green;
    output[index + 2] = blue;
    output[index + 3] = Math.round(luminance * (source[index + 3] / 255));
  }
  return output;
}
