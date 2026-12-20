import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { ChooseMockupButton } from "@/components/mockups/choose-mockup-button";
import { MOCKUPS, MOCKUP_CHOICE_COOKIE } from "@/components/mockups/mockup-meta";
import { VariantCommandDeck } from "@/components/mockups/variant-command-deck";
import { VariantQuietRail } from "@/components/mockups/variant-quiet-rail";
import { VariantSpotlight } from "@/components/mockups/variant-spotlight";
import { VariantTriageDesk } from "@/components/mockups/variant-triage-desk";

afterEach(() => {
  document.cookie = `${MOCKUP_CHOICE_COOKIE}=; path=/; max-age=0`;
});

describe("layout mockups", () => {
  it("defines four distinct ADHD-friendly variants", () => {
    expect(MOCKUPS).toHaveLength(4);
    expect(new Set(MOCKUPS.map((item) => item.id)).size).toBe(4);
    expect(new Set(MOCKUPS.map((item) => item.name)).size).toBe(4);
    for (const mockup of MOCKUPS) {
      expect(mockup.traits.length).toBeGreaterThanOrEqual(3);
      expect(mockup.description.length).toBeGreaterThan(40);
    }
  });

  it("renders the Quiet Rail with stable nav, pinned hero and quiet reminders", () => {
    render(<VariantQuietRail />);
    expect(
      screen.getByRole("heading", { name: /Good afternoon, Alex/ }),
    ).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: /Mock primary navigation/ })).toBeInTheDocument();
    expect(screen.getByText("Right now")).toBeInTheDocument();
    expect(screen.getByText("Quarterly planning")).toBeInTheDocument();
    expect(screen.getByText("Garden project")).toBeInTheDocument();
    expect(screen.getByText(/Quiet hours from 22:00/)).toBeInTheDocument();
    expect(screen.getByText("Focus mode")).toBeInTheDocument();
  });

  it("renders the Spotlight with one primary thing and minimal chrome", () => {
    render(<VariantSpotlight />);
    expect(screen.getByText("One thing at a time")).toBeInTheDocument();
    expect(screen.getByText("Continue where you left off")).toBeInTheDocument();
    expect(screen.getByText("Resume writing")).toBeInTheDocument();
    expect(screen.getByText("Capture a thought")).toBeInTheDocument();
    expect(screen.getByText("Max three pinned")).toBeInTheDocument();
  });

  it("renders the Command Deck with command bar, shortcut hints and status dock", () => {
    render(<VariantCommandDeck />);
    expect(screen.getByText(/Type a command or search notes/)).toBeInTheDocument();
    expect(screen.getByText("Command palette")).toBeInTheDocument();
    expect(screen.getByText("All changes saved")).toBeInTheDocument();
    expect(screen.getByText(/never starts by itself/)).toBeInTheDocument();
    expect(screen.getByText("Pinned")).toBeInTheDocument();
  });

  it("renders the Triage Desk with three columns and a WIP limit of three", () => {
    render(<VariantTriageDesk />);
    expect(screen.getByRole("heading", { name: "Triage desk" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Inbox/ })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Doing now/ })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Later/ })).toBeInTheDocument();
    expect(screen.getByText("2 of 3")).toBeInTheDocument();
    expect(screen.getByText(/Three is plenty/)).toBeInTheDocument();
    expect(screen.getByText(/no red counters/)).toBeInTheDocument();
  });

  it("records the chosen layout in a cookie and confirms it", async () => {
    const user = userEvent.setup();
    render(
      <ChooseMockupButton
        variantId="spotlight"
        variantName="Spotlight"
        initialSelected={false}
      />,
    );
    const button = screen.getByRole("button", { name: "Choose this layout" });
    expect(button).toHaveAttribute("aria-pressed", "false");
    await user.click(button);
    expect(document.cookie).toContain(`${MOCKUP_CHOICE_COOKIE}=spotlight`);
    expect(screen.getByRole("button", { name: "Selected" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(
      screen.getByRole("status").textContent,
    ).toContain("Spotlight selected");
  });

  it("shows the selected state when already chosen", () => {
    render(
      <ChooseMockupButton
        variantId="quiet-rail"
        variantName="Quiet Rail"
        initialSelected
      />,
    );
    expect(screen.getByRole("button", { name: "Selected" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });
});
