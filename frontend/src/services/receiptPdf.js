import { money, quantity } from "./business";
import { receiptDate } from "./receipts";

const font = '"Receipt Devanagari", Arial, sans-serif';
const width = 595;
const height = 842;
const margin = 44;
const lineHeight = 24;

function wrap(context, value) {
  const segments = new Intl.Segmenter("ne", { granularity: "grapheme" });
  const lines = [];
  let line = "";
  for (const { segment } of segments.segment(value.replace(/\s+/g, " ").trim())) {
    if (line && context.measureText(line + segment).width > width - margin * 2) {
      const breakAt = line.lastIndexOf(" ");
      if (breakAt > 0) {
        lines.push(line.slice(0, breakAt));
        line = line.slice(breakAt + 1);
      } else {
        lines.push(line);
        line = "";
      }
    }
    line += line || segment !== " " ? segment : "";
  }
  return [...lines, line.trimEnd()];
}

export async function downloadReceipt(receipt) {
  const [{ jsPDF }] = await Promise.all([
    import("jspdf"),
    document.fonts.load('16px "Receipt Devanagari"', "नेपाली"),
  ]);
  const pdf = new jsPDF({ unit: "pt", format: [width, height], compress: true });
  const canvas = document.createElement("canvas");
  canvas.width = width * 2;
  canvas.height = height * 2;
  const context = canvas.getContext("2d", { alpha: false });
  if (!context) throw new Error("Could not prepare the PDF page.");
  context.scale(2, 2);
  context.textBaseline = "alphabetic";
  let y = 0;

  function line(text, style = "400 15px") {
    context.font = `${style} ${font}`;
    context.fillText(text, margin, y);
    y += lineHeight;
  }

  function startPage() {
    context.fillStyle = "#fff";
    context.fillRect(0, 0, width, height);
    context.fillStyle = "#111";
    y = margin;
    context.font = `700 20px ${font}`;
    for (const part of wrap(context, receipt.shop_name)) line(part, "700 20px");
    line(`Receipt #${receipt.id}`, "700 16px");
    line(`${receiptDate(receipt.sold_at)} NPT`, "400 13px");
    y += 16;
  }

  function addPageImage() {
    // Canvas uses the browser's Devanagari shaping and the locally hosted font.
    pdf.addImage(canvas, "PNG", 0, 0, width, height, undefined, "FAST");
  }

  function reserve(lines) {
    if (y + lines * lineHeight <= height - margin) return;
    addPageImage();
    pdf.addPage([width, height]);
    startPage();
  }

  startPage();
  for (const item of receipt.items) {
    context.font = `400 15px ${font}`;
    const name = wrap(context, item.name);
    reserve(name.length + 2);
    for (const part of name) line(part);
    line(`${quantity(item.quantity)} × ${money(item.unit_price)}     ${money(item.total)}`, "400 13px");
    y += 8;
  }

  reserve(2);
  y += 12;
  line(`Total  ${money(receipt.total)}`, "700 17px");
  addPageImage();
  pdf.save(`receipt-${receipt.id}.pdf`);
}
