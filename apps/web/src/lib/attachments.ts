import { ApiError, apiFetch } from "@/lib/api-client";
import type { Attachment, PresignResponse, ProblemDetails } from "@/lib/types";

export const EDITOR_IMAGE_TYPES = new Set([
  "image/png",
  "image/jpeg",
  "image/gif",
  "image/webp",
]);

export class ImageUploadError extends Error {
  code: "unsupported-type" | "upload-failed" | "network";
  constructor(code: ImageUploadError["code"], message?: string) {
    super(message ?? code);
    this.name = "ImageUploadError";
    this.code = code;
  }
}

export function isSupportedImageFile(file: File): boolean {
  return EDITOR_IMAGE_TYPES.has(file.type.toLowerCase());
}

export function attachmentContentUrl(workspaceId: string, attachmentId: string): string {
  return `/api/backend/v1/workspaces/${encodeURIComponent(workspaceId)}/attachments/${encodeURIComponent(attachmentId)}/content`;
}

export interface UploadedImage {
  attachmentId: string;
  filename: string;
}

/** Upload an editor image through the existing presign -> PUT -> confirm flow. */
export async function uploadImageAttachment(
  workspaceId: string,
  documentId: string,
  file: File,
): Promise<UploadedImage> {
  if (!isSupportedImageFile(file)) {
    throw new ImageUploadError("unsupported-type");
  }
  const presign = await apiFetch<PresignResponse>(
    `/v1/workspaces/${encodeURIComponent(workspaceId)}/attachments/presign`,
    {
      method: "POST",
      body: JSON.stringify({
        filename: file.name || "image",
        content_type: file.type,
        size_bytes: file.size,
        document_id: documentId,
      }),
    },
  );
  let put: Response;
  try {
    put = await fetch(presign.upload_url, {
      method: "PUT",
      headers: presign.headers,
      body: file,
    });
  } catch {
    throw new ImageUploadError("network");
  }
  if (!put.ok) {
    throw new ImageUploadError("upload-failed");
  }
  await apiFetch<Attachment>(
    `/v1/workspaces/${encodeURIComponent(workspaceId)}/attachments/${encodeURIComponent(presign.attachment_id)}/confirm`,
    { method: "POST", body: JSON.stringify({}) },
  );
  return { attachmentId: presign.attachment_id, filename: file.name || "image" };
}

export function imageFilesFrom(data: DataTransfer | null): File[] {
  if (!data) return [];
  const files: File[] = [];
  for (const item of Array.from(data.files ?? [])) {
    if (isSupportedImageFile(item)) files.push(item);
  }
  if (files.length === 0) {
    for (const item of Array.from(data.items ?? [])) {
      if (item.kind === "file") {
        const file = item.getAsFile();
        if (file && isSupportedImageFile(file)) files.push(file);
      }
    }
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
