export interface MockNote {
  id: string;
  title: string;
  snippet: string;
  space: string;
  spaceColor: string;
  updated: string;
  pinned?: boolean;
  linked?: string[];
}

export const mockUser = {
  name: "Alex",
  email: "alex@example.test",
  workspace: "Personal",
  workspaceInitial: "P",
};

export const mockSpaces = [
  { name: "Personal", color: "#1d4ed8" },
  { name: "Work", color: "#0f766e" },
  { name: "Health", color: "#7c3aed" },
];

export const mockPinned: MockNote[] = [
  {
    id: "quarterly",
    title: "Quarterly planning",
    snippet: "Three priorities for Q1 — keep it small: ship the beta, talk to five users, rest properly.",
    space: "Work",
    spaceColor: "#0f766e",
    updated: "12 min ago",
    pinned: true,
    linked: ["Reading notes: Deep Work", "Meeting with Sam"],
  },
  {
    id: "garden",
    title: "Garden project",
    snippet: "Tomatoes along the south wall, herbs by the kitchen door. Water every second morning.",
    space: "Personal",
    spaceColor: "#1d4ed8",
    updated: "Yesterday",
    pinned: true,
  },
  {
    id: "reading",
    title: "Reading notes: Deep Work",
    snippet: "Attention is the scarce resource. Block two hours, no notifications, one tab.",
    space: "Personal",
    spaceColor: "#1d4ed8",
    updated: "2 days ago",
    pinned: true,
  },
];

export const mockRecent: MockNote[] = [
  {
    id: "sam",
    title: "Meeting with Sam",
    snippet: "Agreed on the launch checklist and who owns the release notes.",
    space: "Work",
    spaceColor: "#0f766e",
    updated: "Today, 11:20",
  },
  {
    id: "meds",
    title: "ADHD medication log",
    snippet: "Week 3: steady afternoons, remember to eat lunch before the second dose.",
    space: "Health",
    spaceColor: "#7c3aed",
    updated: "Today, 09:05",
  },
  {
    id: "soup",
    title: "Recipe: lentil soup",
    snippet: "Red lentils, cumin, lemon at the end. Twenty-five minutes, no fuss.",
    space: "Personal",
    spaceColor: "#1d4ed8",
    updated: "Yesterday",
  },
  {
    id: "lisbon",
    title: "Trip to Lisbon",
    snippet: "Book the tram pass, ask Sam about the bakery near the station.",
    space: "Personal",
    spaceColor: "#1d4ed8",
    updated: "3 days ago",
  },
];

export const mockInbox: MockNote[] = [
  {
    id: "invoice",
    title: "Idea: weekly review template",
    snippet: "Three questions: what moved, what blocked me, what is one small next step.",
    space: "Inbox",
    spaceColor: "#b45309",
    updated: "Just now",
  },
  {
    id: "dentist",
    title: "Call the dentist about the filling",
    snippet: "They close at 17:00 on Thursdays.",
    space: "Inbox",
    spaceColor: "#b45309",
    updated: "8 min ago",
  },
  {
    id: "article",
    title: "Article: why notifications drain attention",
    snippet: "Save for the weekend, maybe a note for the team.",
    space: "Inbox",
    spaceColor: "#b45309",
    updated: "1 hour ago",
  },
  {
    id: "gift",
    title: "Gift idea for mum",
    snippet: "The wool scarf from the market, or the tea set.",
    space: "Inbox",
    spaceColor: "#b45309",
    updated: "Yesterday",
  },
];

export const mockDoing: MockNote[] = [
  {
    id: "do-1",
    title: "Draft the release notes",
    snippet: "Two paragraphs, mention the new editor and offline support.",
    space: "Work",
    spaceColor: "#0f766e",
    updated: "Started today",
  },
  {
    id: "do-2",
    title: "Read chapter 3 of Deep Work",
    snippet: "Twenty minutes, phone in the other room.",
    space: "Personal",
    spaceColor: "#1d4ed8",
    updated: "Started today",
  },
];

export const mockLater: MockNote[] = [
  {
    id: "later-1",
    title: "Plan the spring garden beds",
    snippet: "Compost first, then the seed list.",
    space: "Personal",
    spaceColor: "#1d4ed8",
    updated: "This month",
  },
  {
    id: "later-2",
    title: "Look into a standing desk",
    snippet: "Compare the two second-hand ones near the station.",
    space: "Work",
    spaceColor: "#0f766e",
    updated: "This month",
  },
  {
    id: "later-3",
    title: "Annual health check",
    snippet: "Ask about blood work and the prescription renewal.",
    space: "Health",
    spaceColor: "#7c3aed",
    updated: "Next month",
  },
];

export const mockReminders = [
  { time: "14:30", label: "Send invoice to Jo", done: false },
  { time: "17:00", label: "Pick up the prescription", done: false },
];

export const mockNav = [
  { key: "now", label: "Now" },
  { key: "inbox", label: "Inbox" },
  { key: "notes", label: "Notes" },
  { key: "search", label: "Search" },
  { key: "graph", label: "Graph" },
  { key: "settings", label: "Settings" },
] as const;

export const mockEditorParagraphs = [
  "Three priorities for Q1 — keep it small so it actually happens.",
  "1. Ship the beta and write release notes.",
  "2. Talk to five users and note what they actually say.",
  "3. Protect sleep. Everything is easier after eight hours.",
];

export const mockWikilinks = ["Meeting with Sam", "Reading notes: Deep Work"];

export const mockGraphNodes = [
  { label: "Quarterly planning", x: 50, y: 50, kind: "current" },
  { label: "Meeting with Sam", x: 20, y: 25, kind: "note" },
  { label: "Release notes", x: 80, y: 30, kind: "note" },
  { label: "Deep Work", x: 25, y: 78, kind: "note" },
  { label: "Lentil soup", x: 78, y: 78, kind: "ghost" },
];

export const mockCommands = [
  { label: "New note", hint: "N" },
  { label: "Quick capture", hint: "C" },
  { label: "Search notes", hint: "/" },
  { label: "Toggle focus mode", hint: "F" },
  { label: "Open graph", hint: "G" },
];
