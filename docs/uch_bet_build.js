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
const hd = (a) => a.map((t) => ({ text: t, options: { bold: true, fill: { color: "EEF6F6" } } }));
const SRC = (s, t) => T(s, t, { x: 0.6, y: 6.62, w: 12.1, h: 0.3, fontSize: 11, italic: true, color: C.accent5 });
const G = (t) => ({ text: t, options: { bold: true, color: "028090" } });

// 1. Hozirgi holat
let s = pres.addSlide({ masterName: "CONTENT", sectionTitle: sec });
s.addText("Loyihamiz hozir shu holatda", { placeholder: "title" });
s.addImage({ path: "sinov/ekran.png", x: 0.6, y: 1.3, w: 7.7, h: 7.7 * 432 / 1000, altText: "Sun'iy ovoz sinovi natijasi: so'z xatosi 6,2 va 6,6 foiz, doza xatosi 0 / 14", objectName: "sinov skrinshoti" });
card(s, 8.6, 1.35, 4.1, 1.5, "interviews", C.accent1);
T(s, "4 ta suhbat", { x: 8.85, y: 1.43, w: 3.6, h: 0.5, fontSize: 24, bold: true, color: C.background1, fontFace: "Cambria" });
T(s, "Shifokorlar bunday dastur kerakligini aytdi. Endi boshqalarga taqdim etamiz.", { x: 8.85, y: 1.95, w: 3.6, h: 0.85, fontSize: 14, color: C.background1 });
card(s, 8.6, 3.0, 4.1, 1.6, "ready");
T(s, [{ text: "Tayyor qismlar", options: { bold: true, breakLine: true } },
  { text: "Chrome kengaytmasi", options: { bullet: true, breakLine: true } },
  { text: "Windows dasturi", options: { bullet: true, breakLine: true } },
  { text: "telefon ilovasi (QR orqali)", options: { bullet: true } }], { x: 8.85, y: 3.1, w: 3.6, h: 1.4, fontSize: 15, paraSpaceAfter: 2 });
T(s, "BUGUN NIMA QILDIK", { x: 0.6, y: 4.72, w: 12.1, h: 0.28, fontSize: 13, bold: true, color: C.accent5 });
[["Kengaytma", "jim joylar AI'ga ketmaydi; 1,5 daqiqa jimlikda yozish o'zi to'xtaydi"],
 ["Test-karta", "DMED'ga o'xshash forma: kengaytma uni hakamlar oldida to'ldiradi"],
 ["Doza himoyasi", "suhbatda aytilmagan doza qizil bilan belgilanadi"],
 ["Sinov va biznes panel", "5 ta qabul stendi; AI xarajati va foyda hisobi"]].forEach(([h, t], i) => {
  const x = 0.6 + i * 3.08;
  card(s, x, 5.05, 2.85, 1.05, "today " + (i + 1));
  T(s, h, { x: x + 0.15, y: 5.1, w: 2.6, h: 0.3, fontSize: 15, bold: true, color: C.accent1 });
  T(s, t, { x: x + 0.15, y: 5.4, w: 2.6, h: 0.65, fontSize: 12 });
});
T(s, "Sinov sun'iy ovozda o'tdi, haqiqiy qabulda xato ko'proq bo'lishi mumkin. Shovqinda 1 ta dori muddati tushib qoldi, shuning uchun shifokor tasdiqlaydi.",
  { x: 0.6, y: 6.25, w: 12.1, h: 0.3, fontSize: 13, color: C.accent5 });
SRC(s, "Manba: o'z sinovimiz, 15.12.2026. Ovozlar va matnlar: docs/sinov/index.html");

// 2. Yo'l
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: sec });
s.addText("Ovozdan o'z AI modelimizgacha", { placeholder: "title" });
const st = [
  ["1", "Yozib olamiz", "1–2 oy", "10 shifokor, har biri kuniga 20 ta 10 daqiqalik qabul. Bemor roziligi bilan"],
  ["2", "Tozalaymiz", "raqam va pasport", "Matnda yashiriladi. Ovozdan kesish ham qo'shiladi"],
  ["3", "O'qitamiz", "733 soat / oy", "Shifokor tekshirgan yozuvlar bilan o'zbekcha tibbiy model"],
  ["4", "O'z serverimiz", "Google'ga 0 so'm", "AI uchun faqat server puli qoladi"],
];
st.forEach(([n, h, v, t], i) => {
  const x = 0.6 + i * 3.08;
  card(s, x, 1.4, 2.85, 2.75, "step " + n);
  s.addText(n, { shape: pres.shapes.OVAL, x: x + 0.2, y: 1.57, w: 0.48, h: 0.48, fontSize: 16, bold: true, color: C.background1, fill: { color: C.accent1 }, align: "center", valign: "middle", margin: 0, objectName: "num " + n });
  T(s, h, { x: x + 0.8, y: 1.57, w: 1.95, h: 0.48, fontSize: 17, bold: true, color: C.text2, valign: "middle" });
  T(s, v, { x: x + 0.2, y: 2.2, w: 2.5, h: 0.45, fontSize: 19, bold: true, color: C.accent1, fontFace: "Cambria" });
  T(s, t, { x: x + 0.2, y: 2.75, w: 2.5, h: 1.3, fontSize: 14 });
});
[["HOZIR · B2C", "Shifokorning o'ziga sotamiz", "Bir shifokor, oylik obuna. Tez boshlanadi, ovoz va fikr yig'iladi.", true],
 ["KEYIN · B2B", "Shifoxona va kompaniyalarga sotamiz", "Shifoxona hamma shifokoriga oladi. O'qitilgan modelni litsenziya yoki API qilib sotamiz.", false]].forEach(([a, h, t, on], i) => {
  const x = 0.6 + i * 6.16;
  card(s, x, 4.4, 5.93, 1.65, a, on ? C.accent1 : C.background2);
  T(s, a, { x: x + 0.25, y: 4.5, w: 5.4, h: 0.3, fontSize: 13, bold: true, color: on ? C.accent6 : C.accent5 });
  T(s, h, { x: x + 0.25, y: 4.8, w: 5.4, h: 0.45, fontSize: 20, bold: true, color: on ? C.background1 : C.text2, fontFace: "Cambria" });
  T(s, t, { x: x + 0.25, y: 5.3, w: 5.4, h: 0.65, fontSize: 14, color: on ? C.background1 : C.text1 });
});
T(s, "Bemor ovozi va ma'lumoti sotilmaydi, o'qitilgan model sotiladi.", { x: 0.6, y: 6.2, w: 12.1, h: 0.35, fontSize: 14, color: C.accent5 });
SRC(s, "Manba: bizning hisob (10 shifokor × 20 qabul × 10 daqiqa × 22 kun); ma'lumot qonuni — dlapiperdataprotection.com");

// 3. Pul
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: sec });
s.addText("Pul hisobi: Gemini va o'z serverimiz", { placeholder: "title" });
[["≈ 157 000 so'm", "1 shifokorning Gemini xarajati / oy", false], ["250 000 so'm", "1 shifokor to'laydi / oy", true], ["4-oy", "bepul oy xarajati qoplanadi (10 shifokor)", false]].forEach(([v, l, on], i) => {
  const x = 0.6 + i * 4.1;
  card(s, x, 1.4, 3.9, 1.4, "kpi " + (i + 1), on ? C.accent1 : C.background2);
  T(s, v, { x: x + 0.25, y: 1.52, w: 3.5, h: 0.65, fontSize: 28, bold: true, color: on ? C.background1 : C.accent1, fontFace: "Cambria" });
  T(s, l, { x: x + 0.25, y: 2.22, w: 3.5, h: 0.45, fontSize: 14, color: on ? C.background1 : C.accent5 });
});
s.addTable([hd(["Bir oyda, mln so'm", "10 shifokor, Gemini", "30 shifokor, Gemini", "30 shifokor, GPU ijara", "30 shifokor, o'z GPU"]),
  ["Obuna tushadi", "2,5", "7,5", "7,5", "7,5"],
  ["Google'ga AI uchun", "1,57", "4,72", G("0"), G("0")],
  ["GPU server", "—", "—", "3,87", "0,38 (elektr)"],
  ["Sayt va baza serveri", "0,25", "0,25", "0,25", "0,25"],
  [{ text: "Bizda qoladi", options: { bold: true } }, G("0,68"), G("2,53"), G("3,38"), G("6,87")],
  ["Bir martalik xarajat", "—", "—", "o'qitish 0,15–0,4", "GPU 25,2 + o'qitish"],
], { x: 0.6, y: 3.05, w: 12.1, colW: [2.9, 2.2, 2.2, 2.4, 2.4], fontSize: 15, color: C.text1, rowH: 0.4, valign: "middle",
  border: { type: "solid", color: "D5DEE0", pt: 0.75 }, fill: { color: C.background1 }, objectName: "money table" });
T(s, "Gemini xarajati sinovdagi tokenlardan hisoblandi: 10 daqiqalik qabul ≈ $0,028. Taxmin: 1 GPU 30 shifokorga yetadi, kurs 12 600 so'm. Maosh va soliq kirmagan.",
  { x: 0.6, y: 5.98, w: 12.1, h: 0.55, fontSize: 13, color: C.accent5 });
SRC(s, "Manba: ai.google.dev/pricing (Gemini), gpu-mart.com (GPU server ijarasi), hostinger.com va amcompute.com (o'qitish); qolgani — bizning hisob");

(async () => {
  await pres.writeFile({ fileName: "Qabul_AI_3_bet.pptx" });
  await applyTheme("Qabul_AI_3_bet.pptx", THEME);
  console.log("tayyor");
})();
