// Master solution documentation renderer for "The Best-Fit Line".
// Content is produced by collect_master.py (TMDL parse, manifests, notebook outputs, screenshots) into master_content.json.
// Run:  python collect_master.py  &&  node build_master.js  ->  ..\BestFitLine_Solution_Documentation.docx
// Then: powershell -File finalize_word.ps1  (updates TOC / lists / fields in Word); export the PDF manually in Word
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, ShadingType, ImageRun,
  AlignmentType, HeadingLevel, LevelFormat, PageBreak, Header, Footer, PageNumber, BorderStyle,
  TableOfContents, VerticalAlign, SequentialIdentifier,
} = require("docx");

// Optional arguments: <content.json> <output name without extension> (defaults: master documentation)
const CONTENT = process.argv[2] || "master_content.json";
const OUT_NAME = process.argv[3] || "BestFitLine_Solution_Documentation";
const C = JSON.parse(fs.readFileSync(path.join(__dirname, CONTENT), "utf8"));

const RED = "E60000", DARK = "333333", GREY = "4A4D4E", MID = "7E7E7E", LIGHT = "F2F2F2", TEAL = "007C92", WHITE = "FFFFFF";
const FONT = "Arial", MONO = "Consolas";
const PAGE_W = 11906, PAGE_H = 16838, MARGIN = 1134, CONTENT_W = PAGE_W - 2 * MARGIN;

const run = (t, o = {}) => new TextRun({ text: t, font: FONT, ...o });
function rich(text, o = {}) {
  const parts = String(text).split(/(\*\*[^*]+\*\*)/g).filter(Boolean);
  return parts.map(s => s.startsWith("**") ? run(s.slice(2, -2), { bold: true, ...o }) : run(s, o));
}
const P = (text, o = {}) => new Paragraph({ children: rich(text, o), spacing: { after: 120, line: 276 } });

function captionPara(label, text, before = 60, after = 200, keepNext = false) {
  return new Paragraph({
    style: "Caption", keepNext,
    children: [run(`${label} `, { bold: true, color: GREY, size: 17 }),
      new TextRun({ children: [new SequentialIdentifier(label)], font: FONT, bold: true, color: GREY, size: 17 }),
      run(`: ${text}`, { color: GREY, size: 17 })],
    spacing: { before, after },
  });
}

function table(b) {
  const weights = b.weights || b.headers.map(() => 1);
  const total = weights.reduce((a, x) => a + x, 0);
  const widths = weights.map(w => Math.floor(CONTENT_W * w / total));
  widths[widths.length - 1] += CONTENT_W - widths.reduce((a, x) => a + x, 0);
  const border = { style: BorderStyle.SINGLE, size: 4, color: "D0D0D0" };
  const borders = { top: border, bottom: border, left: border, right: border };
  const sz = b.size || 16;
  const mono = new Set(b.mono_cols || []);
  const cell = (t, i, hdr, ri) => new TableCell({
    width: { size: widths[i], type: WidthType.DXA }, borders, verticalAlign: VerticalAlign.TOP,
    shading: { type: ShadingType.CLEAR, color: "auto", fill: hdr ? (b.hdr || RED) : (b.no_header && i === 0 ? LIGHT : (ri % 2 ? "FAFAFA" : WHITE)) },
    margins: { top: 40, bottom: 40, left: 70, right: 70 },
    children: String(t ?? "").split("\n").map(line => new Paragraph({
      children: (!hdr && mono.has(i)) ? [new TextRun({ text: line, font: MONO, size: sz - 2, color: DARK })]
        : rich(line, { size: sz, color: hdr ? WHITE : DARK, bold: (hdr || (b.no_header && i === 0)) || undefined }),
      spacing: { after: 0 },
    })),
  });
  return new Table({
    width: { size: CONTENT_W, type: WidthType.DXA }, columnWidths: widths,
    rows: [...(b.no_header ? [] : [new TableRow({ tableHeader: true, cantSplit: true, children: b.headers.map((h, i) => cell(h, i, true, 0)) })]),
      ...b.rows.map((r, ri) => new TableRow({ cantSplit: !b.allow_split, children: r.map((c, i) => cell(c, i, false, ri)) }))],
  });
}

function callout(b) {
  const color = b.color === "red" ? RED : TEAL;
  return new Table({
    width: { size: CONTENT_W, type: WidthType.DXA }, columnWidths: [CONTENT_W],
    rows: [new TableRow({ children: [new TableCell({
      width: { size: CONTENT_W, type: WidthType.DXA },
      shading: { type: ShadingType.CLEAR, fill: LIGHT, color: "auto" },
      borders: { left: { style: BorderStyle.SINGLE, size: 24, color }, top: { style: BorderStyle.NONE, size: 0, color: WHITE },
        bottom: { style: BorderStyle.NONE, size: 0, color: WHITE }, right: { style: BorderStyle.NONE, size: 0, color: WHITE } },
      margins: { top: 120, bottom: 120, left: 200, right: 200 },
      children: [new Paragraph({ children: [run(b.title, { bold: true, color, size: 20 })], spacing: { after: 60 } }),
        ...b.lines.map(t => new Paragraph({ children: rich(t, { size: 19, color: DARK }), spacing: { after: 60 } }))],
    })] })],
  });
}

function image(b) {
  const data = fs.readFileSync(path.join(__dirname, b.path));
  const maxW = Math.round((CONTENT_W / 1440) * 96 * (b.scale || 1));
  let w = Math.min(maxW, b.w), h = Math.round(b.h * w / b.w);
  if (b.max_h && h > b.max_h) { w = Math.round(w * b.max_h / h); h = b.max_h; }
  return [
    new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 80, after: 0 },
      children: [new ImageRun({ type: "png", data, transformation: { width: w, height: h },
        altText: { title: b.caption, description: b.caption, name: path.basename(b.path) } })] }),
    captionPara("Figure", b.caption, 40, 200),
  ];
}

function render(blocks) {
  const out = [];
  for (const b of blocks) {
    switch (b.t) {
      case "h1": out.push(new Paragraph({ heading: HeadingLevel.HEADING_1, children: [run(b.text)], pageBreakBefore: b.break !== false })); break;
      case "h2": out.push(new Paragraph({ heading: HeadingLevel.HEADING_2, children: [run(b.text)], pageBreakBefore: !!b.break })); break;
      case "h3": out.push(new Paragraph({ heading: HeadingLevel.HEADING_3, children: [run(b.text)] })); break;
      case "p": out.push(P(b.text, b.small ? { size: 17 } : {})); break;
      case "bullets": b.items.forEach(t => out.push(new Paragraph({ numbering: { reference: "bullets", level: 0 }, children: rich(t), spacing: { after: 60, line: 264 } }))); break;
      case "numbers": b.items.forEach(t => out.push(new Paragraph({ numbering: { reference: b.ref || "numbers", level: 0 }, children: rich(t), spacing: { after: 60, line: 264 } }))); break;
      case "table":
        if (b.caption) out.push(captionPara("Table", b.caption, 160, 60, true));
        out.push(table(b));
        out.push(new Paragraph({ children: [run("")], spacing: { after: 120 } }));
        break;
      case "img": out.push(...image(b)); break;
      case "callout": out.push(callout(b), new Paragraph({ children: [run("")], spacing: { after: 100 } })); break;
      case "code":
        b.text.split("\n").forEach((line, i, arr) => out.push(new Paragraph({
          children: [new TextRun({ text: line.replace(/\t/g, "    ") || " ", font: MONO, size: 15, color: DARK })],
          shading: { type: ShadingType.CLEAR, fill: "F7F7F7", color: "auto" }, keepLines: true,
          spacing: { after: i === arr.length - 1 ? 120 : 0, line: 240 },
        })));
        break;
      case "pagebreak": out.push(new Paragraph({ children: [new PageBreak()] })); break;
      default: throw new Error("Unknown block " + b.t);
    }
  }
  return out;
}

const M = C.meta;
const cover = [
  new Paragraph({ children: [run("")], spacing: { before: 1600 } }),
  new Paragraph({ children: [run(M.kicker || "SOLUTION DOCUMENTATION", { color: RED, bold: true, size: 22 })], spacing: { after: 200 } }),
  new Paragraph({ children: [run("The Best-Fit Line", { bold: true, size: 64, color: DARK })], spacing: { after: 80 } }),
  new Paragraph({ children: [run("Linear Regression Models as a Decision Tool", { size: 36, color: GREY })], spacing: { after: 400 },
    border: { bottom: { style: BorderStyle.SINGLE, size: 24, color: RED, space: 12 } } }),
  new Paragraph({ children: [run(M.subtitle || "Architecture, data model, report, analytics, recommendations and operations", { size: 22, color: GREY })], spacing: { after: 600 } }),
  table({ headers: ["Item", "Detail"], rows: M.cover_rows, weights: [1, 3], hdr: GREY, size: 18 }),
];
const front = [
  new Paragraph({ pageBreakBefore: true, children: [run("Contents", { bold: true, size: 32, color: DARK })], spacing: { after: 200 } }),
  new TableOfContents("Contents", { hyperlink: true, headingStyleRange: "1-2" }),
  new Paragraph({ pageBreakBefore: true, children: [run("List of Figures", { bold: true, size: 32, color: DARK })], spacing: { after: 200 } }),
  new TableOfContents("Figures", { hyperlink: true, captionLabelIncludingNumbers: "Figure" }),
  new Paragraph({ pageBreakBefore: true, children: [run("List of Tables", { bold: true, size: 32, color: DARK })], spacing: { after: 200 } }),
  new TableOfContents("Tables", { hyperlink: true, captionLabelIncludingNumbers: "Table" }),
];

const doc = new Document({
  creator: "Analytics", title: `The Best-Fit Line — ${M.header || "Solution Documentation"}`, description: M.header || "Master solution documentation",
  features: { updateFields: true },
  styles: {
    default: { document: { run: { font: FONT, size: 20, color: DARK } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 32, bold: true, font: FONT, color: RED }, paragraph: { spacing: { before: 240, after: 160 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 26, bold: true, font: FONT, color: DARK }, paragraph: { spacing: { before: 240, after: 100 }, keepNext: true, outlineLevel: 1 } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 22, bold: true, font: FONT, color: TEAL }, paragraph: { spacing: { before: 180, after: 80 }, keepNext: true, outlineLevel: 2 } },
      { id: "Caption", name: "Caption", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 17, font: FONT, color: GREY }, paragraph: { spacing: { before: 60, after: 160 } } },
    ],
  },
  numbering: { config: [
    { reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 500, hanging: 260 } } } }] },
    { reference: "numbers", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 500, hanging: 300 } } } }] },
  ] },
  sections: [{
    properties: { page: { size: { width: PAGE_W, height: PAGE_H }, margin: { top: MARGIN, bottom: MARGIN, left: MARGIN, right: MARGIN } } },
    headers: { default: new Header({ children: [new Paragraph({ border: { bottom: { style: BorderStyle.SINGLE, size: 6, color: RED, space: 4 } },
      children: [run(`The Best-Fit Line  |  ${M.header || "Solution Documentation"}  `, { size: 16, color: GREY }), run(`v${M.version}`, { size: 16, color: RED, bold: true })] })] }) },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.RIGHT,
      children: [run(`${M.date}  |  Page `, { size: 16, color: GREY }), new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 16, color: GREY })] })] }) },
    children: [...cover, ...front, ...render(C.blocks)],
  }],
});

const out = path.join(__dirname, "..", `${OUT_NAME}.docx`);
Packer.toBuffer(doc).then(buf => { fs.writeFileSync(out, buf); console.log("Wrote", out, buf.length, "bytes"); });
