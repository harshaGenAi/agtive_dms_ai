import type { Inspection, UploadedFile } from "../api/types";

/** Files the composer accepts (the picker's `accept` and the drag-and-drop check). */
export const ATTACH_EXTENSIONS = [".csv", ".xlsx", ".zip"] as const;
export const ATTACH_ACCEPT = ATTACH_EXTENSIONS.join(",");
/** The backend takes at most 3 file ids per turn. */
export const MAX_STAGED = 3;
/** The backend keeps an uploaded file for 30 minutes; stop offering a companion slightly before that. */
export const COMPANION_TTL_MS = 25 * 60 * 1000;

export const WRONG_TYPE = "Only .csv, .xlsx and .zip files can be attached.";
export const TOO_MANY = `You can attach up to ${MAX_STAGED} files at a time.`;
export const ONE_ZIP = "Attach one ZIP at a time.";
export const ZIP_FIRST = "Attach the spreadsheet first, then the images/documents ZIP.";
export const COMPANION_HINT = "This sheet names image or document files: attach the ZIP too";

interface StagedBase {
  /** Local key for the chip; the server id is only known once the upload finished. */
  localId: string;
  name: string;
  size: number;
}

/** A file in the composer's tray: uploading in the background, ready to send, or refused. */
export type StagedFile = StagedBase &
  (
    | { state: "uploading" }
    | { state: "ready"; upload: UploadedFile; /** When the server got it: companions expire from here. */ uploadedAt: number }
    | { state: "error"; error: string }
  );
export type ReadyFile = Extract<StagedFile, { state: "ready" }>;

export function extensionOf(name: string): (typeof ATTACH_EXTENSIONS)[number] | null {
  const lower = name.toLowerCase();
  return ATTACH_EXTENSIONS.find((ext) => lower.endsWith(ext)) ?? null;
}
export const isZip = (name: string) => extensionOf(name) === ".zip";
export const isSheet = (name: string) => {
  const ext = extensionOf(name);
  return ext === ".csv" || ext === ".xlsx";
};

/** A sheet whose rows name image/document files that must come in a companion .zip. */
export const needsCompanion = (insp: Inspection | undefined) => insp?.needs_companion === true && insp.allowed && !insp.problem;

/** Why the server says a sheet cannot be uploaded as is. Shown on the chip; sending is still allowed. */
export const PROBLEM_TEXT: Record<NonNullable<Inspection["problem"]>, string> = {
  role_not_allowed: "Your role cannot upload this kind of sheet",
  empty: "The sheet has no rows",
  no_template_match: "Does not match a template",
  ambiguous: "Matches more than one template",
  template_unavailable: "The template is not available",
  duplicate_headers: "Has duplicate column names",
};
