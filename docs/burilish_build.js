// Qabul AI — Burilish (pivot) taqdimoti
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
pres.title = "Qabul AI — Burilish";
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
    { text: { text: "Qabul AI · ByteForce Team · Burilish", options: { x: 0.6, y: 7.0, w: 6, h: 0.3, fontSize: 10, color: C.accent5 } } },
  ],
  slideNumber: { x: 12.2, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: THEME.colors.accent5 },
});
function card(s, x, y, w, h, name, fill) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill || C.background2 }, line: { type: "none" }, objectName: name,
    shadow: { type: "outer", color: "13202B", opacity: 0.12, blur: 6, offset: 2, angle: 90 } });
}
const T = (s, text, o) => s.addText(text, Object.assign({ margin: 0, isTextBox: true, color: C.text1, valign: "top" }, o));

// 1. Sarlavha
pres.addSection({ title: "Burilish" });
let s = pres.addSlide({ masterName: "DARK", sectionTitle: "Burilish" });
s.addText("Burilish: Telegram botdan DMED uchun Chrome kengaytmasiga", { placeholder: "title" });
s.addText("Qaysi burilishlar bo'ldi, nimani sinadik, natija", { placeholder: "body" });

// 2. Oldin -> keyin
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Burilish" });
s.addText("Oldin va keyin", { placeholder: "title" });
card(s, 0.6, 1.5, 5.7, 4.9, "before");
T(s, "OLDIN · 27–29 noyabr", { x: 0.9, y: 1.75, w: 5.1, h: 0.4, fontSize: 14, bold: true, color: C.accent5 });
T(s, "AI-registratura", { x: 0.9, y: 2.2, w: 5.1, h: 0.6, fontSize: 28, bold: true, color: C.text2, fontFace: "Cambria" });
T(s, [
  { text: "Telegram bot va veb-chat bemorni qabulga yozadi", options: { bullet: true, breakLine: true } },
  { text: "bo'sh vaqtni topadi, tasdiqsiz band qilmaydi", options: { bullet: true, breakLine: true } },
  { text: "klinika paneli: shifokorlar jadvali, qabullar", options: { bullet: true, breakLine: true } },
  { text: "foydalanuvchi — bemor", options: { bullet: true } },
], { x: 0.9, y: 3.0, w: 5.1, h: 3.2, fontSize: 16, paraSpaceAfter: 10 });
s.addText("→", { x: 6.3, y: 3.5, w: 0.7, h: 0.8, fontSize: 40, bold: true, color: C.accent1, align: "center", valign: "middle", margin: 0, isTextBox: true });
card(s, 7.0, 1.5, 5.7, 4.9, "after", C.accent1);
T(s, "KEYIN · 30 noyabrdan", { x: 7.3, y: 1.75, w: 5.1, h: 0.4, fontSize: 14, bold: true, color: C.accent6 });
T(s, "Chrome kengaytmasi", { x: 7.3, y: 2.2, w: 5.1, h: 0.6, fontSize: 28, bold: true, color: C.background1, fontFace: "Cambria" });
T(s, [
  { text: "DMED sahifasi ustida ishlaydi", options: { bullet: true, breakLine: true } },
  { text: "qabul suhbatini eshitib, formani o'zi to'ldiradi", options: { bullet: true, breakLine: true } },
  { text: "shifokor tekshiradi, «Saqlash»ni o'zi bosadi", options: { bullet: true, breakLine: true } },
  { text: "foydalanuvchi — shifokor; zaxira: Windows dasturi, telefon", options: { bullet: true } },
], { x: 7.3, y: 3.0, w: 5.1, h: 3.2, fontSize: 16, paraSpaceAfter: 10, color: C.background1 });

// 3. Yo'l
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Burilish" });
s.addText("Qanday yo'l bosdik", { placeholder: "title" });
const steps = [
  ["27.11", "AI-registratura", "bot, veb-chat, klinika paneli"],
  ["30.11", "1-burilish", "bemordan shifokorga: suhbatdan tibbiy yozuv"],
  ["12.12", "2-burilish", "DMED ustida: Chrome kengaytmasi va Windows dasturi"],
  ["14.12", "Hammasi bitta tizimda", "kalit bilan kirish, QR → telefon, 103 ilovasi, AI hisobot"],
  ["15.12", "Sinov va biznes", "sinov stendi, hakamlar test-kartasi, biznes panel"],
];
s.addShape(pres.shapes.LINE, { x: 1.0, y: 2.55, w: 11.3, h: 0, line: { color: "9FD8CB", width: 3 }, objectName: "timeline line" });
steps.forEach(([d, h, t], i) => {
  const x = 0.6 + i * 2.45;
  s.addShape(pres.shapes.OVAL, { x: x + 0.85, y: 2.3, w: 0.5, h: 0.5, fill: { color: i === 1 ? C.accent4 : C.accent1 }, line: { color: "FFFFFF", width: 2 }, objectName: "dot " + d });
  T(s, d, { x, y: 1.6, w: 2.2, h: 0.5, fontSize: 18, bold: true, color: C.accent1, align: "center" });
  card(s, x, 3.15, 2.2, 2.9, "step " + d);
  T(s, h, { x: x + 0.15, y: 3.35, w: 1.9, h: 0.9, fontSize: 17, bold: true, color: C.text2 });
  T(s, t, { x: x + 0.15, y: 4.3, w: 1.9, h: 1.6, fontSize: 14, color: C.accent5 });
});

// 3b. Barcha burilishlar
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Burilish" });
s.addText("Burilishlar: oldin → hozir", { placeholder: "title" });
const pivots = [
  ["Kim uchun", "bemor (qabulga yozilish)", "shifokor (DMED'ni to'ldirish)"],
  ["Qayerda ishlaydi", "Telegram bot, veb-chat", "Chrome kengaytmasi DMED ustida; Windows dasturi"],
  ["Ishning o'zi", "bo'sh vaqtni topib band qilish", "suhbatni eshitib formani to'ldirish"],
  ["Kirish", "login va parol", "admin paneldan bir martalik kalit"],
  ["Telefon", "yo'q", "kompyuterdagi QR → telefonga ilova"],
  ["Tizim", "har klinikaga alohida", "bitta markaziy backend, oylik obuna"],
  ["AI", "faqat Gemini", "Gemini hozir → o'z modelimiz keyin"],
];
const prow = [[
  { text: "", options: { fill: { color: "EEF6F6" } } },
  { text: "Oldin", options: { bold: true, fill: { color: "EEF6F6" }, color: "5B6C77" } },
  { text: "Hozir", options: { bold: true, fill: { color: "028090" }, color: "FFFFFF" } },
]];
pivots.forEach(([a, b, c]) => prow.push([{ text: a, options: { bold: true, color: "0E3B43" } }, { text: b, options: { color: "5B6C77" } }, { text: c, options: { bold: true, color: "13202B" } }]));
s.addTable(prow, { x: 0.6, y: 1.4, w: 12.1, colW: [2.6, 4.2, 5.3], fontSize: 16, rowH: 0.62, valign: "middle",
  border: { type: "solid", color: "D5DEE0", pt: 0.75 }, fill: { color: "FFFFFF" }, objectName: "pivots table" });

// 4. Gipoteza va sinov
pres.addSection({ title: "Sinov" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Sinov" });
s.addText("Gipoteza va uni qanday sinaymiz", { placeholder: "title" });
card(s, 0.6, 1.5, 12.1, 1.5, "hypothesis", C.accent1);
T(s, "Gipoteza", { x: 0.9, y: 1.65, w: 11.5, h: 0.4, fontSize: 14, bold: true, color: C.accent6 });
T(s, "Shifokor AI yozgan kartani tekshirishga qo'lda to'ldirishdan kamroq vaqt sarflaydi va dozalarda birorta xato bo'lmaydi",
  { x: 0.9, y: 2.05, w: 11.5, h: 0.85, fontSize: 20, bold: true, color: C.background1 });
const how = [
  ["1", "5 ta qabul", "shifokor-mentor ssenariysi bo'yicha"],
  ["2", "A — qo'lda", "shifokor DMED formasini o'zi to'ldiradi"],
  ["3", "B — AI bilan", "AI to'ldiradi, shifokor tekshiradi"],
  ["4", "Stend o'lchaydi", "vaqt, tejash foizi, doza xatolari"],
];
how.forEach(([n, h, t], i) => {
  const x = 0.6 + i * 3.08;
  card(s, x, 3.35, 2.85, 2.6, "how " + n);
  s.addShape(pres.shapes.OVAL, { x: x + 0.25, y: 3.6, w: 0.6, h: 0.6, fill: { color: C.accent1 }, line: { type: "none" }, objectName: "num " + n });
  s.addText(n, { x: x + 0.25, y: 3.6, w: 0.6, h: 0.6, fontSize: 20, bold: true, color: C.background1, align: "center", valign: "middle", margin: 0, isTextBox: true });
  T(s, h, { x: x + 0.25, y: 4.35, w: 2.4, h: 0.5, fontSize: 18, bold: true, color: C.text2 });
  T(s, t, { x: x + 0.25, y: 4.85, w: 2.4, h: 1.0, fontSize: 14, color: C.accent5 });
});
T(s, "Mezon: B vaqti A dan kam va doza xatolari = 0. AI ishlash vaqti shifokor vaqtiga qo'shilmaydi, alohida ko'rsatiladi.",
  { x: 0.6, y: 6.2, w: 12.1, h: 0.5, fontSize: 14, color: C.accent5 });

// 5. Natija (to'ldiriladi)
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Sinov" });
s.addText("Natija", { placeholder: "title" });
const head = ["Qabul", "A — qo'lda, s", "B — AI bilan, s", "Tejaldi, %", "Doza xatolari"].map((t) => ({ text: t, options: { bold: true, fill: { color: "EEF6F6" } } }));
const rows = [head];
for (let i = 1; i <= 5; i++) rows.push([i + "", "___", "___", "___", "___"]);
rows.push([{ text: "O'rtacha", options: { bold: true } }, "___", "___", { text: "___", options: { bold: true } }, { text: "___", options: { bold: true } }]);
s.addTable(rows, { x: 0.6, y: 1.45, w: 7.6, colW: [1.3, 1.6, 1.7, 1.4, 1.6], fontSize: 16, color: C.text1, rowH: 0.52, align: "center",
  border: { type: "solid", color: "D5DEE0", pt: 0.75 }, fill: { color: C.background1 }, objectName: "result table" });
card(s, 8.6, 1.45, 4.1, 2.2, "verdict", C.accent1);
T(s, "Gipoteza", { x: 8.9, y: 1.65, w: 3.5, h: 0.4, fontSize: 14, bold: true, color: C.accent6 });
T(s, "tasdiqlandi / rad etildi", { x: 8.9, y: 2.1, w: 3.5, h: 1.2, fontSize: 24, bold: true, color: C.background1, fontFace: "Cambria" });
card(s, 8.6, 3.95, 4.1, 2.25, "how fill");
T(s, [
  { text: "Qanday to'ldiriladi", options: { bold: true, breakLine: true } },
  { text: "panel → «Sinov stendi» → «CSV»", options: { bullet: true, breakLine: true } },
  { text: "raqamlarni jadvalga ko'chiring", options: { bullet: true, breakLine: true } },
  { text: "faqat haqiqiy o'lchov", options: { bullet: true } },
], { x: 8.9, y: 4.15, w: 3.6, h: 1.9, fontSize: 15, paraSpaceAfter: 6 });
s.addNotes("Bu slayd sinovdan keyin to'ldiriladi. Raqamlar sinov stendidan (CSV) olinadi; o'ylab topilgan raqam qo'yilmaydi.");

// 6. Nima o'zgardi
pres.addSection({ title: "O'zgarishlar" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "O'zgarishlar" });
s.addText("Burilishdan keyin nima qildik", { placeholder: "title" });
const items = [
  ["DMED'ga yozish", "Chrome kengaytmasi; Chrome'siz kompyuterga Windows dasturi"],
  ["Kalit bilan kirish", "admin paneldan bir martalik kalit — parol kerak emas"],
  ["Telefon", "kompyuterdagi QR → telefonga ilova, shifokor o'zi kiradi"],
  ["103 ilovasi", "brigada ovoz yozadi, AI chaqiruv kartasini to'ldiradi"],
  ["AI kunlik hisobot", "raqamlar bazadan, AI faqat gapirib beradi"],
  ["Doza xavfsizligi", "suhbatda yo'q raqam qizil; «odatiy doza» qo'yilmaydi"],
  ["Tejash", "jim joylar AI'ga ketmaydi; 1,5 daqiqa jimlikda to'xtaydi"],
  ["Bitta markaziy tizim", "hamma bitta backendda; biznes panel xarajatni o'lchaydi"],
];
items.forEach(([h, t], i) => {
  const col = i % 4, row = Math.floor(i / 4);
  const x = 0.6 + col * 3.08, y = 1.5 + row * 2.6;
  card(s, x, y, 2.85, 2.35, "item " + (i + 1));
  T(s, h, { x: x + 0.22, y: y + 0.2, w: 2.45, h: 0.5, fontSize: 17, bold: true, color: C.accent1 });
  T(s, t, { x: x + 0.22, y: y + 0.75, w: 2.45, h: 1.45, fontSize: 14, color: C.text1 });
});

// 7. Bozordan isbot
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "O'zgarishlar" });
s.addText("Shifokorlar nima dedi va pul tomoni", { placeholder: "title" });
card(s, 0.6, 1.5, 5.9, 4.8, "interviews", C.accent1);
T(s, "4", { x: 0.9, y: 1.8, w: 5.3, h: 1.4, fontSize: 80, bold: true, color: C.background1, fontFace: "Cambria" });
T(s, "shifokor bilan suhbat", { x: 0.9, y: 3.3, w: 5.3, h: 0.5, fontSize: 22, bold: true, color: C.background1 });
T(s, "sinovga ham, oylik to'lovga ham tayyor", { x: 0.9, y: 3.9, w: 5.3, h: 0.5, fontSize: 18, color: C.accent6 });
T(s, "Asosiy gap: ___", { x: 0.9, y: 4.8, w: 5.3, h: 1.2, fontSize: 16, color: C.background1 });
const money = [["250 000 so'm", "shifokor to'laydi, oyiga"], ["56 %", "yalpi foyda (taxmin)"], ["5-oy", "boshlang'ich pul qaytadi (stsenariy)"]];
money.forEach(([v, l], i) => {
  const y = 1.5 + i * 1.65;
  card(s, 6.8, y, 5.9, 1.45, "money " + (i + 1));
  T(s, v, { x: 7.1, y: y + 0.2, w: 3.0, h: 1.0, fontSize: 30, bold: true, color: C.accent1, fontFace: "Cambria", valign: "middle" });
  T(s, l, { x: 10.0, y: y + 0.2, w: 2.5, h: 1.0, fontSize: 15, color: C.accent5, valign: "middle" });
});
s.addNotes("«Asosiy gap» — suhbatlardan eng muhim fikrni o'zingiz yozing. Pul raqamlari «Qabul AI — pul hisobi» taqdimotidan.");

(async () => {
  await pres.writeFile({ fileName: "Qabul_AI_burilish.pptx" });
  await applyTheme("Qabul_AI_burilish.pptx", THEME);
  console.log("tayyor");
})();
