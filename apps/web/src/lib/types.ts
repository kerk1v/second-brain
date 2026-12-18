export type AuthMode = "dev" | "clerk";

export interface User {
  id: string;
  email: string;
  display_name: string;
}

export interface Workspace {
  id: string;
  slug: string;
  name: string;
  role: "owner" | "admin" | "member" | "viewer";
}

export interface MeResponse {
  user: User;
  workspaces: Workspace[];
}

export interface DocumentContent {
  schema_version: 1;
  blocks: Array<Record<string, unknown>>;
}

export interface DocumentSummary {
  id: string;
  title: string;
  version: number;
  created_at: string;
  updated_at: string;
  space_id: string | null;
  inbox: boolean;
}

export interface Tag {
  id: string;
  name: string;
  color?: string | null;
  created_at?: string;
}

export interface DocumentDetail extends DocumentSummary {
  content: DocumentContent;
  plaintext: string;
  created_by: string;
  updated_by: string;
  content_hash: string;
  tags: Tag[];
}

export interface DocumentListResponse {
  items: DocumentSummary[];
  next_cursor: string | null;
}

export interface VersionSummary {
  id: string;
  version: number;
  title: string;
  source: string;
  created_by: string;
  created_at: string;
}

export interface VersionDetail extends VersionSummary {
  document_id: string;
  content: DocumentContent;
  plaintext: string;
  content_hash: string;
}

export interface Space {
  id: string;
  name: string;
  icon?: string | null;
  position: number;
  created_at: string;
}

export interface NowResponse {
  pinned: DocumentSummary[];
  recent: DocumentSummary[];
}

export interface SearchResult extends DocumentSummary {
  snippet: string;
  rank: number;
}

export interface SearchResponse {
  items: SearchResult[];
  total: number;
}

export interface Attachment {
  id: string;
  document_id: string | null;
  filename: string;
  content_type: string;
  size_bytes: number;
  status: string;
  sha256?: string | null;
  created_at: string;
  download_url: string | null;
  preview_url: string | null;
}

export interface PresignResponse {
  attachment_id: string;
  upload_url: string;
  headers: Record<string, string>;
  expires_in: number;
}

export interface Preferences {
  quiet_hours_enabled: boolean;
  quiet_hours_start: string;
  quiet_hours_end: string;
  timezone: string;
}

export interface Reminder {
  id: string;
  message: string;
  remind_at: string;
  timezone: string;
  status: string;
  document_id: string | null;
  created_at: string;
  delivered_at: string | null;
}

export interface AppNotification {
  id: string;
  title: string;
  body: string;
  reminder_id: string | null;
  created_at: string;
  read_at: string | null;
}

export interface NotificationList {
  items: AppNotification[];
  unread_count: number;
}

export interface ProblemDetails {
  type: string;
  title: string;
  status: number;
  detail: string;
  request_id?: string;
  current_version?: number;
  errors?: Array<{ loc: Array<string | number>; msg: string; type: string }>;
}
