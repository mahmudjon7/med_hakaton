// Qabul AI — qisqa taqdimot (3 slayd)
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(process.env.SKILL + "/scripts/apply_theme.js");

const THEME = {
  name: "Qabul AI", headFontFace: "Cambria", bodyFontFace: "Calibri",
  colors: { dk1: "13202B", lt1: "FFFFFF", dk2: "0E3B43", lt2: "EEF6F6",
    accent1: "028090", accent2: "02C39A", accent3: "F2A541", accent4: "E4572E", accent5: "5B6C77", accent6: "9FD8CB",
    hlink: "028090", folHlink: "0E3B43" },
};
const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";
pres.title = "Qabul AI — qisqa";
pres.author = "ByteForce Team";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;

pres.defineSlideMaster({
  title: "DARK", background: { color: THEME.colors.dk2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 2.1, w: 11.7, h: 1.6, fontSize: 42, bold: true, color: C.background1, valign: "bottom", align: "left" }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 3.85, w: 11.7, h: 1.0, fontSize: 20, color: C.accent6 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT", background: { color: THEME.colors.lt1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.1, h: 0.85, fontSize: 32, bold: true, color: C.text2, valign: "middle" }, text: "" } },
    { text: { text: "Qabul AI · ByteForce Team", options: { x: 0.6, y: 7.0, w: 6, h: 0.3, fontSize: 10, color: C.accent5 } } },
  ],
  slideNumber: { x: 12.2, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: THEME.colors.accent5 },
});
function card(s, x, y, w, h, name, fill) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill || C.background2 }, line: { type: "none" }, objectName: name,
    shadow: { type: "outer", color: "13202B", opacity: 0.12, blur: 6, offset: 2, angle: 90 } });
}
const T = (s, text, o) => s.addText(text, Object.assign({ margin: 0, isTextBox: true, color: C.text1, valign: "top" }, o));

// 1. Sarlavha
const sec = "Qabul AI";
pres.addSection({ title: sec });

// 1. Maqsad va yechim
let s = pres.addSlide({ masterName: "CONTENT", sectionTitle: sec });
s.addText("Maqsad va yechim", { placeholder: "title" });
card(s, 0.6, 1.4, 4.3, 5.2, "goal", C.accent1);
T(s, "MAQSAD", { x: 0.9, y: 1.65, w: 3.7, h: 0.4, fontSize: 14, bold: true, color: C.accent6 });
T(s, "Shifokor DMED'ni qo'lda to'ldirmasin", { x: 0.9, y: 2.1, w: 3.7, h: 1.4, fontSize: 26, bold: true, color: C.background1, fontFace: "Cambria" });
T(s, "Qabul suhbatini AI eshitadi va DMED formasini o'zi to'ldiradi. Shifokor faqat tekshiradi va «Saqlash»ni o'zi bosadi. Vaqt bemorga qoladi.",
  { x: 0.9, y: 3.7, w: 3.7, h: 2.6, fontSize: 16, color: C.background1 });
T(s, "BUGUNGI YECHIM", { x: 5.3, y: 1.45, w: 7.4, h: 0.4, fontSize: 14, bold: true, color: C.accent5 });
const sol = [
  ["Chrome kengaytmasi", "DMED ustida ovozdan formani to'ldiradi"],
  ["Windows dasturi", "Chrome'siz kompyuterlar uchun"],
  ["Telefon", "kompyuterdagi QR → telefonga ilova"],
  ["Kalit bilan kirish", "admin paneldan bir martalik kalit"],
  ["Doza himoyasi", "aytilmagan doza qizil; AI o'zidan qo'shmaydi"],
  ["Jimlik kesiladi", "jim joylar AI'ga ketmaydi — tejash"],
];
sol.forEach(([h, t], i) => {
  const col = i % 2, row = Math.floor(i / 2), x = 5.3 + col * 3.75, y = 1.95 + row * 1.6;
  card(s, x, y, 3.55, 1.4, "sol " + (i + 1));
  T(s, h, { x: x + 0.2, y: y + 0.15, w: 3.15, h: 0.45, fontSize: 17, bold: true, color: C.accent1 });
  T(s, t, { x: x + 0.2, y: y + 0.62, w: 3.15, h: 0.7, fontSize: 14, color: C.text1 });
});

// 2. Kim oladi
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: sec });
s.addText("Kim oladi: avval davlat shifoxonalari", { placeholder: "title" });
const stages = [
  ["1-BOSQICH · HOZIR", "Davlat shifoxonalari", ["shifoxona va poliklinika shifokorlari DMED'ni to'ldiradi", "1 oy bepul, keyin shifokor boshiga 250 000 so'm / oy", "to'lovchi — shifoxona, davlat xaridi orqali", "4 ta shifokor sinovga tayyor"], C.accent1, true],
  ["2-BOSQICH · KEYIN", "Xususiy klinikalar", ["o'zi qaror qiladi, o'zi to'laydi", "shartnoma tezroq tuziladi", "jami bozor: 112,4 ming shifokor"], C.background2, false],
  ["3-BOSQICH · MODEL TAYYOR BO'LGACH", "Boshqa sohalar", ["35 ta bank: anketa, kredit arizasi", "sug'urta, davlat xizmatlari, call-markaz", "xodim boshiga oylik obuna"], C.background2, false],
];
stages.forEach(([tag, h, pts, fill, dark], i) => {
  const x = 0.6 + i * 4.1;
  card(s, x, 1.45, 3.85, 4.55, "stage " + (i + 1), fill);
  T(s, tag, { x: x + 0.25, y: 1.7, w: 3.4, h: 0.4, fontSize: 12, bold: true, color: dark ? C.accent6 : C.accent5 });
  T(s, h, { x: x + 0.25, y: 2.15, w: 3.4, h: 0.6, fontSize: 24, bold: true, color: dark ? C.background1 : C.text2, fontFace: "Cambria" });
  T(s, pts.map((p, k) => ({ text: p, options: { bullet: true, breakLine: k < pts.length - 1 } })),
    { x: x + 0.25, y: 2.95, w: 3.4, h: 2.9, fontSize: 15, paraSpaceAfter: 8, color: dark ? C.background1 : C.text1 });
  if (i < 2) s.addText("→", { x: x + 3.82, y: 3.4, w: 0.32, h: 0.6, fontSize: 24, bold: true, color: C.accent1, align: "center", valign: "middle", margin: 0, isTextBox: true });
});
T(s, "Biz ma'lumotni emas, texnologiyani sotamiz: bemor ma'lumoti hech kimga sotilmaydi (qonun: sog'liq ma'lumoti — alohida toifa).",
  { x: 0.6, y: 6.15, w: 12.1, h: 0.45, fontSize: 14, color: C.accent5 });
T(s, "Manba: stat.uz (shifokorlar soni), cbu.uz va uzdaily.uz (banklar soni), dlapiperdataprotection.com (ma'lumot qonuni)", { x: 0.6, y: 6.62, w: 12.1, h: 0.3, fontSize: 11, italic: true, color: C.accent5 });

// 3. Pul
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: sec });
s.addText("Qancha pul kerak va qancha sarflaymiz", { placeholder: "title" });
const kpi = [["1,7 mln so'm", "boshlash uchun (6 oy): AI, server, domen"], ["26 mln so'm", "o'z modelimiz: 1 ta GPU kompyuter"], ["5-oy", "boshlang'ich pul qaytadi"]];
kpi.forEach(([v, l], i) => {
  const x = 0.6 + i * 4.1;
  card(s, x, 1.4, 3.85, 1.75, "kpi " + (i + 1), i === 0 ? C.accent1 : C.background2);
  T(s, v, { x: x + 0.25, y: 1.55, w: 3.4, h: 0.8, fontSize: 32, bold: true, color: i === 0 ? C.background1 : C.accent1, fontFace: "Cambria" });
  T(s, l, { x: x + 0.25, y: 2.4, w: 3.4, h: 0.65, fontSize: 14, color: i === 0 ? C.background1 : C.accent5 });
});
const head = ["", "Gemini (hozir)", "O'z modelimiz (keyin)"].map((t) => ({ text: t, options: { bold: true, fill: { color: "EEF6F6" } } }));
const rows = [head,
  ["1 shifokor to'laydi / oy", "250 000 so'm", "250 000 so'm"],
  ["AI xarajati / 1 shifokor / oy", "≈ 109 000 so'm", "≈ 48 000 so'm"],
  ["Bizda qoladi (yalpi foyda)", { text: "≈ 56 %", options: { bold: true } }, { text: "≈ 81 %", options: { bold: true } }],
  ["10 shifokor: AI sarfi / oy", "≈ 1,1–1,6 mln so'm", "GPU + elektr"],
  ["Ma'lumot yig'ish (100 soat ovoz)", "≈ 7 kun, ≈ 126 000 so'm", "—"],
];
s.addTable(rows, { x: 0.6, y: 3.45, w: 12.1, colW: [4.3, 3.9, 3.9], fontSize: 15, color: C.text1, rowH: 0.45, valign: "middle",
  border: { type: "solid", color: "D5DEE0", pt: 0.75 }, fill: { color: C.background1 }, objectName: "money table" });
T(s, "Raqamlar taxmin (1 qabul ≈ $0.018, kurs 12 600 so'm). Jamoa maoshi, reklama va soliq kirmagan. Sinov oyida o'lchanib, yangilanadi.",
  { x: 0.6, y: 6.25, w: 12.1, h: 0.35, fontSize: 12, color: C.accent5 });
T(s, "Manba: ai.google.dev/pricing (Gemini narxi), hostinger.com va amcompute.com (GPU narxi); qolgani — bizning hisob", { x: 0.6, y: 6.62, w: 12.1, h: 0.3, fontSize: 11, italic: true, color: C.accent5 });

// 4. Shifokor foydasi
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: sec });
s.addText("Shifokorga foyda: DMED vaqti bemorga qaytadi", { placeholder: "title" });
const flow = [["2 soat", "kuniga DMED'ga ketadi"], ["÷ 11 daqiqa", "1 bemorga"], ["+10 bemor", "kuniga qo'shimcha"], ["× 40 000", "so'm — 1 qabul narxi"]];
flow.forEach(([v, l], i) => {
  const x = 0.6 + i * 3.08;
  card(s, x, 1.4, 2.85, 1.5, "flow " + (i + 1), i === 2 ? C.accent1 : C.background2);
  T(s, v, { x: x + 0.2, y: 1.55, w: 2.45, h: 0.7, fontSize: 28, bold: true, color: i === 2 ? C.background1 : C.accent1, fontFace: "Cambria" });
  T(s, l, { x: x + 0.2, y: 2.3, w: 2.45, h: 0.5, fontSize: 14, color: i === 2 ? C.background1 : C.accent5 });
});
const h2 = ["", "1 shifokor", "Klinika (20 shifokor)"].map((t) => ({ text: t, options: { bold: true, fill: { color: "EEF6F6" } } }));
const r2 = [h2,
  ["Qo'shimcha tushum / kun", "400 000 so'm", "8 mln so'm"],
  ["Qo'shimcha tushum / oy (24 kun)", "9,6 mln so'm", "192 mln so'm"],
  ["Bizga obuna / oy", "250 000 so'm", "5 mln so'm"],
  [{ text: "Shifokorda qoladi / oy", options: { bold: true } }, { text: "9,35 mln so'm", options: { bold: true, color: "028090" } }, { text: "187 mln so'm", options: { bold: true, color: "028090" } }],
];
s.addTable(r2, { x: 0.6, y: 3.2, w: 8.1, colW: [3.5, 2.2, 2.4], fontSize: 15, color: C.text1, rowH: 0.47, valign: "middle",
  border: { type: "solid", color: "D5DEE0", pt: 0.75 }, fill: { color: C.background1 }, objectName: "gain table" });
card(s, 9.0, 3.2, 3.7, 2.35, "market");
T(s, [
  { text: "Bozor (stat.uz)", options: { bold: true, breakLine: true } },
  { text: "8 912 ambulatoriya-poliklinika", options: { bullet: true, breakLine: true } },
  { text: "≈ 1 987 shifoxona", options: { bullet: true, breakLine: true } },
  { text: "112,4 ming shifokor", options: { bullet: true, breakLine: true } },
  { text: "o'rtacha ≈ 10 shifokor / muassasa", options: { bullet: true } },
], { x: 9.2, y: 3.35, w: 3.4, h: 2.1, fontSize: 14, paraSpaceAfter: 4 });
T(s, "Obuna qo'shimcha tushumdan 38 baravar kam. Faraz: bo'shagan 2 soatning hammasi bemorga ketadi va bemor oqimi yetarli. AI yozuvini tekshirish ham vaqt oladi — haqiqiy tejashni sinov stendi o'lchaydi.",
  { x: 0.6, y: 5.75, w: 12.1, h: 0.75, fontSize: 13, color: C.accent5 });
T(s, "Manba: stat.uz va siat.stat.uz (Milliy statistika qo'mitasi), daryo.uz; 2 soat, 11 daqiqa, 40 000 so'm — jamoa hisobi, sinovda tekshiriladi", { x: 0.6, y: 6.62, w: 12.1, h: 0.3, fontSize: 11, italic: true, color: C.accent5 });

// 5. Bitta shifoxona hisobi
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: sec });
s.addText("Bitta shifoxona: 10 shifokor, bir yil", { placeholder: "title" });
const inp = [["10", "shifokor"], ["20", "bemor kuniga"], ["40 000", "so'm — 1 qabul"], ["22", "ish kuni oyiga"]];
inp.forEach(([v, l], i) => {
  const x = 0.6 + i * 3.08;
  card(s, x, 1.4, 2.85, 1.35, "input " + (i + 1));
  T(s, v, { x: x + 0.2, y: 1.52, w: 2.45, h: 0.65, fontSize: 28, bold: true, color: C.accent1, fontFace: "Cambria" });
  T(s, l, { x: x + 0.2, y: 2.2, w: 2.45, h: 0.45, fontSize: 14, color: C.accent5 });
});
const h5 = ["", "Kuniga", "Oyiga", "Yiliga"].map((t) => ({ text: t, options: { bold: true, fill: { color: "EEF6F6" } } }));
const r5 = [h5,
  ["1 shifokor", "800 000 so'm", "17,6 mln so'm", "211,2 mln so'm"],
  ["Shifoxona (10 shifokor)", "8 mln so'm", "176 mln so'm", "2,11 mlrd so'm"],
];
s.addTable(r5, { x: 0.6, y: 3.05, w: 12.1, colW: [3.7, 2.8, 2.8, 2.8], fontSize: 16, color: C.text1, rowH: 0.5, valign: "middle",
  border: { type: "solid", color: "D5DEE0", pt: 0.75 }, fill: { color: C.background1 }, objectName: "clinic table" });
card(s, 0.6, 4.75, 12.1, 1.35, "share", C.accent1);
T(s, "Qabul AI obunasi (bitta shifoxonadan)", { x: 0.9, y: 4.9, w: 4.6, h: 1.0, fontSize: 18, bold: true, color: C.background1, valign: "middle" });
[["30 mln so'm", "yiliga"], ["2,5 mln so'm", "oyiga"], ["250 000 so'm", "1 shifokordan / oy"]].forEach(([v, l], i) => {
  const x = 5.6 + i * 2.35;
  T(s, v, { x, y: 4.9, w: 2.3, h: 0.6, fontSize: 22, bold: true, color: C.background1, fontFace: "Cambria" });
  T(s, l, { x, y: 5.5, w: 2.3, h: 0.4, fontSize: 13, color: C.accent6 });
});
T(s, "Shifoxona tushumi: 20 bemor × 40 000 so'm × 22 kun × 12 oy. Obuna: 10 shifokor × 250 000 so'm × 12 oy — tushumning ≈ 1,4 % i. Raqamlar faraz, sinov oyida tekshiriladi.",
  { x: 0.6, y: 6.25, w: 12.1, h: 0.35, fontSize: 12, color: C.accent5 });
T(s, "Manba: jamoa hisobi; shifoxonadagi o'rtacha shifokor soni — stat.uz (≈ 10 shifokor / muassasa)", { x: 0.6, y: 6.62, w: 12.1, h: 0.3, fontSize: 11, italic: true, color: C.accent5 });

(async () => {
  await pres.writeFile({ fileName: "Qabul_AI_qisqa.pptx" });
  await applyTheme("Qabul_AI_qisqa.pptx", THEME);
  console.log("tayyor");
})();
