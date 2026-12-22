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

  it("renders and parses image widthPercent and caption attributes", () => {
    const html = generateHTML(
      {
        type: "doc",
        content: [
          {
            type: "paragraph",
            content: [
              {
                type: "image",
                attrs: {
                  attachmentId: "att-5",
                  src: null,
                  alt: "diagram",
                  title: "diagram",
                  widthPercent: 50,
                  caption: "Architecture overview",
                },
              },
            ],
          },
        ],
      },
      extensions,
    );
    expect(html).toContain('data-width-percent="50"');
    expect(html).toContain('data-caption="Architecture overview"');

    const json = generateJSON(
      '<p><img src="/api/backend/v1/workspaces/ws-1/attachments/att-5/content" data-attachment-id="att-5" data-width-percent="75" data-caption="Hello caption" alt="diagram"></p>',
      extensions,
    );
    const image = json.content?.[0]?.content?.find(
      (node: { type?: string }) => node.type === "image",
    );
    expect(image?.attrs?.widthPercent).toBe(75);
    expect(image?.attrs?.caption).toBe("Hello caption");

    const clamped = generateJSON(
      '<p><img src="/api/backend/v1/workspaces/ws-1/attachments/att-5/content" data-attachment-id="att-5" data-width-percent="250"></p>',
      extensions,
    );
    const clampedImage = clamped.content?.[0]?.content?.find(
      (node: { type?: string }) => node.type === "image",
    );
    expect(clampedImage?.attrs?.widthPercent).toBe(100);
  });

  it("renders and parses inline file attachment cards", () => {
    const html = generateHTML(
      {
        type: "doc",
        content: [
          {
            type: "paragraph",
            content: [
              { type: "text", text: "See " },
              {
                type: "fileAttachment",
                attrs: {
                  attachmentId: "att-3",
                  filename: "report.pdf",
                  contentType: "application/pdf",
                  sizeBytes: 2048,
                },
              },
              { type: "text", text: " for details" },
            ],
          },
        ],
      },
      extensions,
    );
    expect(html).toContain("data-file-attachment");
    expect(html).toContain('data-attachment-id="att-3"');
    expect(html).toContain('data-filename="report.pdf"');
    expect(html).toContain('data-content-type="application/pdf"');
    expect(html).toContain('data-size-bytes="2048"');
    expect(html).toContain("report.pdf");

    const json = generateJSON(
      '<p>See <span data-file-attachment data-attachment-id="att-3" data-filename="report.pdf" data-content-type="application/pdf" data-size-bytes="2048">report.pdf</span> for details</p>',
      extensions,
    );
    const paragraph = json.content?.[0];
    const node = paragraph?.content?.find(
      (child: { type?: string }) => child.type === "fileAttachment",
    );
    expect(node?.attrs?.attachmentId).toBe("att-3");
    expect(node?.attrs?.filename).toBe("report.pdf");
    expect(node?.attrs?.contentType).toBe("application/pdf");
    expect(node?.attrs?.sizeBytes).toBe(2048);
  });

  it("renders and parses text alignment on paragraphs, headings and blockquotes", () => {
    const html = generateHTML(
      {
        type: "doc",
        content: [
          {
            type: "paragraph",
            attrs: { textAlign: "center" },
            content: [{ type: "text", text: "Centered" }],
          },
          {
            type: "heading",
            attrs: { level: 2, textAlign: "right" },
            content: [{ type: "text", text: "Right heading" }],
          },
          {
            type: "blockquote",
            attrs: { textAlign: "left" },
            content: [
              { type: "paragraph", content: [{ type: "text", text: "Quoted" }] },
            ],
          },
        ],
      },
      extensions,
    );
    expect(html).toContain("text-align: center");
    expect(html).toContain("text-align: right");
    expect(html).toContain("text-align: left");

    const parsed = generateJSON(
      '<p style="text-align: center">Centered</p><h2 style="text-align: right">Right heading</h2><blockquote style="text-align: left"><p>Quoted</p></blockquote>',
      extensions,
    );
    const [paragraph, heading, blockquote] = parsed.content ?? [];
    expect(paragraph?.attrs?.textAlign).toBe("center");
    expect(heading?.attrs?.textAlign).toBe("right");
    expect(blockquote?.attrs?.textAlign).toBe("left");

    const unsupported = generateJSON(
      '<p style="text-align: justify">Justified</p>',
      extensions,
    );
    expect(unsupported.content?.[0]?.attrs?.textAlign ?? null).toBeNull();
  });

  it("renders and parses highlight marks", () => {
    const html = generateHTML(
      {
        type: "doc",
        content: [
          {
            type: "paragraph",
            content: [
              { type: "text", text: "key point", marks: [{ type: "highlight" }] },
            ],
          },
        ],
      },
      extensions,
    );
    expect(html).toContain("<mark>key point</mark>");
    const parsed = generateJSON("<p><mark>distilled</mark></p>", extensions);
    const marks = parsed.content?.[0]?.content?.[0]?.marks ?? [];
    expect(marks.some((mark: { type?: string }) => mark.type === "highlight")).toBe(true);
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

describe("wiki link nodes", () => {
  it("renders resolved wiki links with the workspace document URL", () => {
    const html = generateHTML(
      {
        type: "doc",
        content: [
          {
            type: "paragraph",
            content: [
              { type: "text", text: "See " },
              {
                type: "wikiLink",
                attrs: { documentId: "doc-2", title: "Target Note" },
              },
            ],
          },
        ],
      },
      extensions,
    );
    expect(html).toContain('data-wiki-link="true"');
    expect(html).toContain('data-document-id="doc-2"');
    expect(html).toContain('href="/app/ws-1/doc/doc-2"');
    expect(html).toContain("Target Note");
  });

  it("renders unresolved wiki links as non-navigable spans and parses them back", () => {
    const html = generateHTML(
      {
        type: "doc",
        content: [
          {
            type: "paragraph",
            content: [{ type: "wikiLink", attrs: { documentId: null, title: "Future Note" } }],
          },
        ],
      },
      extensions,
    );
    expect(html).toContain("<span");
    expect(html).toContain("wiki-link--unresolved");
    expect(html).not.toContain("href=");

    const json = generateJSON(
      '<p><a data-wiki-link="true" data-document-id="doc-3" data-title="Linked" href="/app/ws-1/doc/doc-3">Linked</a></p>',
      extensions,
    );
    const paragraph = json.content?.[0];
    const node = paragraph?.content?.find(
      (item: { type?: string }) => item.type === "wikiLink",
    );
    expect(node?.attrs?.documentId).toBe("doc-3");
    expect(node?.attrs?.title).toBe("Linked");

    const roundtrip = generateJSON(html, extensions);
    const unresolved = roundtrip.content?.[0]?.content?.find(
      (item: { type?: string }) => item.type === "wikiLink",
    );
    expect(unresolved?.attrs?.documentId).toBeNull();
    expect(unresolved?.attrs?.title).toBe("Future Note");
  });
});
