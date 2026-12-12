// Yon panel ruxsat so'rovini ko'rsata olmaydi — shu sahifada bir marta ruxsat beriladi, keyin panel ishlaydi.
async function ask() {
  const st = document.getElementById("st");
  try {
    const s = await navigator.mediaDevices.getUserMedia({ audio: true });
    s.getTracks().forEach((t) => t.stop());
    st.className = "ok";
    st.textContent = "Ruxsat berildi. Bu sahifani yopib, Qabul AI panelida «Yozishni boshlash»ni bosing.";
    setTimeout(() => window.close(), 2500);
  } catch (e) {
    st.className = "err";
    st.textContent = "Ruxsat berilmadi. Manzil satri yonidagi mikrofon belgisidan ruxsat bering va qayta bosing.";
  }
}
document.getElementById("go").addEventListener("click", ask);
ask();
