import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import DemoModeBanner from "./DemoModeBanner";

describe("DemoModeBanner", () => {
  it("shows the exact required proof-of-concept snapshot headline", () => {
    render(<DemoModeBanner />);
    expect(
      screen.getByText("Proof-of-concept snapshot · 1 pilot site · Public satellite data")
    ).toBeInTheDocument();
  });

  it("shows the exact required static-demo notice", () => {
    render(<DemoModeBanner />);
    expect(
      screen.getByText("This is a static demonstration snapshot, not live national monitoring.")
    ).toBeInTheDocument();
  });

  it("is announced as a status region for assistive tech", () => {
    render(<DemoModeBanner />);
    expect(screen.getByRole("status", { name: "Static demo mode" })).toBeInTheDocument();
  });
});
