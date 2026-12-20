import { InputRule, Node, mergeAttributes } from "@tiptap/core";

export interface WikiLinkOptions {
  workspaceId: string | null;
}

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    wikiLink: {
      insertWikiLink: (attrs: { documentId: string | null; title: string }) => ReturnType;
    };
  }
}

/**
 * Inline link to another note. `documentId` links directly to a known note;
 * a null id is an unresolved (ghost) link resolved by title on save.
 */
export const WikiLink = Node.create<WikiLinkOptions>({
  name: "wikiLink",
  group: "inline",
  inline: true,
  atom: true,
  selectable: true,
  draggable: false,
  addOptions() {
    return { workspaceId: null };
  },
  addAttributes() {
    return {
      documentId: {
        default: null,
        parseHTML: (element: HTMLElement) => {
          const value = element.getAttribute("data-document-id");
          return value && value.trim() ? value.trim() : null;
        },
        renderHTML: (attributes: Record<string, unknown>) =>
          attributes.documentId
            ? { "data-document-id": String(attributes.documentId) }
            : {},
      },
      title: {
        default: "",
        parseHTML: (element: HTMLElement) =>
          element.getAttribute("data-title") || element.textContent || "",
        renderHTML: (attributes: Record<string, unknown>) => ({
          "data-title": String(attributes.title ?? ""),
        }),
      },
    };
  },
  parseHTML() {
    return [
      { tag: "a[data-wiki-link]", priority: 1000 },
      { tag: "span[data-wiki-link]", priority: 1000 },
    ];
  },
  renderHTML({ node }) {
    const documentId = typeof node.attrs.documentId === "string" ? node.attrs.documentId : "";
    const title = typeof node.attrs.title === "string" ? node.attrs.title : "";
    const className = documentId ? "wiki-link" : "wiki-link wiki-link--unresolved";
    if (documentId && this.options.workspaceId) {
      return [
        "a",
        mergeAttributes({
          "data-wiki-link": "true",
          "data-document-id": documentId,
          "data-title": title,
          class: className,
          href: `/app/${this.options.workspaceId}/doc/${documentId}`,
        }),
        title || "Untitled",
      ];
    }
    return [
      "span",
      mergeAttributes({
        "data-wiki-link": "true",
        "data-title": title,
        class: className,
      }),
      title || "Untitled",
    ];
  },
  addCommands() {
    return {
      insertWikiLink:
        (attrs) =>
        ({ chain }) =>
          chain()
            .insertContent({ type: this.name, attrs })
            .insertContent({ type: "text", text: " " })
            .run(),
    };
  },
  addInputRules() {
    const type = this.type;
    return [
      new InputRule({
        find: /\[\[([^\[\]\n]{1,200})\]\]$/,
        handler: ({ range, match, chain }) => {
          const title = (match[1] ?? "").trim();
          if (!title) return null;
          chain()
            .deleteRange(range)
            .insertContent({ type: type.name, attrs: { documentId: null, title } })
            .insertContent({ type: "text", text: " " })
            .run();
        },
      }),
    ];
  },
});
