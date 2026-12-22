export type FileAttachmentIconKind =
  | "pdf"
  | "spreadsheet"
  | "presentation"
  | "audio"
  | "video"
  | "image"
  | "code"
  | "book"
  | "document"
  | "file";

const CODE_EXTENSIONS = new Set([
  "py",
  "ts",
  "js",
  "go",
  "rs",
  "java",
  "c",
  "h",
  "sql",
  "yml",
  "yaml",
  "toml",
  "sh",
  "css",
  "json",
  "xml",
  "html",
  "htm",
]);

const SPREADSHEET_EXTENSIONS = new Set(["csv", "xlsx", "ods", "numbers"]);
const PRESENTATION_EXTENSIONS = new Set(["pptx", "odp", "key", "keynote"]);
const DOCUMENT_EXTENSIONS = new Set([
  "txt",
  "md",
  "markdown",
  "rtf",
  "docx",
  "odt",
  "pages",
]);

/**
 * Pick a file-type icon family for an inline file attachment card. The
 * content type is canonical (resolved by the upload helper); the extension
 * resolves ambiguous generic types such as text/plain.
 */
export function fileAttachmentIconKind(
  filename: string,
  contentType: string,
): FileAttachmentIconKind {
  const type = (contentType || "").split(";", 1)[0].trim().toLowerCase();
  const match = /\.([^./\\]+)$/.exec(filename || "");
  const ext = match ? match[1].toLowerCase() : "";

  if (type === "application/pdf" || ext === "pdf") return "pdf";
  if (type.startsWith("audio/")) return "audio";
  if (type.startsWith("video/")) return "video";
  if (type.startsWith("image/")) return "image";
  if (type === "application/epub+zip" || ext === "epub") return "book";
  if (SPREADSHEET_EXTENSIONS.has(ext)) return "spreadsheet";
  if (type === "text/csv" || type.includes("spreadsheetml") || type.includes("opendocument.spreadsheet")) {
    return "spreadsheet";
  }
  if (PRESENTATION_EXTENSIONS.has(ext)) return "presentation";
  if (type.includes("presentationml") || type.includes("opendocument.presentation")) {
    return "presentation";
  }
  if (CODE_EXTENSIONS.has(ext)) return "code";
  if (type === "application/json" || type === "application/xml" || type === "text/html") {
    return "code";
  }
  if (DOCUMENT_EXTENSIONS.has(ext)) return "document";
  if (type === "application/rtf" || type.startsWith("text/")) return "document";
  return "file";
}
