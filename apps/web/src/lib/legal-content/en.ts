import type { LegalContent } from "@/lib/legal";

export const enLegal: LegalContent = {
  imprint: {
    title: "Imprint (legal notice)",
    sections: [
      {
        heading: "Operator and person responsible",
        paragraphs: [
          "{operator} operates Second Brain and is responsible for its content (person responsible within the meaning of section 18 (2) MStV).",
          "Contact: {email}. A postal address is provided on request through this email address.",
        ],
      },
      {
        heading: "Source code and licence",
        paragraphs: [
          "The application source code is available at {repo} under the {license} licence. Self-hosted deployments are operated by their respective operators, not by the project author.",
        ],
      },
      {
        heading: "Liability for content and links",
        paragraphs: [
          "The service is maintained with care, but no guarantee is given for availability, completeness or accuracy. External links are outside the operator's responsibility.",
        ],
      },
    ],
  },
  terms: {
    title: "Terms of use",
    sections: [
      {
        heading: "Scope",
        paragraphs: [
          "These terms apply to the use of Second Brain, a knowledge workspace for personal and shared notes, provided by {operator} ({email}). By creating an account you agree to them.",
        ],
      },
      {
        heading: "Accounts",
        paragraphs: [
          "You are responsible for your account credentials and for activity under your account. Provide accurate registration data and keep your password secret.",
        ],
      },
      {
        heading: "Acceptable use",
        paragraphs: [
          "Do not use the service to store or share unlawful content, infringe the rights of others, distribute malware or spam, or disrupt or probe the service without permission. Accounts may be suspended for abuse after a documented review.",
        ],
      },
      {
        heading: "Your content",
        paragraphs: [
          "You keep all rights to the notes and files you create. You grant the operator only the technical permission needed to store, process, index and back up your content in order to run the service. Workspaces are isolated from each other; support staff can read note content only through an audited, time-limited break-glass grant with a stated reason.",
        ],
      },
      {
        heading: "AI features",
        paragraphs: [
          "AI features are optional and use provider credentials that you or your workspace supply. Answers may be wrong; review them before relying on them. Costs are estimates based on the provider price catalog; your provider bills you directly.",
        ],
      },
      {
        heading: "Paid plans",
        paragraphs: [
          "Paid plans are billed by Stripe according to the plan, interval and prices shown at checkout. Trials end automatically. Cancelling ends renewal; the workspace returns to the Free plan when the paid period ends and existing data is not deleted because of a downgrade.",
        ],
      },
      {
        heading: "Disclaimer",
        paragraphs: [
          "The service is provided “as is” and “as available”, without warranty of uninterrupted availability or fitness for a particular purpose. Nothing in Second Brain is medical, legal, tax or financial advice. To the extent permitted by law the operator is not liable for indirect or consequential loss, or for data loss not caused by the operator.",
        ],
      },
      {
        heading: "Changes, termination and law",
        paragraphs: [
          "Plans and features may evolve. Material changes to these terms will be announced in the app before they take effect. You can stop using the service and delete your data at any time. These terms are governed by the law of the operator's country of residence, without prejudice to mandatory consumer protections of your own country.",
        ],
      },
    ],
  },
  privacy: {
    title: "Privacy policy",
    sections: [
      {
        heading: "Controller",
        paragraphs: [
          "{operator}, contact {email}, is the controller for account and workspace data.",
        ],
      },
      {
        heading: "What is stored",
        paragraphs: [
          "Account data (email, display name, password hash), workspace membership and roles, your notes and attachments, the search index and local embeddings, usage metadata for optional AI features (tokens and estimated cost, not note text), support conversations, audit events and billing identifiers from Stripe (card data stays with Stripe).",
        ],
      },
      {
        heading: "Purposes and legal bases",
        paragraphs: [
          "To provide the service you requested (performance of a contract), to secure it and prevent abuse (legitimate interest), to meet legal obligations such as invoices (legal obligation) and, for optional features such as the AI assistant, only when you explicitly trigger them.",
        ],
      },
      {
        heading: "Where and how long",
        paragraphs: [
          "Data is stored on the operator's self-hosted servers (PostgreSQL, S3-compatible object storage, search index). Backups follow the same access rules. Notes stay until you delete them; deleted notes go to Trash and can be restored or permanently deleted; a removed workspace is purged together with its data. Audit events and billing records are kept as long as required for security and tax law.",
        ],
      },
      {
        heading: "Sharing",
        paragraphs: [
          "Data is not sold. Processors and recipients are listed in the subprocessor list: the mail server for transactional email, Stripe for payments when a paid plan is used, the hosting provider and — only when you configure and trigger the assistant — the AI provider you choose. Your notes are not sent to AI providers unless you explicitly send an AI request.",
        ],
      },
      {
        heading: "Your rights",
        paragraphs: [
          "You can access, correct, export and delete your data (workspace export is available in Settings). Write to {email} to exercise access, rectification, erasure, restriction, portability or objection rights, or to lodge a complaint with your supervisory authority.",
        ],
      },
      {
        heading: "Security",
        paragraphs: [
          "Passwords are stored as scrypt hashes, provider credentials encrypted with AES-256-GCM, access is tenant-isolated with row-level security, and any break-glass content access by an operator is audited and time-limited.",
        ],
      },
    ],
  },
  cookies: {
    title: "Cookie policy",
    sections: [
      {
        heading: "What is stored in your browser",
        paragraphs: [
          "Second Brain only uses strictly necessary storage. There are no analytics, advertising or tracking cookies.",
        ],
        items: [
          "sb_session — cookie, session — keeps you signed in — necessary",
          "sb_locale — local storage — your interface language",
          "sb_focus_mode — local storage — focus mode on or off",
          "sb_cookie_consent_v1 — local storage — your cookie choice and its date",
          "offline capture queue — local storage — captures waiting to sync",
          "theme choice — stored in your workspace preferences",
        ],
      },
      {
        heading: "Your choice",
        paragraphs: [
          "No consent is required for strictly necessary storage, but the banner asks for your confirmation on first use. The choice is stored only in your browser and can be changed at any time with “Cookie settings” in the footer or in Settings.",
        ],
      },
    ],
  },
  subprocessors: {
    title: "Subprocessor list",
    sections: [
      {
        heading: "Who processes data for this service",
        items: [
          "Mail server (SMTP): mail.spainip.es (mailcow) — transactional email: verification, password reset, invitations and support replies.",
          "Stripe, Inc. — subscription billing and payment methods when a paid plan is purchased; card data never reaches Second Brain.",
          "Hosting provider — the server infrastructure running this deployment (application, PostgreSQL, object storage, search index).",
          "AI providers chosen by you (for example OpenAI, Anthropic, DeepSeek, Google, Mistral or OpenRouter) — only when a user sends an AI request with their own configured key.",
          "No advertising, analytics or tracking processors are used.",
        ],
      },
      {
        heading: "Changes",
        paragraphs: [
          "This list was last updated on {updated}. Changes are announced on this page.",
        ],
      },
    ],
  },
};
