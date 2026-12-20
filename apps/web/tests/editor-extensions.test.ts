import { generateHTML, generateJSON } from "@tiptap/core";
import { describe, expect, it } from "vitest";
import { buildEditorExtensions } from "@/components/editor-extensions";

const extensions = buildEditorExtensions({ tenantId: "ws-1", collaborative: false });

describe("editor extensions", () => {
  it("renders attachment images through the authenticated content proxy", () => {
    const html = generateHTML(
      {
        type: "doc",
        content: [
          {
            type: "paragraph",
            content: [
              { type: "text", text: "Before " },
              {
                type: "image",
                attrs: {
                  attachmentId: "att-1",
                  src: null,
                  alt: "diagram",
                  title: "diagram",
                },
              },
              { type: "text", text: " after" },
            ],
          },
        ],
      },
      extensions,
    );
    expect(html).toContain(
      'src="/api/backend/v1/workspaces/ws-1/attachments/att-1/content"',
    );
    expect(html).toContain('data-attachment-id="att-1"');
    expect(html).toContain('alt="diagram"');
    expect(html).toContain("Before ");
    expect(html).toContain(" after");
  });

  it("parses attachment image nodes back from HTML", () => {
    const json = generateJSON(
      '<p><img src="/api/backend/v1/workspaces/ws-1/attachments/att-9/content" data-attachment-id="att-9" alt="pic"></p>',
      extensions,
    );
    const paragraph = json.content?.[0];
    const image = paragraph?.content?.find((node: { type?: string }) => node.type === "image");
    expect(image?.attrs?.attachmentId).toBe("att-9");
    expect(image?.attrs?.alt).toBe("pic");
    expect(image?.attrs?.src).toContain("/attachments/att-9/content");
  });

  it("supports task lists, headings, marks and links", () => {
    const html = generateHTML(
      {
        type: "doc",
        content: [
          {
            type: "heading",
            attrs: { level: 2 },
            content: [{ type: "text", text: "Title" }],
          },
          {
            type: "taskList",
            content: [
              {
                type: "taskItem",
                attrs: { checked: true },
                content: [
                  {
                    type: "paragraph",
                    content: [{ type: "text", text: "done" }],
                  },
                ],
              },
            ],
          },
          {
            type: "paragraph",
            content: [
              {
                type: "text",
                text: "bold",
                marks: [{ type: "bold" }, { type: "underline" }],
              },
              {
                type: "text",
                text: "link",
                marks: [{ type: "link", attrs: { href: "https://example.test" } }],
              },
            ],
          },
        ],
      },
      extensions,
    );
    expect(html).toContain("<h2");
    expect(html).toContain("Title");
    expect(html).toContain("data-type=\"taskList\"");
    expect(html).toContain("data-checked=\"true\"");
    expect(html).toContain("done");
    expect(html).toContain("<strong><u>bold</u></strong>");
    expect(html).toContain('<a ');
    expect(html).toContain('href="https://example.test"');
  });
});
