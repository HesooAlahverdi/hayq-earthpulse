import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { SITE_TYPE_ORDER } from "@/lib/siteTypes";

import SiteTypeFilters from "./SiteTypeFilters";

describe("SiteTypeFilters", () => {
  it("checks exactly the boxes for the currently-selected types", () => {
    render(
      <SiteTypeFilters selectedTypes={new Set(["mine", "lake"])} onToggle={vi.fn()} />
    );

    expect(screen.getByRole("checkbox", { name: /mine/i })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: /lake/i })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: /landfill/i })).not.toBeChecked();
  });

  it("renders one checkbox per configured site type", () => {
    render(<SiteTypeFilters selectedTypes={new Set()} onToggle={vi.fn()} />);

    expect(screen.getAllByRole("checkbox")).toHaveLength(SITE_TYPE_ORDER.length);
  });

  it("calls onToggle with the corresponding site type when a checkbox is clicked", async () => {
    const onToggle = vi.fn();
    const user = userEvent.setup();

    render(<SiteTypeFilters selectedTypes={new Set(["mine"])} onToggle={onToggle} />);

    await user.click(screen.getByRole("checkbox", { name: /river segment/i }));

    expect(onToggle).toHaveBeenCalledWith("river_segment");
    expect(onToggle).toHaveBeenCalledTimes(1);
  });

  it("toggling an already-selected type still reports that type (unselect)", async () => {
    const onToggle = vi.fn();
    const user = userEvent.setup();

    render(<SiteTypeFilters selectedTypes={new Set(["mine"])} onToggle={onToggle} />);

    await user.click(screen.getByRole("checkbox", { name: /^mine/i }));

    expect(onToggle).toHaveBeenCalledWith("mine");
  });
});
