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

export interface ChatResult {
  session_id: string;
  answer: string;
  followups?: string[];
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
}

export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
}
