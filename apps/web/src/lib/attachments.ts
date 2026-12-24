import { ApiError } from "@/lib/api-client";
import type { Attachment, ProblemDetails } from "@/lib/types";

// Inline-renderable raster images (ADR 0050). Mirrors the server policy in
// services/api/app/attachments/policy.py.
export const EDITOR_IMAGE_TYPES = new Set([
  "image/png",
  "image/jpeg",
  "image/gif",
  "image/webp",
  "image/avif",
  "image/bmp",
]);

export const ALLOWED_ATTACHMENT_TYPES = new Set([
  ...EDITOR_IMAGE_TYPES,
  "image/heic",
  "image/heif",
  "image/tiff",
  "application/pdf",
  "text/plain",
  "text/markdown",
  "text/csv",
  "application/json",
  "application/xml",
  "application/rtf",
  "application/epub+zip",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  "application/vnd.openxmlformats-officedocument.presentationml.presentation",
  "application/vnd.oasis.opendocument.text",
  "application/vnd.oasis.opendocument.spreadsheet",
  "application/vnd.oasis.opendocument.presentation",
  "application/vnd.apple.pages",
  "application/vnd.apple.numbers",
  "application/vnd.apple.keynote",
  "audio/mpeg",
  "audio/mp4",
  "audio/wav",
  "audio/ogg",
  "audio/flac",
  "video/mp4",
  "video/webm",
  "video/quicktime",
  "image/svg+xml",
  "text/html",
]);

const EXTENSION_CONTENT_TYPES: Record<string, string> = {
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".gif": "image/gif",
  ".webp": "image/webp",
  ".avif": "image/avif",
  ".bmp": "image/bmp",
  ".heic": "image/heic",
  ".heif": "image/heif",
  ".tif": "image/tiff",
  ".tiff": "image/tiff",
  ".pdf": "application/pdf",
  ".txt": "text/plain",
  ".md": "text/markdown",
  ".markdown": "text/markdown",
  ".csv": "text/csv",
  ".json": "application/json",
  ".xml": "application/xml",
  ".rtf": "application/rtf",
  ".epub": "application/epub+zip",
  ".docx":
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  ".pptx":
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
  ".odt": "application/vnd.oasis.opendocument.text",
  ".ods": "application/vnd.oasis.opendocument.spreadsheet",
  ".odp": "application/vnd.oasis.opendocument.presentation",
  ".pages": "application/vnd.apple.pages",
  ".numbers": "application/vnd.apple.numbers",
  ".key": "application/vnd.apple.keynote",
  ".keynote": "application/vnd.apple.keynote",
  ".mp3": "audio/mpeg",
  ".m4a": "audio/mp4",
  ".wav": "audio/wav",
  ".ogg": "audio/ogg",
  ".flac": "audio/flac",
  ".mp4": "video/mp4",
  ".webm": "video/webm",
  ".mov": "video/quicktime",
  ".svg": "image/svg+xml",
  ".html": "text/html",
  ".htm": "text/html",
  ".py": "text/plain",
  ".ts": "text/plain",
  ".js": "text/plain",
  ".go": "text/plain",
  ".rs": "text/plain",
  ".java": "text/plain",
  ".c": "text/plain",
  ".h": "text/plain",
  ".sql": "text/plain",
  ".yml": "text/plain",
  ".yaml": "text/plain",
  ".toml": "text/plain",
  ".sh": "text/plain",
  ".css": "text/plain",
};

/** Accepted input file types for pickers and drop targets. */
export const ATTACHMENT_ACCEPT = [
  ...EDITOR_IMAGE_TYPES,
  "image/heic",
  "image/heif",
  "image/tiff",
  "image/svg+xml",
  "application/pdf",
  "text/plain",
  "text/markdown",
  "text/csv",
  "application/json",
  "application/xml",
  "application/rtf",
  "application/epub+zip",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  "application/vnd.openxmlformats-officedocument.presentationml.presentation",
  "application/vnd.oasis.opendocument.text",
  "application/vnd.oasis.opendocument.spreadsheet",
  "application/vnd.oasis.opendocument.presentation",
  "audio/mpeg",
  "audio/mp4",
  "audio/wav",
  "audio/ogg",
  "audio/flac",
  "video/mp4",
  "video/webm",
  "video/quicktime",
  "text/html",
  ".md",
  ".py",
  ".ts",
  ".js",
  ".go",
  ".rs",
  ".java",
  ".c",
  ".h",
  ".sql",
  ".yml",
  ".yaml",
  ".toml",
  ".sh",
  ".css",
  ".rtf",
  ".epub",
  ".pages",
  ".numbers",
  ".key",
  ".heic",
  ".heif",
  ".tif",
  ".tiff",
  ".avif",
  ".bmp",
  ".m4a",
  ".ogg",
  ".flac",
  ".mov",
].join(",");

export class ImageUploadError extends Error {
  code:
    | "unsupported-type"
    | "upload-failed"
    | "network"
    | "malware-detected"
    | "scanner-unavailable";
  constructor(code: ImageUploadError["code"], message?: string) {
    super(message ?? code);
    this.name = "ImageUploadError";
    this.code = code;
  }
}

function genericType(value: string): boolean {
  const normalized = value.split(";", 1)[0].trim().toLowerCase();
  return normalized === "" || normalized === "application/octet-stream";
}

/**
 * Resolve the canonical content type the API will accept, falling back to
 * the filename extension when the browser reports an empty or generic type.
 * Returns null for unsupported files.
 */
const BROWSER_TYPE_ALIASES: Record<string, string> = {
  ".csv": "text/csv",
  ".md": "text/markdown",
  ".json": "application/json",
  ".xml": "application/xml",
  ".rtf": "application/rtf",
};

export function resolveAttachmentContentType(file: File): string | null {
  const normalized = (file.type || "").split(";", 1)[0].trim().toLowerCase();
  if (ALLOWED_ATTACHMENT_TYPES.has(normalized)) return normalized;
  const match = /\.([^./\\]+)$/.exec(file.name || "");
  const suffix = match ? `.${match[1].toLowerCase()}` : "";
  // Browsers report quirky types for some formats (for example
  // application/vnd.ms-excel for CSV); map those by extension.
  if (suffix && BROWSER_TYPE_ALIASES[suffix]) {
    if (
      genericType(file.type || "") ||
      normalized === "application/vnd.ms-excel" ||
      normalized === "text/x-markdown" ||
      normalized === "text/json" ||
      normalized === "text/xml" ||
      normalized === "text/rtf"
    ) {
      return BROWSER_TYPE_ALIASES[suffix];
    }
  }
  if (!genericType(file.type || "")) return null;
  if (!suffix) return null;
  return EXTENSION_CONTENT_TYPES[suffix] ?? null;
}

export function isAllowedAttachmentFile(file: File): boolean {
  return resolveAttachmentContentType(file) !== null;
}

/** True when the file can render inline as an editor image (ADR 0050). */
export function isInlineImageFile(file: File): boolean {
  const resolved = resolveAttachmentContentType(file);
  return resolved !== null && EDITOR_IMAGE_TYPES.has(resolved);
}

export function isSupportedImageFile(file: File): boolean {
  return EDITOR_IMAGE_TYPES.has((file.type || "").toLowerCase());
}

export function attachmentContentUrl(workspaceId: string, attachmentId: string): string {
  return `/api/backend/v1/workspaces/${encodeURIComponent(workspaceId)}/attachments/${encodeURIComponent(attachmentId)}/content`;
}

export function attachmentDownloadUrl(workspaceId: string, attachmentId: string): string {
  return `/api/backend/v1/workspaces/${encodeURIComponent(workspaceId)}/attachments/${encodeURIComponent(attachmentId)}/download`;
}

export function attachmentPreviewUrl(workspaceId: string, attachmentId: string): string {
  return `/api/backend/v1/workspaces/${encodeURIComponent(workspaceId)}/attachments/${encodeURIComponent(attachmentId)}/preview`;
}

/** True when the content type can be served inline by the API content proxy. */
export function isInlineImageContentType(contentType: string): boolean {
  return EDITOR_IMAGE_TYPES.has((contentType || "").split(";", 1)[0].trim().toLowerCase());
}

export interface UploadedImage {
  attachmentId: string;
  filename: string;
}

export interface UploadedAttachment extends UploadedImage {
  contentType: string;
  sizeBytes: number;
}

/**
 * Upload any allowed attachment. Bytes go to the API (through the Next.js BFF)
 * and the API stores them in object storage; browsers never talk to the bucket
 * or receive storage URLs (ADR 0058).
 */
export async function uploadAttachment(
  workspaceId: string,
  documentId: string,
  file: File,
): Promise<UploadedAttachment> {
  const contentType = resolveAttachmentContentType(file);
  if (!contentType) {
    throw new ImageUploadError("unsupported-type");
  }
  const filename = file.name || "file";
  const params = new URLSearchParams({ filename });
  if (documentId) params.set("document_id", documentId);
  let response: Response;
  try {
    response = await fetch(
      `/api/backend/v1/workspaces/${encodeURIComponent(workspaceId)}/attachments?${params.toString()}`,
      {
        method: "POST",
        headers: { "content-type": contentType },
        body: file,
        cache: "no-store",
      },
    );
  } catch {
    throw new ImageUploadError("network");
  }
  if (!response.ok) {
    let problem: ProblemDetails | null = null;
    try {
      problem = (await response.json()) as ProblemDetails;
    } catch {
      problem = null;
    }
    const detail = problem?.detail;
    const type = problem?.type ?? "";
    if (type.endsWith("malware-detected")) {
      throw new ImageUploadError("malware-detected", detail);
    }
    if (type.endsWith("scanning-unavailable")) {
      throw new ImageUploadError("scanner-unavailable", detail);
    }
    throw new ImageUploadError("upload-failed", detail);
  }
  const attachment = (await response.json()) as Attachment;
  return {
    attachmentId: attachment.id,
    filename: attachment.filename || filename,
    contentType: attachment.content_type || contentType,
    sizeBytes: attachment.size_bytes ?? file.size,
  };
}

/** Upload an editor image through the API upload endpoint. */
export async function uploadImageAttachment(
  workspaceId: string,
  documentId: string,
  file: File,
): Promise<UploadedImage> {
  if (!isSupportedImageFile(file)) {
    throw new ImageUploadError("unsupported-type");
  }
  const { attachmentId, filename } = await uploadAttachment(
    workspaceId,
    documentId,
    file,
  );
  return { attachmentId, filename };
}

export interface AttachmentNodeInput {
  attachmentId: string;
  filename: string;
  contentType: string;
  sizeBytes?: number;
}

/** Build the editor node for an attachment: inline image or file card. */
export function attachmentEditorNode(input: AttachmentNodeInput): Record<string, unknown> {
  if (EDITOR_IMAGE_TYPES.has((input.contentType || "").toLowerCase())) {
    return {
      type: "image",
      attrs: {
        attachmentId: input.attachmentId,
        src: null,
        alt: input.filename,
        title: input.filename,
      },
    };
  }
  return {
    type: "fileAttachment",
    attrs: {
      attachmentId: input.attachmentId,
      filename: input.filename,
      contentType: input.contentType,
      sizeBytes: input.sizeBytes ?? 0,
    },
  };
}

/** Extract every allowed attachment from a drop or paste transfer. */
export function attachmentFilesFrom(data: DataTransfer | null): File[] {
  if (!data) return [];
  const files: File[] = [];
  for (const item of Array.from(data.files ?? [])) {
    if (isAllowedAttachmentFile(item)) files.push(item);
  }
  if (files.length === 0) {
    for (const item of Array.from(data.items ?? [])) {
      if (item.kind === "file") {
        const file = item.getAsFile();
        if (file && isAllowedAttachmentFile(file)) files.push(file);
      }
    }
  }
  return files;
}

/** Back-compat alias for image-only transfers. */
export function imageFilesFrom(data: DataTransfer | null): File[] {
  if (!data) return [];
  const files: File[] = [];
  for (const item of Array.from(data.files ?? [])) {
    if (isInlineImageFile(item)) files.push(item);
  }
  return files;
}

/** Ask the BFF to generate a BYO-AI summary for a document attachment. */
export async function summarizeAttachment(
  workspaceId: string,
  attachmentId: string,
): Promise<Attachment> {
  const response = await fetch("/api/attachments/summary", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ workspace_id: workspaceId, attachment_id: attachmentId }),
    cache: "no-store",
  });
  if (!response.ok) {
    let problem: ProblemDetails;
    try {
      problem = (await response.json()) as ProblemDetails;
    } catch {
      problem = {
        type: "urn:secondbrain:problem:http-error",
        title: "Request failed",
        status: response.status,
        detail: `Request failed (${response.status})`,
      };
    }
    throw new ApiError(response.status, problem);
  }
  const data = (await response.json()) as { attachment: Attachment };
  return data.attachment;
}
