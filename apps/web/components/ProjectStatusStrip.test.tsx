import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import ProjectStatusStrip from "./ProjectStatusStrip";

describe("ProjectStatusStrip", () => {
  it("shows the proof-of-concept scope wording with singular site phrasing", () => {
    render(<ProjectStatusStrip pilotSiteCount={1} />);

    expect(screen.getByText("Proof of concept")).toBeInTheDocument();
    expect(screen.getByText("1 pilot site")).toBeInTheDocument();
    expect(screen.getByText("Public satellite data")).toBeInTheDocument();
  });

  it("uses plural site phrasing for more than one pilot site", () => {
    render(<ProjectStatusStrip pilotSiteCount={3} />);

    expect(screen.getByText("3 pilot sites")).toBeInTheDocument();
  });

  it("never implies national monitoring is currently active", () => {
    render(<ProjectStatusStrip pilotSiteCount={1} />);

    const text = document.body.textContent ?? "";
    expect(text.toLowerCase()).not.toMatch(/national monitoring/);
  });
});
