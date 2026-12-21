import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { Help } from "@/components/help";
import { I18nProvider } from "@/lib/i18n";

afterEach(() => {
  window.localStorage.clear();
});

describe("Help tooltip", () => {
  it("shows multilingual help on hover and focus", async () => {
    const user = userEvent.setup();
    render(
      <I18nProvider initialLocale="en">
        <Help helpKey="help.theme" />
      </I18nProvider>,
    );
    const button = screen.getByRole("button", { name: "Help" });
    expect(button.querySelector("svg circle")).not.toBeNull();
    expect(button.querySelector("svg path")).not.toBeNull();
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    await user.hover(button);
    const tooltip = await screen.findByRole("tooltip");
    expect(tooltip).toHaveTextContent("Choose the layout you prefer.");
    expect(button).toHaveAttribute("aria-describedby", tooltip.id);
    expect(document.body.contains(tooltip)).toBe(true);
    expect(button.parentElement?.contains(tooltip)).toBe(false);
    await user.unhover(button);
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    act(() => button.focus());
    expect(await screen.findByRole("tooltip")).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("renders the tooltip text in the chosen language", async () => {
    window.localStorage.setItem("sb_locale", "es");
    const user = userEvent.setup();
    render(
      <I18nProvider>
        <Help helpKey="help.capture" />
      </I18nProvider>,
    );
    await user.click(screen.getByRole("button", { name: "Ayuda" }));
    expect(await screen.findByRole("tooltip")).toHaveTextContent("Escribe una idea y pulsa Intro");
  });
});
