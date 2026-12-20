import type { MockupMeta } from "@/components/mockups/mockup-frame";

export const MOCKUP_CHOICE_COOKIE = "sb_mockup_choice";

export const MOCKUPS: MockupMeta[] = [
  {
    id: "quiet-rail",
    index: 1,
    name: "Quiet Rail",
    tagline: "A calm sidebar, a focused column and a small daily rail.",
    description:
      "Familiar and steady: navigation never moves, the working set of at most three pinned notes sits in a soft-tinted hero, and reminders stay in a quiet side rail so they do not compete with writing.",
    traits: [
      "Stable navigation",
      "Max 3 pinned notes",
      "One primary action: New note",
      "Reminders in a side rail",
    ],
  },
  {
    id: "spotlight",
    index: 2,
    name: "Spotlight",
    tagline: "One thing at a time, with everything else tucked away.",
    description:
      "The lowest decision load: a single centered column, a big “continue where you left off” card and one capture box. Secondary navigation is a quiet row at the bottom, and Focus Mode is one tap away.",
    traits: [
      "Single column",
      "Hero “one thing” card",
      "Minimal chrome",
      "Capture always visible",
    ],
  },
  {
    id: "command-deck",
    index: 3,
    name: "Command Deck",
    tagline: "Keyboard-first workspace with visible shortcuts and a preview pane.",
    description:
      "A three-pane cockpit: an icon rail, a pinned/recent note list, an editor preview and a command palette panel. Shortcut hints are always visible, and a bottom dock shows save state and optional timer.",
    traits: [
      "⌘K command bar",
      "Visible shortcut hints",
      "List + editor split",
      "Status dock",
    ],
  },
  {
    id: "triage-desk",
    index: 4,
    name: "Triage Desk",
    tagline: "Inbox, Doing now and Later as three soft, visible columns.",
    description:
      "Externalizes working memory as a gentle board: captured items wait in Inbox, “Doing now” is capped at three with a friendly empty slot, and Later holds someday notes. No streaks, no red counters.",
    traits: [
      "WIP limit of 3",
      "Visible triage columns",
      "No guilt counters",
      "Capture sits on top",
    ],
  },
];

export function getMockupMeta(id: string): MockupMeta | undefined {
  return MOCKUPS.find((item) => item.id === id);
}
