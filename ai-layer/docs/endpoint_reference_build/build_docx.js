const fs = require("fs");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, ShadingType, BorderStyle,
  AlignmentType, HeadingLevel, PageOrientation, Footer, PageNumber, LevelFormat, PageBreak,
} = require("docx");

const D = JSON.parse(fs.readFileSync("final.json", "utf8"));
const EXTRA = fs.existsSync("appendix_c.json") ? JSON.parse(fs.readFileSync("appendix_c.json", "utf8")) : [];
const OUT = process.argv[2] || "Endpoint_Reference.docx";

const PAGE_W = 15840, PAGE_H = 12240, MARGIN = 720;           // US Letter landscape, 0.5 inch margins
const W = PAGE_W - 2 * MARGIN;                                // 14400
const FONT = "Arial", MONO = "Consolas";
const clean = (s) => String(s == null ? "" : s).replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, "");

const border = { style: BorderStyle.SINGLE, size: 4, color: "B8C0CC" };
const borders = { top: border, bottom: border, left: border, right: border };
const NONE = { style: BorderStyle.NONE, size: 0, color: "FFFFFF" };

function run(text, o = {}) {
  return new TextRun({ text: clean(text), font: o.font || FONT, size: o.size || 18, bold: !!o.bold, italics: !!o.italics, color: o.color });
}
function para(children, o = {}) {
  return new Paragraph({ children: Array.isArray(children) ? children : [children], spacing: { before: o.before || 0, after: o.after == null ? 40 : o.after, line: o.line }, keepNext: !!o.keepNext, alignment: o.align, indent: o.indent });
}
function textParas(lines, o = {}) {
  const arr = (Array.isArray(lines) ? lines : [lines]).flatMap((l) => clean(l).split("\n"));
  return arr.map((l, i) => para(run(l, { size: o.size || 17, font: o.font, color: o.color }), { keepNext: o.keepNext, after: 20 }));
}
function cell(children, width, o = {}) {
  return new TableCell({
    children, width: { size: width, type: WidthType.DXA }, columnSpan: o.span, borders, verticalAlign: o.valign,
    shading: o.fill ? { fill: o.fill, type: ShadingType.CLEAR, color: "auto" } : undefined,
    margins: { top: 50, bottom: 50, left: 100, right: 100 },
  });
}

// ---------- endpoint card ----------------------------------------------------------------
const TAGFILL = { "Yes": "CDEBD2", "Built, not bound": "FBE5B6", "No": "E4E7EB" };
const METHODCOLOR = { GET: "1F6F43", POST: "8A4B00", PUT: "6B3FA0", PATCH: "6B3FA0", DELETE: "A12622" };
const LABW = 1700, TAGW = 1900, CONTW = W - LABW - TAGW;

function card(e) {
  const rows = [];
  const hdr = [
    run(e.n + "   ", { bold: true, size: 19 }),
    run(e.method + " ", { bold: true, size: 19, color: METHODCOLOR[e.method] || "000000" }),
    run(e.path, { bold: true, size: 19, font: MONO }),
  ];
  if (e.new) hdr.push(run("   NEW since 18 Nov", { bold: true, size: 15, color: "B45309" }));
  if (e.service !== "core") hdr.push(run("   [" + e.service + " service]", { size: 15, color: "555555" }));
  rows.push(new TableRow({
    cantSplit: true,
    children: [
      cell([para(hdr, { keepNext: true, after: 0 })], LABW + CONTW, { span: 2, fill: "E6ECF3" }),
      cell([para(run(e.tag, { bold: true, size: 17 }), { align: AlignmentType.CENTER, keepNext: true, after: 0 })], TAGW, { fill: TAGFILL[e.tag] || "E4E7EB", valign: "center" }),
    ],
  }));
  function body(label, kids, last) {
    rows.push(new TableRow({
      cantSplit: false,
      children: [
        cell([para(run(label, { bold: true, size: 16, color: "34495E" }), { keepNext: !last, after: 0 })], LABW, { fill: "F6F8FA" }),
        cell(kids, CONTW + TAGW, { span: 2 }),
      ],
    }));
  }
  body("What it is for", textParas(e.purpose, { keepNext: true }));
  const acc = [...textParas(e.access || "Not determined", { keepNext: true })];
  if (e.access_note) acc.push(para(run("Note: " + e.access_note, { size: 16, italics: true, color: "444444" }), { keepNext: true, after: 20 }));
  if (e.ui) acc.push(para(run("Seen in UI source (Nov 19 copy): " + e.ui.join("; "), { size: 15, color: "555555" }), { keepNext: true, after: 20 }));
  if (e.review) acc.push(para(run("Access rule not fully confirmed by code reading.", { size: 15, italics: true, color: "B45309" }), { keepNext: true, after: 20 }));
  body("Who can call it", acc);
  body("Inputs", textParas(e.inputs, { keepNext: true, font: MONO, size: 16 }));
  const out = [...textParas(e.outputs, { keepNext: true, font: MONO, size: 16 }), para(run("Confidence: " + e.confidence, { size: 15, bold: true, color: e.confidence === "exact" ? "1F6F43" : "B45309" }), { keepNext: true, after: 20 })];
  body("Outputs", out);
  body("In chat tools", textParas(e.tools, { size: 16 }), true);
  return new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: [LABW, CONTW, TAGW], rows });
}

// ---------- generic tables ---------------------------------------------------------------
function simpleTable(headers, data, widths, o = {}) {
  const sum = widths.reduce((a, b) => a + b, 0);
  const hr = new TableRow({ tableHeader: true, cantSplit: true, children: headers.map((h, i) => cell([para(run(h, { bold: true, size: 16, color: "FFFFFF" }), { after: 0 })], widths[i], { fill: "2F4B66" })) });
  const rows = data.map((r, ri) => new TableRow({ cantSplit: true, children: r.map((c, i) => cell(textParas(String(c == null ? "" : c), { size: o.size || 16, font: i === (o.monoCol == null ? -1 : o.monoCol) ? MONO : undefined, keepNext: false }), widths[i], { fill: ri % 2 ? "F7F9FB" : undefined })) }));
  return new Table({ width: { size: sum, type: WidthType.DXA }, columnWidths: widths, rows: [hr, ...rows] });
}
const H1 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun({ text: clean(t), font: FONT })], pageBreakBefore: true });
const H1n = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun({ text: clean(t), font: FONT })] });
const H2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun({ text: clean(t), font: FONT })] });
const P = (t, o = {}) => para(run(t, { size: o.size || 20, bold: o.bold, italics: o.italics, color: o.color }), { after: o.after == null ? 100 : o.after, before: o.before });
const bullet = (t) => new Paragraph({ numbering: { reference: "bul", level: 0 }, children: [run(t, { size: 20 })], spacing: { after: 60 } });
const spacer = () => new Paragraph({ children: [], spacing: { before: 0, after: 90 } });

const M = D.meta, SUM = D.summary;
const total = M.rows;
const children = [];

// ---------- title -------------------------------------------------------------------------
children.push(new Paragraph({ children: [], spacing: { before: 1800 } }));
children.push(new Paragraph({ heading: HeadingLevel.TITLE, children: [new TextRun({ text: "Agtive DMS: Endpoint Reference", font: FONT })] }));
children.push(P("Every backend endpoint: what it is for, who can call it, what it takes, what it returns, and whether an AI chat tool wraps it.", { size: 26, color: "444444", after: 300 }));
children.push(P("Source: dms_backend-UAT (read only), files as of 2026-11-23.   Built: " + M.snapshot + ".", { size: 22 }));
children.push(P(`${total} endpoints in ${D.modules.length} sections. ${M.decorators} route definitions were read; routes mounted twice are counted once.`, { size: 22 }));
const conf = M.confidence || {};
children.push(P(`Output detail: ${conf.exact || 0} rows exact, ${conf.partial || 0} partial (some fields are free-form or built dynamically), ${conf.unclear || 0} unclear.`, { size: 22 }));

// ---------- how to read -------------------------------------------------------------------
children.push(H1("How to read this document"));
children.push(P("Each endpoint is one card. The heading line shows the number, the method, the path and a tag on the right that says whether a chat tool wraps it. Cards are grouped by the module sections of the earlier API list (1 to 29), then by route group, then by resource: list, detail, create, update, delete. Paths start with /api/v1 unless the card says another service."));
children.push(H2("Card lines"));
[
  "What it is for: one sentence. Taken from the earlier API list where the endpoint existed, otherwise written from the code.",
  "Who can call it: the route's own guard, read from the code. Where the service checks more (for example ownership), a note says so. It does not include menu grants, which come from the database (see Who can call what).",
  "Inputs: path, query, header, form and file parameters, and the fields of the JSON body (nested objects are shown indented), with type, required or optional, default and limits. Names are the names on the wire (for example a query parameter called pageSize, or the header X-Partner-Code). Required or optional comes from the request model; a handler can add checks the model does not show, such as needing at least one item in a list.",
  "Outputs: the exact fields of the response, read from the service code. Most routes return {code, status, message, data}; paginated lists add a top-level total. Confidence says how sure the reading is.",
  "In chat tools: the tool names grouped by user type, with the menu module or role that gates each one. If there is no tool, the reason is given.",
].forEach((t) => children.push(bullet(t)));
children.push(H2("Tags and confidence"));
children.push(simpleTable(["Value", "Meaning"], [
  ["Yes", "At least one registered chat tool calls this endpoint. The card lists the tool names per user type."],
  ["Built, not bound", "A tool exists in the code but is not registered, so the model never sees it. These are the four activity approval actions."],
  ["No", "No tool. The reason follows: write action, file or export, not safe to expose, admin or platform only, separate authentication, or not built yet."],
  ["exact", "Every builder behind the response was read and all fields are listed."],
  ["partial", "Some fields are free-form JSON, built dynamically, or come from an untyped source. Known fields are listed and the free-form part is named."],
  ["unclear", "The response could not be traced from this repository, for example when it passes through another service."],
  ["NEW since 18 Nov", "The endpoint is in the code but was not in the earlier API list dated 18 November."],
], [2400, W - 2400]));
children.push(spacer());
children.push(H2("What the chat tools do to a response"));
children.push(P("A tool call returns the response data with these changes: only the first 20 rows of a list are passed to the model (the total is kept); any field whose name contains password, hash, token, secret, otp, aadhaar, pan_number, account_number or ifsc is removed; fields named mobile, phone, email or contact_number are masked. These apply to chat tools only. The endpoints themselves return the full data."));

// ---------- summary ----------------------------------------------------------------------
children.push(H1("Summary"));
children.push(P(`${total} endpoints. ${SUM.reduce((a, s) => a + s.yes, 0)} are wrapped by a registered tool, ${SUM.reduce((a, s) => a + s.unbound, 0)} by an unbound tool, and ${SUM.reduce((a, s) => a + s.no, 0)} have no tool. ${SUM.reduce((a, s) => a + s.new, 0)} endpoints are new since the 18 November list, and none from that list are gone.`));
if (M.recon) children.push(P(`How the count was reached: ${M.recon.defs} route definitions were read. ${M.recon.unmounted} are not mounted by any application and have no card (Appendix B). ${M.recon.merged} were defined in more than one place for the same URL and are counted once. ${M.recon.extra} extra rows come from definitions that serve several methods or several services. That gives ${M.recon.rows} endpoints.`, { size: 18, italics: true }));
children.push(simpleTable(
  ["#", "Module", "Total", "GET", "POST", "PUT", "PATCH", "DELETE", "Other", "Tool: yes", "Not bound", "No tool", "New"],
  SUM.map((s) => [s.n, s.title, s.total, s.GET, s.POST, s.PUT, s.PATCH, s.DELETE, s.other, s.yes, s.unbound, s.no, s.new]),
  [600, 4200, 800, 800, 800, 800, 800, 900, 800, 1000, 1000, 1000, 900]));

// ---------- who can call what ------------------------------------------------------------
children.push(H1("Who can call what"));
children.push(P("A call is allowed when it passes the route's guard. The guards in this backend are:"));
[
  "Any logged-in user: the request needs a valid token (get_current_user). Nothing else is checked by the route.",
  "Role list: RoleChecker with role names, or RoleIdChecker with role ids. The same constant name (for example ADMIN_ROLES) holds different lists in different files, so each card shows the resolved list.",
  "Org-type helpers: functions such as _require_partner, _require_dealer and _require_influencer check the caller's org type (and sometimes the role) and raise a refusal otherwise.",
  "Inline checks: the handler or the service compares org type, role or ownership itself. Cards mention these when found.",
  "No guard: some routes are public, and the QR and Loyalty applications use their own headers or middleware instead. Cards say which.",
].forEach((t) => children.push(bullet(t)));
children.push(P("Role ids are not the same in the seed data and on the live UAT database, so a guard that lists role ids (RoleIdChecker) may mean different roles on UAT than the seed comments suggest. Live ids seen on the test accounts: R002 Partner Admin, R003 Dealer, R008 Sub-Dealer Admin, R308 Retailer Admin, R007 Farmer, R009 Influencer, R309 Fpo. The seed data lists R007 as Dealer, R009 as Sub-Dealer and R004 to R006 and R010 to R011 as other partner, dealer and retailer roles. Cards show the role names the code resolves from its own lists; where a guard lists ids, the card names the role the seed comment gives, which may differ on UAT."));
children.push(H2("Roles and menus seen on the UAT environment"));
children.push(P("One login per test account, then a read of the account's role and menu (view permission). The menu comes from the database, not from code, so it differs from the seed list."));
const menuRows = (M.menu_effect || []).map((e) => [e.label, `${e.role} (${e.role_id})`, e.org, e.view_modules.length ? e.view_modules.join("; ") : "(no menu modules)"]);
children.push(simpleTable(["Account", "Role (id)", "Org type", "Menu modules with view permission"], menuRows, [1900, 2400, 1500, W - 5800], { size: 15 }));
children.push(P("Not tested: the first Retailer account and the four internal roles (Area Sales Manager, Zonal Manager, Divisional Sales Head, Marketing Head Office). Their logins were refused with 'Invalid username or password', so their menus are not shown. The second Retailer account worked and is listed above.", { before: 100, size: 18, italics: true }));
children.push(P("The Farmer test account carries the Partner portal's menu in the database, which looks like test-data setup rather than the intended Farmer access. Farmer, Influencer and FPO users are gated by role in the chat service, because they have no seeded menu modules.", { size: 18, italics: true }));

// ---------- module sections --------------------------------------------------------------
for (const m of D.modules) {
  children.push(H1(`${m.n === 30 ? "S" : m.n}. ${m.title}: ${m.count} endpoint${m.count === 1 ? "" : "s"}`));
  if (m.desc) children.push(P(m.desc, { color: "444444" }));
  for (const g of m.groups) {
    children.push(H2(`${g.name} (${g.rows.length})`));
    for (const e of g.rows) { children.push(card(e)); children.push(spacer()); }
  }
}

// ---------- appendix A: tool index --------------------------------------------------------
const UT = { PARTNER: "Partner", DEALER: "Dealer", SUB_DEALER: "Sub-Dealer", RETAILER: "Retailer", FARMER: "Farmer", INFLUENCER: "Influencer", FPO: "FPO" };
children.push(H1("Appendix A. Chat tool index"));
children.push(P(`${M.tools.length} tools: ${M.tools.filter((t) => t.bound).length} registered and ${M.tools.filter((t) => !t.bound).length} built but not bound. ${new Set(M.tools.map((t) => t.method + " " + t.path)).size} distinct endpoints. Several user types share one endpoint, and the same endpoint then returns the caller's own slice.`));
const toolRows = M.tools.slice().sort((a, b) => (a.user_type + a.name).localeCompare(b.user_type + b.name)).map((t) => [t.name, UT[t.user_type] + (t.bound ? "" : " (not bound)"), t.roles && t.roles.length ? "roles: " + t.roles.join(", ") : (t.module ? "menu " + t.module : ""), t.method + " /api/v1" + t.path]);
children.push(simpleTable(["Tool", "User type", "Gate", "Endpoint"], toolRows, [3800, 1900, 2800, W - 8500], { size: 15, monoCol: 3 }));

// ---------- appendix B ---------------------------------------------------------------------
children.push(H1("Appendix B. Code against the earlier API list"));
const newRows = [];
for (const m of D.modules) for (const g of m.groups) for (const e of g.rows) if (e.new) newRows.push([e.n, e.method + " " + e.path, m.title]);
children.push(H2(`New since the 18 November list (${newRows.length})`));
children.push(simpleTable(["#", "Endpoint", "Module"], newRows, [900, 9800, W - 10700], { size: 15, monoCol: 1 }));
children.push(H2("In the code but not served"));
children.push(P("These route definitions are not mounted by any application, so they are not endpoints and have no card."));
children.push(simpleTable(["File", "Line", "Method", "Path"], (M.orphans || []).map((o) => [o.file, o.line, (o.methods || []).join(","), o.path]), [7000, 900, 1400, W - 9300], { size: 15 }));
children.push(H2("Same URL on two services"));
children.push(P("The Loyalty application defines campaign routes at /api/v1/campaigns that the campaign service also defines. They run on different ports, so both are listed, the Loyalty ones marked [loyalty service]. Health and root paths exist once per application and are listed under System."));

// ---------- appendix C ---------------------------------------------------------------------
children.push(H1("Appendix C. Access findings from reading the code"));
children.push(P("Found while reading the routes and services. They are for the backend owners and have not been tested against a running system. 'Any id works' means the route takes an id and does not check that it belongs to the caller."));
children.push(simpleTable(["Area", "Route or routes", "Finding"], EXTRA.map((x) => [x.area, x.routes, x.finding]), [1700, 5000, W - 6700], { size: 15 }));

// ---------- appendix D ---------------------------------------------------------------------
children.push(H1("Appendix D. Chat tools to fix"));
children.push(P("Nothing here has been changed. These are findings for a decision."));
children.push(H2("1. Menu module ids in the tools against the live menus"));
children.push(P("A tool is offered only if the user's menu grants view on the tool's module. The tools use the module ids from the code seeds. The live menus for the test accounts differ, so many tools would not be offered. Counts are for the test accounts and may reflect their setup, not the production setup."));
children.push(simpleTable(["Account", "Tools for this user type", "Offered", "Hidden by menu", "Module ids the tools use that this menu lacks"],
  (M.menu_effect || []).map((e) => [e.label + " (" + e.role + ")", e.tools_for_type, e.offered, Object.values(e.hidden).reduce((a, b) => a + b, 0), Object.entries(e.hidden).map(([k, v]) => k + " x" + v).join(", ") || "none"]),
  [3600, 1800, 1200, 1500, W - 8100], { size: 16 }));
children.push(H2("2. Tools whose route guard excludes their user type"));
children.push(simpleTable(["Tool", "User type", "Route", "Why"], (M.tool_mismatch || []).map((x) => [x.tool, x.user_type, x.route, x.why]), [3000, 1500, 5200, W - 9700], { size: 16 }));
children.push(H2("3. Not covered"));
children.push(P("The four internal roles (Area Sales Manager, Zonal Manager, Divisional Sales Head, Marketing Head Office) could not be logged in, so their org type, menu and the guards that name them were not checked. No chat tool is written for them."));

const doc = new Document({
  creator: "Endpoint reference build", title: "Agtive DMS: Endpoint Reference",
  styles: {
    default: { document: { run: { font: FONT, size: 20 } } },
    paragraphStyles: [
      { id: "Title", name: "Title", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: FONT, size: 52, bold: true, color: "1F3A56" }, paragraph: { spacing: { before: 0, after: 200 }, keepNext: true } },
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: FONT, size: 32, bold: true, color: "1F3A56" }, paragraph: { spacing: { before: 240, after: 140 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: FONT, size: 24, bold: true, color: "2F4B66" }, paragraph: { spacing: { before: 200, after: 100 }, keepNext: true, outlineLevel: 1 } },
    ],
  },
  numbering: { config: [{ reference: "bul", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 270 } } } }] }] },
  sections: [{
    properties: { page: { size: { width: 12240, height: 15840, orientation: PageOrientation.LANDSCAPE }, margin: { top: MARGIN, bottom: MARGIN, left: MARGIN, right: MARGIN } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ text: "Agtive DMS: Endpoint Reference. UAT snapshot " + M.snapshot + ". Page ", font: FONT, size: 15, color: "666666" }), new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 15, color: "666666" })] })] }) },
    children,
  }],
});
Packer.toBuffer(doc).then((b) => { fs.writeFileSync(OUT, b); console.log("wrote", OUT, (b.length / 1048576).toFixed(1) + " MB"); });
