/* eslint-disable @typescript-eslint/no-empty-object-type */
// Explicit module augmentation so Vitest matcher types resolve against the
// web app's own `vitest` instance even when pnpm hoists a different copy for
// the jest-dom package in CI.
import type { TestingLibraryMatchers } from "@testing-library/jest-dom/matchers";
import "vitest";

declare module "vitest" {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  interface Assertion<T = any> extends TestingLibraryMatchers<any, T> {}
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  interface AsymmetricMatchersContaining extends TestingLibraryMatchers<any, any> {}
}
