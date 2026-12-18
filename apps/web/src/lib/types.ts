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
}

export interface DocumentDetail extends DocumentSummary {
  content: DocumentContent;
  plaintext: string;
  created_by: string;
  updated_by: string;
}

export interface DocumentListResponse {
  items: DocumentSummary[];
  next_cursor: string | null;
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
