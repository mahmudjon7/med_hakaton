"""Bemor aytgan joy -> taxminiy koordinata (oflayn, kodda). Tashqi geokoder ishlatilmaydi.

Toshkent tumanlari, metro bekatlari, mashhur bozorlar va viloyat markazlari. Koordinatalar taxminiy (markaz),
shuning uchun bemorga masofa "taxminan" deb aytiladi. Aniq joy kerak bo'lsa — bemor 📍 tugma bilan yuboradi.
"""
import re

# (nomlar/variantlar, lat, lng, aniqlik darajasi: 3 — metro/bozor, 2 — tuman, 1 — shahar)
PLACES = [
    # --- Toshkent: metro bekatlari va mo'ljallar ---
    (["buyuk ipak yoli", "буюк ипак йули", "буюк ипак йўли"], 41.3262, 69.3345, 3),
    (["minor"], 41.3330, 69.2828, 3),
    (["bodomzor"], 41.3410, 69.2840, 3),
    (["shahriston"], 41.3530, 69.2860, 3),
    (["yunusobod metro", "yunusobod metrosi"], 41.3680, 69.2860, 3),
    (["amir temur xiyoboni", "amir temur hiyoboni", "skver"], 41.3110, 69.2797, 3),
    (["mustaqillik maydoni"], 41.3045, 69.2710, 3),
    (["kosmonavtlar"], 41.3020, 69.2880, 3),
    (["hamid olimjon"], 41.3160, 69.3080, 3),
    (["chorsu", "чорсу"], 41.3265, 69.2350, 3),
    (["paxtakor"], 41.3106, 69.2463, 3),
    (["novza"], 41.2920, 69.2240, 3),
    (["olmazor metro", "olmazor metrosi"], 41.2569, 69.1960, 3),
    (["chilonzor metro", "chilonzor metrosi"], 41.2756, 69.2040, 3),
    (["mirzo ulugbek metro", "mirzo ulugbek metrosi"], 41.2785, 69.2120, 3),
    (["toshkent vokzal", "vokzal", "temir yol vokzal"], 41.2930, 69.2880, 3),
    (["oloy bozor", "alay bozor", "алай"], 41.3200, 69.2810, 3),
    (["chorsu bozor"], 41.3270, 69.2340, 3),
    (["qoyliq", "kuyluk", "куйлюк", "қўйлиқ"], 41.2430, 69.3200, 3),
    (["ipodrom"], 41.2600, 69.1850, 3),
    (["tashkent city", "toshkent siti"], 41.3150, 69.2480, 3),
    (["magic city"], 41.2980, 69.2420, 3),
    (["samarqand darvoza"], 41.2990, 69.2190, 3),
    # --- Toshkent tumanlari ---
    (["chilonzor", "чиланзар", "чилонзор"], 41.2756, 69.2040, 2),
    (["yunusobod", "юнусабад", "юнусобод"], 41.3640, 69.2870, 2),
    (["mirzo ulugbek", "ulugbek", "мирзо улугбек", "улугбек"], 41.3280, 69.3400, 2),
    (["yakkasaroy", "яккасарай", "яккасарой"], 41.2930, 69.2580, 2),
    (["shayxontohur", "shayhontohur", "шайхантахур", "шайхонтохур"], 41.3200, 69.2350, 2),
    (["olmazor", "алмазар", "олмазор"], 41.3460, 69.2140, 2),
    (["uchtepa", "учтепа"], 41.2890, 69.1720, 2),
    (["sergeli", "сергели"], 41.2270, 69.2190, 2),
    (["mirobod", "мирабад", "миробод"], 41.2930, 69.2880, 2),
    (["yashnobod", "яшнабад", "яшнобод"], 41.2900, 69.3400, 2),
    (["bektemir", "бектемир"], 41.2090, 69.3340, 2),
    (["yangihayot", "янгихаёт"], 41.2050, 69.2000, 2),
    (["qibray", "кибрай", "қибрай"], 41.3900, 69.4600, 2),
    (["zangiota", "зангиата", "зангиота"], 41.2000, 69.1200, 2),
    # --- shaharlar ---
    (["toshkent", "tashkent", "ташкент", "тошкент"], 41.3111, 69.2797, 1),
    (["samarqand", "samarkand", "самарканд", "самарқанд"], 39.6542, 66.9597, 1),
    (["buxoro", "bukhara", "бухара", "бухоро"], 39.7747, 64.4286, 1),
    (["andijon", "andijan", "андижан", "андижон"], 40.7821, 72.3442, 1),
    (["namangan", "наманган"], 40.9983, 71.6726, 1),
    (["fargona", "fergana", "фергана", "фарғона"], 40.3864, 71.7843, 1),
    (["margilon", "маргилан", "марғилон"], 40.4711, 71.7247, 1),
    (["qoqon", "kokand", "коканд", "қўқон"], 40.5286, 70.9425, 1),
    (["nukus", "нукус"], 42.4600, 59.6100, 1),
    (["qarshi", "karshi", "карши", "қарши"], 38.8606, 65.7891, 1),
    (["termiz", "termez", "термез", "термиз"], 37.2242, 67.2783, 1),
    (["jizzax", "jizzakh", "джизак", "жиззах"], 40.1158, 67.8422, 1),
    (["guliston", "гулистан", "гулистон"], 40.4897, 68.7842, 1),
    (["navoiy", "навои", "навоий"], 40.0844, 65.3792, 1),
    (["urganch", "urgench", "ургенч", "урганч"], 41.5500, 60.6333, 1),
    (["xiva", "khiva", "хива"], 41.3783, 60.3639, 1),
    (["chirchiq", "чирчик", "чирчиқ"], 41.4689, 69.5822, 1),
    (["olmaliq", "алмалык", "олмалиқ"], 40.8447, 69.5983, 1),
    (["angren", "ангрен"], 41.0167, 70.1436, 1),
]


def _norm(text):
    t = (text or "").lower()
    t = re.sub(r"[ʻʼ'`‘’ʹ]", "", t)  # o'/g' va boshqa apostroflar: "ulug'bek" == "ulugbek"
    t = t.replace("o‘", "o").replace("g‘", "g")
    return " " + re.sub(r"[^\w]+", " ", t).strip() + " "


# Joy nomidan keyin keladigan qo'shimchalar: o'zbekcha ("Sergelida", "Chilonzordagi", "Yunusobodga")
# va ruscha kelishiklar ("в Юнусабаде", "из Чиланзара")
SUFFIX = (r"(?:da|dagi|dan|ga|ka|qa|ning|ni|lik|liman|likman|man|miz|dir|"
          r"дa|да|даги|дан|га|ка|қа|нинг|ни|лик|"
          r"е|а|у|ом|ой|ский|ского|ском)?")
_INDEX = [(re.compile(r"(?<!\w)" + re.escape(_norm(a).strip()) + SUFFIX + r"(?!\w)"), _norm(a).strip(), lat, lng, level)
          for names, lat, lng, level in PLACES for a in names]


def lookup(text):
    """Matndagi eng aniq joy: (lat, lng, nomi) yoki None. Aniqroq (metro) > tuman > shahar, keyin uzunroq nom."""
    t = _norm(text)
    best = None
    for rx, alias, lat, lng, level in _INDEX:
        if rx.search(t):
            key = (level, len(alias))
            if best is None or key > best[0]:
                best = (key, (lat, lng, alias))
    return best[1] if best else None
