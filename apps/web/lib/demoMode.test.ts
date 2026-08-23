import { afterEach, describe, expect, it } from "vitest";

import { isStaticDemoMode } from "./demoMode";

describe("isStaticDemoMode", () => {
  const original = process.env.NEXT_PUBLIC_DEMO_MODE;

  afterEach(() => {
    process.env.NEXT_PUBLIC_DEMO_MODE = original;
  });

  it("is false by default (normal full local mode)", () => {
    delete process.env.NEXT_PUBLIC_DEMO_MODE;
    expect(isStaticDemoMode()).toBe(false);
  });

  it("is true only when set to exactly \"static\"", () => {
    process.env.NEXT_PUBLIC_DEMO_MODE = "static";
    expect(isStaticDemoMode()).toBe(true);
  });

  it("is false for any other value", () => {
    process.env.NEXT_PUBLIC_DEMO_MODE = "true";
    expect(isStaticDemoMode()).toBe(false);
  });
});
