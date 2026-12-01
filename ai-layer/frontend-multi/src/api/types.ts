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
