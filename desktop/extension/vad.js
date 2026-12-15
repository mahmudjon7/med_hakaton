// Jimlik filtri (barcha yozuvchilar uchun bir xil): jim bo'laklar AI'ga yuborilmaydi — Gemini audio tokeni
// soniyaga qarab hisoblanadi. Gap oldidan ~0.3 s va keyin ~1.2 s qoldiriladi (so'zlar kesilmaydi).
// Shovqin darajasiga moslashadi; mikrofon juda past bo'lsa ham gapni tutadi (pastki chegara 0.003).
(function (g) {
  g.VadGate = function (rate) {
    var HANG = 1.2, PRE = 0.3, floor = 0.01, t = 0, lastVoice = -1, started = false, kept = 0, ring = [], ringDur = 0;
    return {
      push: function (buf) {
        var s = 0, n = 0;
        for (var i = 0; i < buf.length; i += 4) { s += buf[i] * buf[i]; n++; }
        var rms = Math.sqrt(s / Math.max(1, n)), dur = buf.length / rate;
        floor = rms < floor ? rms : floor * Math.pow(1.05, dur);   // shovqin darajasi sekin ko'tariladi
        var voice = rms > Math.max(0.003, floor * 2.5);
        t += dur;
        if (voice) { lastVoice = t; started = true; }
        var out = [];
        if (started && (voice || t - lastVoice < HANG)) {
          for (var k = 0; k < ring.length; k++) { out.push(ring[k]); kept += ring[k].length / rate; }
          ring = []; ringDur = 0;
          out.push(buf); kept += dur;
        } else {
          ring.push(buf); ringDur += dur;
          while (ring.length > 1 && ringDur - ring[0].length / rate >= PRE) { ringDur -= ring[0].length / rate; ring.shift(); }
        }
        return out;
      },
      speechSec: function () { return kept; },          // AI'ga ketadigan soniyalar
      silentSec: function () { return lastVoice < 0 ? t : t - lastVoice; },
      totalSec: function () { return t; },
      heard: function () { return started; }
    };
  };
  g.VAD_IDLE_SEC = 90;   // shuncha jimlikdan keyin yozish o'zi to'xtaydi
})(window);
