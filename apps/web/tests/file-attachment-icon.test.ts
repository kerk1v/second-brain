import { describe, expect, it } from "vitest";
import { fileAttachmentIconKind } from "@/lib/file-attachment-icon";

describe("fileAttachmentIconKind", () => {
  it("picks an icon family from the content type and filename", () => {
    expect(fileAttachmentIconKind("report.pdf", "application/pdf")).toBe("pdf");
    expect(fileAttachmentIconKind("sheet.csv", "text/csv")).toBe("spreadsheet");
    expect(fileAttachmentIconKind("deck.pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation")).toBe("presentation");
    expect(fileAttachmentIconKind("song.mp3", "audio/mpeg")).toBe("audio");
    expect(fileAttachmentIconKind("clip.mp4", "video/mp4")).toBe("video");
    expect(fileAttachmentIconKind("photo.heic", "image/heic")).toBe("image");
    expect(fileAttachmentIconKind("logo.svg", "image/svg+xml")).toBe("image");
    expect(fileAttachmentIconKind("main.py", "text/plain")).toBe("code");
    expect(fileAttachmentIconKind("book.epub", "application/epub+zip")).toBe("book");
    expect(fileAttachmentIconKind("notes.rtf", "application/rtf")).toBe("document");
    expect(fileAttachmentIconKind("data.bin", "application/octet-stream")).toBe("file");
  });
});
