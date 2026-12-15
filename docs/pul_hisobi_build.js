// Qabul AI — pul hisobi (PowerPoint). Hamma raqamlar shu yerda hisoblanadi.
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(process.env.SKILL + "/scripts/apply_theme.js");

// ---------- Faraz va qiymatlar ----------
const RATE = 12600;            // so'm / $  (TAXMIN)
const PRICE = 250000;          // so'm / shifokor / oy (QAROR)
const VISIT_USD = 0.018;       // 1 qabul AI narxi (TAXMIN, Gemini narxlaridan)
const VISIT_MIN = 11;          // 1 qabul, daqiqa (jamoa o'lchovi)
const DAYS = 24;
const SERVER_USD = 20;         // VPS / oy (TAXMIN)
const ONE_OFF_USD = 5 + 15 + 32; // Chrome Web Store + domen + birinchi o'qitish (GPU)
const NEW_DOCS = [4, 6, 10, 15, 20, 25]; // har oy yangi shifokor (STSENARIY); yangi kelgan 1 oy bepul
const GPU_USD = 2000, GPU_DOCS = 30, GPU_POWER_USD = 30, GPU_MONTHS = 24; // o'z GPU (TAXMIN)

const som = (usd) => Math.round(usd * RATE);
const aiDoc = (v) => som(v * DAYS * VISIT_USD);
const AI20 = aiDoc(20), AI30 = aiDoc(30), SERVER = som(SERVER_USD);
const fmt = (n) => Math.round(n).toLocaleString("ru-RU").replace(/ /g, " ");
const mln = (n) => (n / 1e6).toFixed(Math.abs(n) < 5e4 ? 2 : 1).replace(".", ",");

// 6 oylik prognoz
const months = []; let active = 0, cum = 0, minCum = 0, payback = null;
NEW_DOCS.forEach((n, i) => {
  const paying = active; active += n;
  const rev = paying * PRICE, cost = active * AI20 + SERVER, net = rev - cost;
  cum += net; minCum = Math.min(minCum, cum);
  if (payback === null && cum >= 0 && i > 0) payback = i + 1;
  months.push({ m: i + 1, active, paying, rev, cost, net, cum });
});
const INVEST = -minCum + som(ONE_OFF_USD);
// payback bir martalik xarajat bilan
let cum2 = -som(ONE_OFF_USD), payback2 = null;
months.forEach((r) => { cum2 += r.net; if (payback2 === null && cum2 >= 0) payback2 = r.m; });

// ma'lumot yig'ish (4 shifokor, kuniga 20 qabul)
const PER_DAY_H = 4 * 20 * VISIT_MIN / 60;
const DATA = [10, 50, 100, 753].map((h) => {
  const visits = Math.ceil(h * 60 / VISIT_MIN);
  return { h, visits, days: h / PER_DAY_H, usd: visits * VISIT_USD };
});

// o'z modelimiz
const GPU_RUN = som(GPU_POWER_USD) / GPU_DOCS;
const GPU_AMORT = som(GPU_USD) / GPU_MONTHS / GPU_DOCS;
const OWN_DOC = Math.round(GPU_RUN + GPU_AMORT);
const GPU_SAVE = GPU_DOCS * AI20 - som(GPU_POWER_USD);
const GPU_PAYBACK = som(GPU_USD) / GPU_SAVE;

console.log({ AI20, AI30, SERVER, INVEST, payback, payback2, OWN_DOC, GPU_PAYBACK, months, DATA });

// ---------- Dizayn ----------
const THEME = {
  name: "Qabul AI", headFontFace: "Cambria", bodyFontFace: "Calibri",
  colors: { dk1: "13202B", lt1: "FFFFFF", dk2: "0E3B43", lt2: "EEF6F6",
    accent1: "028090", accent2: "02C39A", accent3: "F2A541", accent4: "E4572E", accent5: "5B6C77", accent6: "9FD8CB",
    hlink: "028090", folHlink: "0E3B43" },
};
const H = THEME.colors;
const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";
pres.title = "Qabul AI — pul hisobi";
pres.author = "ByteForce Team";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;

pres.defineSlideMaster({
  title: "DARK", background: { color: H.dk2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 2.3, w: 11.7, h: 1.4, fontSize: 44, bold: true, color: C.background1, valign: "bottom", align: "left" }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 3.85, w: 11.7, h: 1.2, fontSize: 20, color: H.accent6 ? C.accent6 : C.background1 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT", background: { color: H.lt1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.1, h: 0.85, fontSize: 32, bold: true, color: C.text2, valign: "middle" }, text: "" } },
    { text: { text: "Qabul AI · ByteForce Team", options: { x: 0.6, y: 7.0, w: 6, h: 0.3, fontSize: 10, color: C.accent5 } } },
  ],
  slideNumber: { x: 12.2, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: H.accent5 },
});

const TAGS = { MANBA: C.accent2, TAXMIN: C.accent3, QAROR: C.accent1, STSENARIY: C.accent5 };
function tag(s, label, x, y) {
  s.addText(label, { x, y, w: 0.95, h: 0.26, fontSize: 9, bold: true, color: C.background1, align: "center", valign: "middle",
    shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.05, fill: { color: TAGS[label] }, margin: 0, isTextBox: true, objectName: "tag " + label });
}
function card(s, x, y, w, h, name, fill) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill || C.background2 }, line: { type: "none" }, objectName: name,
    shadow: { type: "outer", color: "13202B", opacity: 0.12, blur: 6, offset: 2, angle: 90 } });
}
const chartText = { catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", dataLabelFontFace: "+mn-lt", legendFontFace: "+mn-lt", titleFontFace: "+mn-lt",
  catAxisLabelColor: "5B6C77", valAxisLabelColor: "5B6C77", dataLabelColor: "13202B", catAxisLabelFontSize: 12, valAxisLabelFontSize: 11, dataLabelFontSize: 12,
  valGridLine: { color: "E1E8EA", size: 0.5 }, catGridLine: { style: "none" } };

// 1. Sarlavha
pres.addSection({ title: "Kirish" });
let s = pres.addSlide({ masterName: "DARK", sectionTitle: "Kirish" });
s.addText("Qabul AI — pul hisobi", { placeholder: "title" });
s.addText("Qancha sarflaymiz, shifokor qancha to'laydi, pul qachon qaytadi", { placeholder: "body" });
s.addText("Belgilar:  MANBA — tashqi manbadan · TAXMIN — bizning hisob, 1-oyda o'lchanadi · QAROR — biz tanlagan · STSENARIY — o'sish farazi",
  { x: 0.8, y: 6.5, w: 11.7, h: 0.4, fontSize: 12, color: C.accent6, isTextBox: true });
s.addNotes("Hamma raqamlar build.js da hisoblangan. Jamoa maoshi va reklama hisobga kiritilmagan.");

// 2. Asosiy raqamlar
pres.addSection({ title: "Raqamlar" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Raqamlar" });
s.addText("Asosiy raqamlar", { placeholder: "title" });
const kpis = [
  ["Shifokor to'laydi", fmt(PRICE), "so'm / oy", "QAROR"],
  ["AI xarajati (1 shifokor)", fmt(AI20), "so'm / oy, kuniga 20 qabul", "TAXMIN"],
  ["Yalpi foyda", Math.round((PRICE - AI20) / PRICE * 100) + " %", fmt(PRICE - AI20) + " so'm / shifokor", "TAXMIN"],
  ["Boshlash uchun kerak", mln(INVEST) + " mln", "so'm, pul " + payback2 + "-oyda qaytadi", "STSENARIY"],
];
kpis.forEach(([l, v, sub, t], i) => {
  const x = 0.6 + i * 3.08;
  card(s, x, 1.6, 2.85, 3.4, "kpi " + (i + 1));
  s.addText(l, { x: x + 0.25, y: 1.85, w: 2.4, h: 0.5, fontSize: 15, bold: true, color: C.text2, margin: 0, isTextBox: true });
  s.addText(v, { x: x + 0.25, y: 2.5, w: 2.4, h: 1.0, fontSize: 40, bold: true, color: C.accent1, fontFace: "Cambria", margin: 0, isTextBox: true, fit: "shrink" });
  s.addText(sub, { x: x + 0.25, y: 3.55, w: 2.4, h: 0.8, fontSize: 14, color: C.accent5, margin: 0, isTextBox: true });
  tag(s, t, x + 0.25, 4.5);
});
s.addText("Kiritilmagan: jamoa maoshi, reklama, soliq. Kurs: 1 $ = " + fmt(RATE) + " so'm (TAXMIN).",
  { x: 0.6, y: 5.45, w: 12, h: 0.4, fontSize: 14, color: C.accent5, isTextBox: true });

// 3. 1 shifokor
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Raqamlar" });
s.addText("1 shifokordan oyiga qancha qoladi", { placeholder: "title" });
s.addChart(pres.charts.BAR, [
  { name: "AI xarajati", labels: ["Kuniga 20 qabul", "Kuniga 30 qabul"], values: [AI20, AI30] },
  { name: "Bizga qoladi", labels: ["Kuniga 20 qabul", "Kuniga 30 qabul"], values: [PRICE - AI20, PRICE - AI30] },
], { x: 0.6, y: 1.4, w: 7.4, h: 5.2, barDir: "bar", barGrouping: "stacked", chartColors: ["F2A541", "028090"],
  showValue: true, dataLabelPosition: "ctr", dataLabelFormatCode: "#,##0", dataLabelColor: "FFFFFF", valAxisLabelFormatCode: "#,##0",
  showLegend: true, legendPos: "b", legendFontSize: 12, ...chartText, dataLabelColor: "FFFFFF", objectName: "chart per doctor" });
card(s, 8.4, 1.6, 4.3, 4.6, "explain card");
s.addText([
  { text: "Shifokor to'laydi: " + fmt(PRICE) + " so'm", options: { bold: true, breakLine: true } },
  { text: "1 qabul = " + VISIT_MIN + " daqiqa ovoz ≈ $" + VISIT_USD + " (" + fmt(som(VISIT_USD)) + " so'm)", options: { breakLine: true } },
  { text: "20 qabul: bizga " + fmt(PRICE - AI20) + " so'm qoladi", options: { breakLine: true } },
  { text: "30 qabul: bizga " + fmt(PRICE - AI30) + " so'm qoladi", options: { breakLine: true } },
  { text: "Jim joylar AI'ga yuborilmaydi — haqiqiy xarajat pastroq bo'lishi mumkin" },
], { x: 8.7, y: 1.85, w: 3.8, h: 3.8, fontSize: 15, color: C.text1, paraSpaceAfter: 10, valign: "top", margin: 0, isTextBox: true });
tag(s, "TAXMIN", 8.7, 5.75);
s.addNotes("Gemini 3.5 Flash-Lite: kirish $0.30, chiqish $2.50 / 1 mln token (ai.google.dev/gemini-api/docs/pricing, deepmind.google). 1 qabul narxi tokenlardan taxmin qilingan.");

// 4. 6 oylik prognoz
pres.addSection({ title: "Prognoz" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Prognoz" });
s.addText("6 oy: tushum va xarajat (mln so'm)", { placeholder: "title" });
const labels = months.map((r) => r.m + "-oy");
s.addChart(pres.charts.BAR, [
  { name: "Tushum", labels, values: months.map((r) => +(r.rev / 1e6).toFixed(2)) },
  { name: "Xarajat (AI + server)", labels, values: months.map((r) => +(r.cost / 1e6).toFixed(2)) },
], { x: 0.6, y: 1.35, w: 7.6, h: 4.6, barDir: "col", barGrouping: "clustered", chartColors: ["028090", "F2A541"], barGapWidthPct: 60,
  showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0", valAxisLabelFormatCode: "0", showLegend: true, legendPos: "b", legendFontSize: 12,
  ...chartText, objectName: "chart forecast" });
const rows = [[{ text: "Oy", options: { bold: true } }, { text: "Shifokor", options: { bold: true } }, { text: "To'laydi", options: { bold: true } }, { text: "Sof, mln", options: { bold: true } }, { text: "Jami, mln", options: { bold: true } }]];
months.forEach((r) => rows.push([r.m + "", r.active + "", r.paying + "", mln(r.net), { text: mln(r.cum), options: { bold: true, color: r.cum < 0 ? H.accent4 : H.accent1 } }]));
s.addTable(rows, { x: 8.5, y: 1.45, w: 4.2, colW: [0.6, 0.95, 0.95, 0.85, 0.85], fontSize: 13, color: C.text1, border: { type: "solid", color: "D5DEE0", pt: 0.75 },
  fill: { color: C.background1 }, rowH: 0.38, align: "center", objectName: "forecast table" });
s.addText("Har oy yangi shifokor: " + NEW_DOCS.join(", ") + ". Yangi kelgan 1 oy bepul.", { x: 8.5, y: 4.3, w: 4.2, h: 0.7, fontSize: 13, color: C.accent5, isTextBox: true });
tag(s, "STSENARIY", 8.5, 5.05);
s.addText("Pul " + payback2 + "-oyda to'liq qaytadi", { x: 0.6, y: 6.15, w: 7.6, h: 0.5, fontSize: 20, bold: true, color: C.accent1, isTextBox: true });

// 5. Qancha pul kerak
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Prognoz" });
s.addText("Boshlash uchun qancha pul kerak", { placeholder: "title" });
card(s, 0.6, 1.6, 4.6, 4.6, "invest big", C.accent1);
s.addText(mln(INVEST) + " mln so'm", { x: 0.85, y: 2.3, w: 4.1, h: 1.2, fontSize: 44, bold: true, color: C.background1, fontFace: "Cambria", margin: 0, isTextBox: true, fit: "shrink" });
s.addText("≈ $" + Math.round(INVEST / RATE) + " · " + payback2 + "-oyda qaytadi", { x: 0.85, y: 3.6, w: 4.1, h: 0.6, fontSize: 20, color: C.background1, margin: 0, isTextBox: true });
s.addText("Jamoa maoshi va reklamasiz", { x: 0.85, y: 4.4, w: 4.1, h: 0.5, fontSize: 16, color: C.accent6, margin: 0, isTextBox: true });
const parts = [
  ["Birinchi oylardagi kamomad", fmt(-minCum) + " so'm", "bepul sinov va AI xarajati"],
  ["Chrome Web Store", fmt(som(5)) + " so'm", "$5, bir marta"],
  ["Domen (HTTPS)", fmt(som(15)) + " so'm", "≈ $15 / yil"],
  ["Birinchi o'qitish (GPU)", fmt(som(32)) + " so'm", "≈ 20 soat × $1,59"],
];
parts.forEach(([a, b, c], i) => {
  const y = 1.6 + i * 1.18;
  card(s, 5.6, y, 7.1, 1.0, "part " + (i + 1));
  s.addText(a, { x: 5.85, y: y + 0.12, w: 4.0, h: 0.4, fontSize: 16, bold: true, color: C.text2, margin: 0, isTextBox: true });
  s.addText(c, { x: 5.85, y: y + 0.52, w: 4.0, h: 0.35, fontSize: 13, color: C.accent5, margin: 0, isTextBox: true });
  s.addText(b, { x: 9.6, y: y + 0.12, w: 2.9, h: 0.76, fontSize: 18, bold: true, color: C.accent1, align: "right", valign: "middle", margin: 0, isTextBox: true });
});
s.addNotes("GPU ijarasi: A100 80GB RunPod $1.19–1.59/soat (hostinger.com, amcompute.com). Kamomad — 6 oylik stsenariyning eng past nuqtasi.");

// 6. Ma'lumot yig'ish
pres.addSection({ title: "O'z modelimiz" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "O'z modelimiz" });
s.addText("Ma'lumot yig'guncha Google'ga qancha ketadi", { placeholder: "title" });
const drows = [[{ text: "Audio", options: { bold: true } }, { text: "Qabullar", options: { bold: true } }, { text: "4 shifokor bilan", options: { bold: true } }, { text: "Gemini sarfi", options: { bold: true } }, { text: "Nima beradi", options: { bold: true } }]];
const what = ["birinchi sinov o'qitish", "ishchi model", "mustahkam model", "mavjud o'zbek modeli hajmi"];
DATA.forEach((d, i) => drows.push([d.h + " soat", fmt(d.visits), d.days < 1 ? "1 kundan kam" : "≈ " + Math.round(d.days) + " kun", "$" + Math.round(d.usd) + " (" + fmt(som(d.usd)) + " so'm)", what[i]]));
s.addTable(drows, { x: 0.6, y: 1.4, w: 12.1, colW: [1.7, 1.7, 2.4, 3.0, 3.3], fontSize: 16, color: C.text1, rowH: 0.55,
  border: { type: "solid", color: "D5DEE0", pt: 0.75 }, fill: { color: C.background1 }, objectName: "data table" });
card(s, 0.6, 4.55, 5.9, 2.0, "fact card");
s.addText([
  { text: "Manbalardan:", options: { bold: true, breakLine: true } },
  { text: "8,5 soat tibbiy nutq → xato 63 % dan 32 % ga", options: { bullet: true, breakLine: true } },
  { text: "o'zbek tilida 753 soatlik ochiq model bor (xato 7–14 %)", options: { bullet: true } },
], { x: 0.85, y: 4.7, w: 5.5, h: 1.75, fontSize: 15, color: C.text1, paraSpaceAfter: 6, valign: "top", margin: 0, isTextBox: true });
card(s, 6.8, 4.55, 5.9, 2.0, "condition card");
s.addText([
  { text: "Shart:", options: { bold: true, breakLine: true } },
  { text: "ovoz faqat shifokor va bemor roziligi bilan", options: { bullet: true, breakLine: true } },
  { text: "har audioning tekshirilgan matni kerak", options: { bullet: true } },
], { x: 7.05, y: 4.7, w: 5.5, h: 1.75, fontSize: 15, color: C.text1, paraSpaceAfter: 6, valign: "top", margin: 0, isTextBox: true });
s.addNotes("Manbalar: Whisper-small tibbiy moslash (researchgate 401022706); Mannon/whisper-medium-uzbek (huggingface). 4 shifokor × 20 qabul × 11 daqiqa = kuniga ≈14,7 soat.");

// 7. O'z modelimiz — foyda
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "O'z modelimiz" });
s.addText("O'z modelimizga o'tsak, foyda qancha oshadi", { placeholder: "title" });
s.addChart(pres.charts.BAR, [{ name: "1 shifokorga xarajat, so'm/oy", labels: ["Gemini (hozir)", "O'z GPU (keyin)"], values: [AI20, OWN_DOC] }],
  { x: 0.6, y: 1.35, w: 6.2, h: 5.0, barDir: "col", chartColors: ["F2A541", "028090"], invertedColors: ["F2A541", "028090"], barGapWidthPct: 70,
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "#,##0", valAxisLabelFormatCode: "#,##0", showLegend: false,
    showTitle: true, title: "1 shifokorga AI xarajati, so'm / oy", titleFontSize: 14, titleColor: "13202B", ...chartText, objectName: "chart own model" });
const mg1 = Math.round((PRICE - AI20) / PRICE * 100), mg2 = Math.round((PRICE - OWN_DOC) / PRICE * 100);
card(s, 7.2, 1.5, 5.5, 2.1, "margin card", C.accent1);
s.addText(mg1 + " %  →  " + mg2 + " %", { x: 7.45, y: 1.65, w: 5.0, h: 1.0, fontSize: 40, bold: true, color: C.background1, fontFace: "Cambria", margin: 0, isTextBox: true });
s.addText("yalpi foyda (1 shifokor)", { x: 7.45, y: 2.7, w: 5.0, h: 0.5, fontSize: 18, color: C.accent6, margin: 0, isTextBox: true });
s.addText([
  { text: "1 GPU (≈ $" + GPU_USD + ") ≈ " + GPU_DOCS + " shifokorga yetadi", options: { bullet: true, breakLine: true } },
  { text: "har GPU oyiga " + mln(GPU_SAVE) + " mln so'm tejaydi", options: { bullet: true, breakLine: true } },
  { text: "GPU puli ≈ " + Math.ceil(GPU_PAYBACK) + " oyda qaytadi", options: { bullet: true, breakLine: true } },
  { text: "GPU ijaraga olinsa ($200–400/oy) — 30 shifokorda foyda yo'q", options: { bullet: true } },
], { x: 7.2, y: 3.85, w: 5.5, h: 2.3, fontSize: 16, color: C.text1, paraSpaceAfter: 8, margin: 0, isTextBox: true });
tag(s, "TAXMIN", 7.2, 6.25);
s.addNotes("O'z GPU: narx $2000, 24 oyga bo'lingan, elektr $30/oy, 30 shifokor — taxmin, o'lchanmagan. Tezlik va sifat birinchi o'qitishdan keyin o'lchanadi.");

// 8. Ma'lumot sotish
pres.addSection({ title: "Ma'lumot" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Ma'lumot" });
s.addText("Ma'lumotni sotsa bo'ladimi", { placeholder: "title" });
card(s, 0.6, 1.5, 5.9, 3.6, "no card", "FBE9E5");
s.addText("Sotib bo'lmaydi", { x: 0.9, y: 1.7, w: 5.3, h: 0.6, fontSize: 24, bold: true, color: C.accent4, margin: 0, isTextBox: true });
s.addText([
  { text: "bemor ovozi — ism aytilmasa ham shaxsni taniydi", options: { bullet: true, breakLine: true } },
  { text: "shikoyat, tashxis, dori — sog'liq ma'lumoti (alohida toifa)", options: { bullet: true, breakLine: true } },
  { text: "qonun: yozma rozilik shart; tibbiy sir himoyalanadi", options: { bullet: true, breakLine: true } },
  { text: "buzilsa — litsenziya va ishonch yo'qoladi", options: { bullet: true } },
], { x: 0.9, y: 2.45, w: 5.3, h: 2.5, fontSize: 16, color: C.text1, paraSpaceAfter: 10, valign: "top", margin: 0, isTextBox: true });
card(s, 6.8, 1.5, 5.9, 3.6, "yes card", "E3F5F1");
s.addText("Sotsa bo'ladi", { x: 7.1, y: 1.7, w: 5.3, h: 0.6, fontSize: 24, bold: true, color: C.accent1, margin: 0, isTextBox: true });
s.addText([
  { text: "o'qitilgan model — boshqa tizimlarga API yoki litsenziya", options: { bullet: true, breakLine: true } },
  { text: "o'zbek tibbiy nutqini tanish xizmati (shifoxonalar, 103, sug'urta)", options: { bullet: true, breakLine: true } },
  { text: "anonim umumlashgan statistika (masalan, mavsumiy kasalliklar) — yurist bilan", options: { bullet: true } },
], { x: 7.1, y: 2.45, w: 5.3, h: 2.5, fontSize: 16, color: C.text1, paraSpaceAfter: 10, valign: "top", margin: 0, isTextBox: true });
tag(s, "MANBA", 0.6, 5.45);
s.addText("«Shaxsga doir ma'lumotlar to'g'risida»gi qonun; «Fuqarolar sog'lig'ini saqlash to'g'risida»gi qonun", { x: 1.65, y: 5.4, w: 11, h: 0.35, fontSize: 12, color: C.accent5, isTextBox: true });
s.addNotes("Manbalar: dlapiperdataprotection.com (UZ), legal500.com, daryo.uz 2026-03-29. 2026 yilgi o'zgarishlar lokalizatsiya ro'yxatini yangiladi — yurist bilan tekshirish kerak.");

// 9. Keyingi qadamlar
pres.addSection({ title: "Xulosa" });
s = pres.addSlide({ masterName: "DARK", sectionTitle: "Xulosa" });
s.addText("Keyingi qadamlar", { placeholder: "title" });
s.addText([
  { text: "4 shifokor bilan 1 oy bepul sinov — haqiqiy xarajatni o'lchash", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "Narxni tasdiqlash (taklif: " + fmt(PRICE) + " so'm / oy)", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "100 soat ma'lumot → birinchi o'z modelimiz", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "Ma'lumot va rozilik bo'yicha yurist bilan gaplashish", options: { bullet: { type: "number" } } },
], { x: 0.8, y: 3.95, w: 11.7, h: 2.8, fontSize: 22, color: C.background1, paraSpaceAfter: 10, valign: "top", isTextBox: true, objectName: "next steps" });

(async () => {
  await pres.writeFile({ fileName: "Qabul_AI_pul_hisobi.pptx" });
  await applyTheme("Qabul_AI_pul_hisobi.pptx", THEME);
  console.log("tayyor");
})();
