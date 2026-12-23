import type { ThemeId } from "@/lib/themes";

export interface User {
  id: string;
  email: string;
  display_name: string;
  is_operator?: boolean;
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

export type EditorNode = {
  type?: string;
  attrs?: Record<string, unknown>;
  content?: EditorNode[];
  text?: string;
  marks?: Array<{ type: string; attrs?: Record<string, unknown> }>;
};

export interface EditorDoc {
  type: "doc";
  content?: EditorNode[];
}

export interface DocumentContent {
  schema_version: 2;
  doc: EditorDoc;
}

export interface DocumentSummary {
  id: string;
  title: string;
  version: number;
  created_at: string;
  updated_at: string;
  space_id: string | null;
  inbox: boolean;
  archived_at?: string | null;
  summary?: string | null;
  source_url?: string | null;
}

export type SpaceKind = "project" | "area" | "resource" | "archive";
export type SpaceStatus = "active" | "paused" | "completed";

export interface Tag {
  id: string;
  name: string;
  color?: string | null;
  created_at?: string;
}

export interface TagSuggestion {
  id: string;
  name: string;
  score: number;
  source: "centroid" | "name";
}

export interface TagSuggestionsResponse {
  items: TagSuggestion[];
  degraded: boolean;
  degraded_reason: string | null;
  model: string | null;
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

export interface TrashItem extends DocumentSummary {
  deleted_at: string;
}

export interface TrashListResponse {
  items: TrashItem[];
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
  kind?: SpaceKind;
  outcome?: string | null;
  status?: SpaceStatus;
  due_date?: string | null;
  archived_at?: string | null;
  created_at: string;
}

export interface SmartListItem {
  id: "inbox" | "projects" | "areas" | "resources" | "distilled" | "archive" | string;
  count: number;
}

export interface ShareLink {
  id: string;
  created_at: string;
  expires_at: string | null;
  revoked_at: string | null;
  token?: string | null;
  path?: string | null;
}

export interface SharedDocument {
  title: string;
  content: DocumentContent;
  plaintext: string;
  summary: string | null;
  source_url: string | null;
  updated_at: string;
}

export interface NowResponse {
  pinned: DocumentSummary[];
  recent: DocumentSummary[];
}

export interface SearchResult extends DocumentSummary {
  snippet: string;
  rank: number;
}

export interface Attachment {
  id: string;
  document_id: string | null;
  filename: string;
  content_type: string;
  size_bytes: number;
  status: string;
  sha256?: string | null;
  summary?: string | null;
  summary_status?: string;
  summary_provider?: string | null;
  summary_model?: string | null;
  summary_generated_at?: string | null;
  summarizable?: boolean;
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
  theme: ThemeId;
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

export interface SearchResponse {
  items: SearchResult[];
  total: number;
  mode?: string;
  degraded?: boolean;
  degraded_reason?: string | null;
  reranked?: boolean;
  semantic_enabled?: boolean;
}

export interface GraphNode {
  id: string;
  title: string;
  kind: "document" | "ghost";
  degree: number;
  updated_at?: string | null;
}

export interface GraphEdge {
  source: string;
  target: string;
  link_type: string;
}

export interface GraphResponse {
  scope: "local" | "workspace";
  depth: number;
  nodes: GraphNode[];
  edges: GraphEdge[];
  truncated: boolean;
  total_nodes: number;
}

export interface AIProviderModel {
  model: string;
  capabilities: string[];
  dimensions: number[];
  reasoning_efforts: string[];
  context_window: number | null;
}

export interface AIProvider {
  id: string;
  label: string;
  capabilities: string[];
  default_models: Record<string, string>;
  requires_credentials: boolean;
  models: AIProviderModel[];
}

export interface AICredentialConfig {
  default_model?: string;
  default_reasoning_effort?: string;
}

export interface AICredential {
  id: string;
  provider: string;
  scope: "tenant" | "user";
  label: string;
  credential_hint: string;
  status: string;
  config: AICredentialConfig;
  last_verified_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface UserAISettings {
  monthly_budget_usd: number | null;
  default_provider: string | null;
  default_model: string | null;
  default_reasoning_effort: string | null;
  assistant_opt_out: boolean;
}

export interface WorkspaceAISettings {
  semantic_enabled: boolean;
  embedding_provider: string | null;
  embedding_model: string | null;
  embedding_dimensions: number;
  embedding_generation: string;
  rerank_enabled: boolean;
  rerank_provider: string | null;
  rerank_model: string | null;
  monthly_budget_usd: number | null;
  soft_warning_percent: number;
  allow_personal_credentials: boolean;
  assistant_enabled: boolean;
  default_provider: string | null;
  default_model: string | null;
  default_reasoning_effort: string | null;
  reembed_status: string | null;
  reembed_target_provider: string | null;
  reembed_target_model: string | null;
  reembed_target_generation: string | null;
  embedding_ready: boolean;
  rerank_ready: boolean;
  user_monthly_budget_usd: number | null;
}

export interface AIBudgetState {
  monthly_budget_usd: number | null;
  spent_usd: number;
  ratio: number | null;
  soft_limit_reached: boolean;
  hard_cap_reached: boolean;
}

export interface AIUsageSummary {
  requests: number;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  estimated_cost: number;
  currency: string;
  by_feature: Array<{
    feature: string;
    requests: number;
    total_tokens: number;
    estimated_cost: number;
  }>;
  by_model: Array<{
    provider: string;
    model: string;
    requests: number;
    total_tokens: number;
    estimated_cost: number;
  }>;
  budget: AIBudgetState;
}

export interface AIUsageResponse {
  period: string;
  currency: string;
  pricing_version: string;
  estimated: boolean;
  user: AIUsageSummary;
  workspace: AIUsageSummary | null;
}

export interface AIThreadSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface AIThreadListResponse {
  items: AIThreadSummary[];
}

export interface AICitation {
  index: number;
  document_id: string;
  title: string;
  snippet: string;
}

export interface AIMessage {
  id: string;
  role: "user" | "assistant";
  mode: string;
  content: string;
  citations: AICitation[];
  provider?: string | null;
  model?: string | null;
  reasoning_effort?: string | null;
  usage_id?: string | null;
  created_at: string;
}

export interface AIPendingAction {
  id: string;
  thread_id: string;
  action_type: "create_note" | "update_note" | "apply_suggestions";
  target_document_id?: string | null;
  payload: Record<string, unknown>;
  preview: Record<string, unknown>;
  status: "pending" | "applied" | "cancelled" | "failed";
  result_document_id?: string | null;
  error?: string | null;
  created_at: string;
  resolved_at?: string | null;
}

export interface AIThreadDetail {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  messages: AIMessage[];
  pending_actions: AIPendingAction[];
}

export interface WorkspaceMember {
  user_id: string;
  email: string;
  display_name: string;
  role: "owner" | "admin" | "member" | "viewer";
  status: string;
  created_at: string;
}

export interface WorkspaceInvitation {
  id: string;
  email: string;
  role: "admin" | "member" | "viewer";
  status: string;
  expires_at: string;
  created_at: string;
}

export interface AdminTenant {
  id: string;
  name: string;
  slug: string;
  owner_id: string | null;
  owner_name: string | null;
  owner_email: string | null;
  plan: string;
  plan_label: string;
  subscription_status: string;
  trial_ends_at: string | null;
  entitlements: {
    plan: string;
    label: string;
    max_members: number;
    max_documents: number;
    storage_bytes: number;
  };
  usage: { members: number; documents: number; storage_bytes: number };
  created_at: string;
  deleted_at: string | null;
}

export interface AdminUser {
  id: string;
  email: string;
  display_name: string;
  is_operator: boolean;
  email_verified: boolean;
  workspaces: number;
  owned_workspaces?: number;
  plan?: string;
  plan_label?: string;
  plan_source?: string | null;
  subscription_status?: string;
  usage?: { members: number; documents: number; storage_bytes: number };
  entitlements?: {
    max_members?: number;
    max_documents?: number;
    storage_bytes?: number;
    [key: string]: unknown;
  };
  created_at: string;
  deleted_at: string | null;
}

export interface AdminAuditEvent {
  id: string;
  tenant_id: string | null;
  actor_user_id: string | null;
  action: string;
  target_type: string;
  target_id: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export type PlanAccessPolicy = "public" | "admin_only" | "granted";

export interface AdminPlan {
  id: string;
  label: string;
  description: string;
  access_policy: PlanAccessPolicy;
  max_members: number;
  max_documents: number;
  storage_bytes: number;
  monthly_price_usd: number;
  yearly_price_usd: number;
  trial_days: number;
  is_active: boolean;
  position: number;
  assigned_tenants: number;
  yearly_savings_percent: number | null;
}

export interface PlanGrant {
  id: string;
  plan_id: string;
  user_id: string;
  email: string;
  display_name: string;
  granted_by: string;
  reason: string;
  created_at: string;
  revoked_at: string | null;
  expires_at: string | null;
  active: boolean;
}

export interface PublicPlan {
  id: string;
  label: string;
  description: string;
  access_policy: PlanAccessPolicy;
  eligible: boolean;
  max_members: number;
  max_documents: number;
  storage_bytes: number;
  monthly_price_usd: number;
  yearly_price_usd: number;
  trial_days: number;
  yearly_savings_percent: number | null;
}

export interface BillingStatus {
  plan: string;
  plan_label: string;
  access_policy: PlanAccessPolicy;
  plan_source: string | null;
  owner_id: string | null;
  owner_name: string | null;
  owner_email: string | null;
  owned_workspaces: number;
  usage: { members: number; documents: number; storage_bytes: number };
  subscription_status: string;
  billing_interval: "month" | "year" | null;
  trial_ends_at: string | null;
  current_period_end: string | null;
  trial_used: boolean;
  has_stripe_customer: boolean;
  has_stripe_subscription: boolean;
  billing_configured: boolean;
  monthly_price_usd: number;
  yearly_price_usd: number;
  max_members: number;
  max_documents: number;
  storage_bytes: number;
  can_manage: boolean;
}
