export interface Session {
  accessToken: string;
  username: string;
  role: string;
  orgType: string;
}

export interface ToolInfo {
  name: string;
  module: string | null;
}

export type FileKind = "template" | "failed_rows" | "working" | "upload" | "companion";

/** A file the assistant produced or the user attached, downloadable through GET /chat/files/{file_id}. */
export interface FileRef {
  file_id: string;
  name: string;
  size: number;
  kind: FileKind;
}

export type UploadKind = "products" | "dealers" | "partners" | "non_partner_products";

export interface Inspection {
  kind: UploadKind | null;
  rows: number;
  header_match: boolean;
  missing_columns: string[];
  extra_columns: string[];
  empty_rows: number;
  allowed: boolean;
  problem: null | "role_not_allowed" | "empty" | "no_template_match" | "ambiguous" | "template_unavailable" | "duplicate_headers";
  needs_companion: boolean;
  /** A dealer's brand products also need the brand authorization and agency credentials PDFs. */
  needs_documents?: boolean;
  warnings: string[];
}

export interface UploadedFile {
  file_id: string;
  name: string;
  size: number;
  /** Absent for a .zip or .pdf: only spreadsheets are inspected. */
  inspection?: Inspection;
}

/** A card shown under an answer. A discriminated union on `type`: add new members here. */
export interface ConfirmUploadCard {
  type: "confirm_upload";
  file_id: string;
  kind: UploadKind;
  rows: number;
  label: string;
  /** True when the same file was already uploaded: show the label as a warning. */
  duplicate?: boolean;
}

export interface ProposedEdit {
  /** The row number in the ORIGINAL sheet. */
  row: number;
  column: string;
  old: string;
  new: string;
  reason: string;
}

export interface EditProposalCard {
  type: "edit_proposal";
  /** Id of the working copy the edits apply to. */
  file_id: string;
  /** Changes every time a new proposal is staged for the file; approve and reject must send it. */
  proposal_id: string;
  edits: ProposedEdit[];
  /** Data rows in the working copy: ALL of them are re-uploaded on Approve, edited or not. */
  rows: number;
  label: string;
}
export type Card = ConfirmUploadCard | EditProposalCard;

/** Result of a card action: success, or the message to show on the card. */
export type ActionResult = { ok: true } | {
      ok: false;
      error: string;
      /** The server answered 409: this action can never succeed, so the card stops offering it. */
      finished?: boolean;
      /** The 409 detail says the proposal was replaced by a newer one. */
      replaced?: boolean;
    };

export interface ChatResult {
  session_id: string;
  answer: string;
  followups?: string[];
  files?: FileRef[];
  cards?: Card[];
  /** Tables, charts and insight cards built from the tool output. */
  blocks?: Block[];
  sources: unknown[];
  tool_calls: number;
}

/** Events sent by POST /chat/stream. */
export interface StreamHandlers {
  onSession?: (sessionId: string) => void;
  onToken?: (text: string) => void;
  /** The model is calling a tool: any text shown so far was a preamble and should be dropped. */
  onTool?: () => void;
  onDone?: (result: ChatResult) => void;
  /** Up to 3 suggested next questions, sent right after the answer is complete. */
  onFollowups?: (questions: string[]) => void;
  /** Files produced by this turn (templates, failed-rows sheets), sent right after the answer. */
  onFiles?: (files: FileRef[]) => void;
  /** Cards to show under this answer, sent right after the answer. */
  onCard?: (card: Card) => void;
}

export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
}

// ---------- blocks: tables, charts and insight cards under an answer ----------

export type ColumnKind = "text" | "number" | "money" | "date" | "percent";
export type Cell = string | number | null;

export interface TableColumn {
  key: string;
  label: string;
  kind: ColumnKind;
}

export interface TableBlock {
  type: "table";
  title: string;
  columns: TableColumn[];
  rows: Record<string, Cell>[];
  total_rows?: number | null;
  truncated?: boolean;
}

export interface ChartSeries {
  name: string;
  values: number[];
}

export interface ChartBlock {
  type: "chart";
  kind: "bar" | "line" | "pie";
  title: string;
  labels: string[];
  series: ChartSeries[];
  unit?: "INR" | "qty" | "count" | null;
}

export interface InsightBlock {
  type: "insight";
  severity: "info" | "warning" | "alert";
  title: string;
  detail: string;
  figures: Record<string, number | string>;
  tool: string;
}

/** A discriminated union on `type`: add new members here. Unknown types are skipped by the renderer. */
export type Block = TableBlock | ChartBlock | InsightBlock;

// ---------- history, feedback, reports ----------

export interface ConversationSummary {
  id: string;
  title: string;
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface StoredMessage {
  role: "user" | "assistant";
  content: string;
  sources: unknown[] | null;
  blocks: Block[] | null;
  created_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  messages: StoredMessage[];
}

export type Rating = "up" | "down";
export type ExportFormat = "xlsx" | "pdf";

export interface ReportSummary {
  id: string;
  title: string;
  question: string;
  tools: string[];
  created_at: string;
  last_run_at: string | null;
}

export interface ReportRunResult {
  tool: string;
  ok: boolean;
  data: unknown;
  note: string | null;
}

export interface ReportRun {
  title: string;
  question: string;
  ran_at: string;
  results: ReportRunResult[];
}

// ---------- preferences ----------

export const LANGUAGES: { code: string; name: string }[] = [
  { code: "en", name: "English" },
  { code: "hi", name: "हिन्दी" },
  { code: "bn", name: "বাংলা" },
  { code: "ta", name: "தமிழ்" },
  { code: "te", name: "తెలుగు" },
  { code: "kn", name: "ಕನ್ನಡ" },
  { code: "ml", name: "മലയാളം" },
  { code: "mr", name: "मराठी" },
  { code: "gu", name: "ગુજરાતી" },
  { code: "pa", name: "ਪੰਜਾਬੀ" },
  { code: "or", name: "ଓଡ଼ିଆ" },
  { code: "as", name: "অসমীয়া" },
  { code: "ur", name: "اردو" },
];

export const PERIODS: { value: string; label: string }[] = [
  { value: "today", label: "Today" },
  { value: "last_7_days", label: "Last 7 days" },
  { value: "last_30_days", label: "Last 30 days" },
  { value: "this_month", label: "This month" },
  { value: "last_month", label: "Last month" },
  { value: "this_quarter", label: "This quarter" },
  { value: "this_year", label: "This year" },
];

export interface Preferences {
  language: string;
  default_period: string;
  favourite_questions: string[];
}

// ---------- alerts ----------

export interface Alert {
  rule_id: string;
  severity: "alert" | "warning" | "info";
  title: string;
  detail: string;
  count: number;
  figures: Record<string, number>;
}

// ---------- usage ----------

export interface UsageWindow {
  requests: number;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
}

export interface Usage {
  today: UsageWindow;
  last_7_days: UsageWindow;
  last_30_days: UsageWindow;
  top_tools: { tool: string; calls: number }[];
  /** Tokens one user may use per day; 0 = no limit. */
  daily_token_quota: number;
}
