import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { LegalDocumentView, LegalIndex } from "@/components/legal-pages";
import { I18nProvider } from "@/lib/i18n";
import { LEGAL_SLUGS } from "@/lib/legal";
import { getLegalContent } from "@/lib/legal-content";
import { LOCALE_IDS } from "@/lib/locales";

afterEach(() => {
  window.localStorage.clear();
});

describe("legal pages", () => {
  it("lists every legal document with links", () => {
    render(
      <I18nProvider initialLocale="en">
        <LegalIndex />
      </I18nProvider>,
    );
    expect(screen.getByRole("heading", { name: "Legal and privacy" })).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Read" })).toHaveLength(LEGAL_SLUGS.length);
    expect(screen.getByText("Imprint (legal notice)")).toBeInTheDocument();
    expect(screen.getByText("Terms of use")).toBeInTheDocument();
    expect(screen.getByText("Privacy policy")).toBeInTheDocument();
    expect(screen.getByText("Cookie policy")).toBeInTheDocument();
    expect(screen.getByText("Subprocessor list")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Terms" })).toHaveAttribute("href", "/legal/terms");
    expect(screen.getByRole("link", { name: "Privacy" })).toHaveAttribute("href", "/legal/privacy");
    expect(screen.getByRole("link", { name: "Cookies" })).toHaveAttribute("href", "/legal/cookies");
    expect(screen.getByRole("link", { name: "Subprocessors" })).toHaveAttribute(
      "href",
      "/legal/subprocessors",
    );
    expect(screen.getByRole("link", { name: "Source code" })).toHaveAttribute(
      "href",
      "https://github.com/kerk1v/second-brain",
    );
    expect(screen.getByRole("button", { name: "Cookie settings" })).toBeInTheDocument();
  });

  it("renders the terms with operator, contact and disclaimer interpolated", () => {
    render(
      <I18nProvider initialLocale="en">
        <LegalDocumentView slug="terms" />
      </I18nProvider>,
    );
    expect(screen.getByRole("heading", { name: "Terms of use" })).toBeInTheDocument();
    expect(screen.getByText(/Volker Kerkhoff/)).toBeInTheDocument();
    expect(screen.getAllByText(/volker@kerkhoff\.es/).length).toBeGreaterThan(0);
    expect(screen.getByRole("heading", { name: "Disclaimer" })).toBeInTheDocument();
    expect(screen.getByText(/Nothing in Second Brain is medical, legal, tax or financial advice/)).toBeInTheDocument();
  });

  it("renders imprint and subprocessors and switches language", async () => {
    const user = userEvent.setup();
    render(
      <I18nProvider initialLocale="en">
        <LegalDocumentView slug="imprint" />
      </I18nProvider>,
    );
    expect(
      screen.getByRole("heading", { name: "Operator and person responsible" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/MIT licence/)).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Language"), "es");
    expect(await screen.findByRole("heading", { name: "Aviso legal" })).toBeInTheDocument();

    window.localStorage.setItem("sb_locale", "es");
    render(
      <I18nProvider>
        <LegalDocumentView slug="subprocessors" />
      </I18nProvider>,
    );
    expect(screen.getByText(/mail\.spainip\.es/)).toBeInTheDocument();
    expect(screen.getAllByText(/Stripe/).length).toBeGreaterThan(0);
  });

  it("has all five documents in every supported language", () => {
    for (const locale of LOCALE_IDS) {
      const content = getLegalContent(locale);
      for (const slug of LEGAL_SLUGS) {
        expect(content[slug].title.length).toBeGreaterThan(0);
        expect(content[slug].sections.length).toBeGreaterThan(0);
        for (const section of content[slug].sections) {
          expect(section.heading.length).toBeGreaterThan(0);
        }
      }
    }
  });
});
