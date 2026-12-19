import datetime as dt

from django.conf import settings
from django.db import models
from django.utils import timezone

from core.services.secure import EncryptedTextField


class Clinic(models.Model):
    """Platforma mijozi — klinika. Har klinikaning o'z shifokorlari, boti, admini va obunasi bor."""

    CLINIC, AMBULANCE = "clinic", "ambulance"
    KIND_CHOICES = [(CLINIC, "klinika / shifoxona"), (AMBULANCE, "103 — tez tibbiy yordam stansiyasi")]

    name = models.CharField("nomi", max_length=150)
    slug = models.SlugField("qisqa nom (havola uchun)", max_length=50, unique=True)
    # 103 stansiyasi: shifokorlari (brigadalar) telefondagi /103/ ilovasida chaqiruv kartasini ovozdan to'ldiradi
    kind = models.CharField("turi", max_length=12, choices=KIND_CHOICES, default=CLINIC)
    address = models.CharField("manzil", max_length=250, blank=True)
    # Bosh sahifadagi AI bemorni eng yaqin klinikaga yo'naltiradi: masofa koordinata bo'yicha kodda hisoblanadi
    district = models.CharField("hudud (shahar, tuman)", max_length=120, blank=True)
    landmark = models.CharField("mo'ljal", max_length=200, blank=True)
    latitude = models.FloatField("kenglik (lat)", null=True, blank=True)
    longitude = models.FloatField("uzunlik (lng)", null=True, blank=True)
    phone = models.CharField("registratura telefoni", max_length=30, blank=True)
    active = models.BooleanField("faol", default=True)
    paid_until = models.DateField("to'langan sana (shu kungacha)", null=True, blank=True)
    monthly_price = models.PositiveIntegerField("oylik narx (so'm)", null=True, blank=True)
    TRIAL, PAID = "sinov", "pullik"
    PLAN_CHOICES = [(TRIAL, "Bepul sinov"), (PAID, "Oylik obuna")]
    plan = models.CharField("tarif", max_length=8, choices=PLAN_CHOICES, default=PAID)
    notes = models.TextField("izoh (faqat platforma uchun)", blank=True)
    telegram_bot_token = models.CharField("Telegram bot tokeni", max_length=100, blank=True)
    telegram_bot_username = models.CharField("Telegram bot", max_length=64, blank=True)
    # AI-kotib audiosi va matnini o'z modelimizni o'qitish uchun saqlash (shifrlangan). Faqat klinika bemordan
    # rozilik olishini tasdiqlasa yoqiladi; o'chiq bo'lsa audio hech qayerda saqlanmaydi.
    store_audio = models.BooleanField(
        "AI-kotib audiosi va matnini saqlash (o'qitish uchun)", default=False,
        help_text="Yoqilsa: audio va transkripsiya shifrlangan holda serverda saqlanadi va o'z modelimizni o'qitishga "
                  "ishlatiladi. Klinika bemordan yozma rozilik olishi shart.")
    created_at = models.DateTimeField("qo'shilgan", auto_now_add=True)

    class Meta:
        verbose_name = "klinika"
        verbose_name_plural = "klinikalar"
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def subscription_ok(self):
        return self.paid_until is None or self.paid_until >= timezone.localdate()

    @property
    def service_ok(self):
        """Bot bemorlarga xizmat qiladimi: klinika faol va obuna muddati o'tmagan."""
        return self.active and self.subscription_ok

    @property
    def days_left(self):
        if self.paid_until is None:
            return None
        return (self.paid_until - timezone.localdate()).days


class OtherHospital(models.Model):
    """Biz bilan ishlamaydigan shifoxona — faqat ma'lumot uchun (onlayn yozilish yo'q).

    Saytdagi AI hamkor klinikalarni birinchi taklif qiladi, so'ng "yaqin atrofda bunday shifoxonalar ham bor"
    deb shularni manzil va telefoni bilan aytadi.
    """

    name = models.CharField("nomi", max_length=200)
    kind = models.CharField("turi", max_length=100, blank=True, help_text="Masalan: oilaviy poliklinika, shahar shifoxonasi")
    services = models.CharField("yo'nalishlari", max_length=300, blank=True,
                                help_text="Vergul bilan: Terapevt, Pediatr, Tish shifokori. Bo'sh — umumiy.")
    district = models.CharField("hudud (shahar, tuman)", max_length=120, blank=True)
    address = models.CharField("manzil", max_length=250, blank=True)
    landmark = models.CharField("mo'ljal", max_length=200, blank=True)
    phone = models.CharField("telefon", max_length=60, blank=True)
    latitude = models.FloatField("kenglik (lat)", null=True, blank=True)
    longitude = models.FloatField("uzunlik (lng)", null=True, blank=True)
    active = models.BooleanField("saytda ko'rsatilsin", default=True)
    created_at = models.DateTimeField("qo'shilgan", auto_now_add=True)

    class Meta:
        verbose_name = "boshqa shifoxona"
        verbose_name_plural = "boshqa shifoxonalar"
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def services_list(self):
        return [s.strip() for s in self.services.split(",") if s.strip()]


class ClinicStaff(models.Model):
    """Klinika xodimi: faqat o'z klinikasining paneliga kiradi.

    admin — klinikani to'liq boshqaradi (shifokorlar, mutaxassisliklar, kirish huquqlari).
    doctor — faqat o'zini ko'radi: o'z ma'lumotlari, jadvali, qabullari va AI-kotib.
    """

    ADMIN, DOCTOR = "admin", "doctor"
    ROLE_CHOICES = [(ADMIN, "klinika admini"), (DOCTOR, "shifokor")]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="clinic_staff")
    clinic = models.ForeignKey(Clinic, on_delete=models.CASCADE, related_name="staff")
    role = models.CharField("roli", max_length=10, choices=ROLE_CHOICES, default=ADMIN)
    doctor = models.OneToOneField("Doctor", on_delete=models.CASCADE, null=True, blank=True, related_name="account",
                                  verbose_name="shifokor")

    class Meta:
        verbose_name = "klinika xodimi"
        verbose_name_plural = "klinika xodimlari"

    def __str__(self):
        return f"{self.user} @ {self.clinic}"


class Specialty(models.Model):
    clinic = models.ForeignKey(Clinic, on_delete=models.CASCADE, related_name="specialties", verbose_name="klinika")
    name = models.CharField("nomi", max_length=100)
    required_docs = models.TextField("kerakli hujjatlar", blank=True)

    class Meta:
        verbose_name = "mutaxassislik"
        verbose_name_plural = "mutaxassisliklar"
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["clinic", "name"], name="unique_specialty_per_clinic")]

    def __str__(self):
        return self.name


WEEKDAY_CHOICES = [
    ("0", "Dushanba"), ("1", "Seshanba"), ("2", "Chorshanba"), ("3", "Payshanba"),
    ("4", "Juma"), ("5", "Shanba"), ("6", "Yakshanba"),
]


class Doctor(models.Model):
    full_name = models.CharField("F.I.Sh.", max_length=150)
    specialty = models.ForeignKey(Specialty, on_delete=models.PROTECT, related_name="doctors", verbose_name="mutaxassislik")
    active = models.BooleanField("faol", default=True)
    # Har shifokorning o'z jadvali: bir bemorga ketadigan vaqt, ish soatlari, tushlik, ish kunlari
    slot_minutes = models.PositiveSmallIntegerField("bir bemorga (daqiqa)", default=30)
    work_start = models.TimeField("ish boshlanishi", default=dt.time(9, 0))
    work_end = models.TimeField("ish tugashi", default=dt.time(17, 0))
    lunch_start = models.TimeField("tushlik boshlanishi", null=True, blank=True, default=dt.time(13, 0))
    lunch_end = models.TimeField("tushlik tugashi", null=True, blank=True, default=dt.time(14, 0))
    work_days = models.CharField("ish kunlari", max_length=20, default="0,1,2,3,4,5")
    # Shifokor o'zi to'ldiradi; bot va sayt AI'si bemorga shifokorni tanlashda shu ma'lumotdan foydalanadi
    experience_years = models.PositiveSmallIntegerField("tajriba (yil)", null=True, blank=True)
    about = models.TextField("o'zi haqida", blank=True, max_length=600,
                             help_text="Qisqacha: nimalarni davolaydi, qaysi tillarda gapiradi. Bemorlarga AI aytadi.")
    schedule_until = models.DateField("jadval shu kungacha tuzilgan", null=True, blank=True, editable=False)
    # Klinika botiga kalit bilan ulangan shifokorning Telegram ID si: botga audio yuborsa — AI-kotib yozuv tuzadi
    telegram_user_id = models.CharField("Telegram ID (bot)", max_length=32, blank=True, db_index=True, editable=False)

    class Meta:
        verbose_name = "shifokor"
        verbose_name_plural = "shifokorlar"
        ordering = ["full_name"]

    def __str__(self):
        return f"{self.full_name} ({self.specialty})"

    @property
    def workdays(self):
        return {int(d) for d in self.work_days.split(",") if d.strip().isdigit()}

    @property
    def workdays_display(self):
        names = dict(WEEKDAY_CHOICES)
        return ", ".join(names[str(d)][:2] for d in sorted(self.workdays))


class DoctorBotKey(models.Model):
    """Shifokorni klinika botiga ulash uchun bir martalik kalit (paneldan olinadi, botga yuboriladi)."""

    TTL_MINUTES = 30
    ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # adashtiriladigan O/0, I/1 yo'q

    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="bot_keys")
    code = models.CharField(max_length=16, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "bot kaliti"
        verbose_name_plural = "bot kalitlari"

    @classmethod
    def issue(cls, doctor):
        import secrets
        cls.objects.filter(doctor=doctor, used_at__isnull=True).delete()  # eskisi bekor
        while True:
            code = "QA-" + "".join(secrets.choice(cls.ALPHABET) for _ in range(6))
            if not cls.objects.filter(code=code).exists():
                break
        return cls.objects.create(doctor=doctor, code=code,
                                  expires_at=timezone.now() + dt.timedelta(minutes=cls.TTL_MINUTES))

    @property
    def valid(self):
        return self.used_at is None and self.expires_at > timezone.now()


class ExtensionKey(models.Model):
    """Brauzer kengaytmasi / desktop dasturga kirish kaliti («shaxsiy parol»).

    Shifokor o'zi yoki klinika admini paneldan oladi va kengaytmaga kiritadi: kengaytma shu kalitdan shifokorni
    taniydi va 30 kunlik token oladi. Kalit bir martalik va 24 soat amal qiladi (yangi kompyuter — yangi kalit).
    """

    TTL_HOURS = 24
    MOBILE_TTL_MINUTES = 30   # telefon QR kodi: skaner darhol qilinadi
    ALPHABET = DoctorBotKey.ALPHABET
    EXT, MOBILE = "ext", "mobile"

    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="extension_keys")
    code = models.CharField(max_length=20, unique=True)
    # ext — kengaytma/desktop uchun (qo'lda yoziladi); mobile — paneldagi QR kod (telefon skanerlaydi)
    purpose = models.CharField(max_length=10, default=EXT)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "kengaytma kaliti"
        verbose_name_plural = "kengaytma kalitlari"

    @staticmethod
    def normalize(raw):
        """Foydalanuvchi qanday yozsa ham (kichik harf, probel, tiresiz): "qk abcd efgh" -> "QK-ABCD-EFGH"."""
        s = "".join(ch for ch in str(raw or "").upper() if ch.isalnum())
        if s.startswith("QK"):
            s = s[2:]
        return f"QK-{s[:4]}-{s[4:8]}" if len(s) == 8 else ""

    @classmethod
    def issue(cls, doctor, purpose=EXT):
        import secrets
        cls.objects.filter(doctor=doctor, purpose=purpose, used_at__isnull=True).delete()  # eskisi bekor
        while True:
            body = "".join(secrets.choice(cls.ALPHABET) for _ in range(8))
            code = f"QK-{body[:4]}-{body[4:]}"
            if not cls.objects.filter(code=code).exists():
                break
        ttl = dt.timedelta(minutes=cls.MOBILE_TTL_MINUTES) if purpose == cls.MOBILE else dt.timedelta(hours=cls.TTL_HOURS)
        return cls.objects.create(doctor=doctor, code=code, purpose=purpose, expires_at=timezone.now() + ttl)

    @property
    def valid(self):
        return self.used_at is None and self.expires_at > timezone.now()


class DesktopToken(models.Model):
    """Desktop dastur yoki brauzer kengaytmasi uchun shifokor kirish tokeni (bazada faqat sha256 xeshi)."""

    TTL_DAYS = 30

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="desktop_tokens")
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="desktop_tokens")
    token_hash = models.CharField(max_length=64, unique=True)
    client = models.CharField("qurilma", max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField()

    class Meta:
        verbose_name = "desktop tokeni"
        verbose_name_plural = "desktop tokenlari"

    @staticmethod
    def hash(raw):
        import hashlib
        return hashlib.sha256(raw.encode()).hexdigest()

    @classmethod
    def issue(cls, user, doctor, client=""):
        """Yangi token: xom qiymat faqat bir marta qaytadi (dastur o'zida saqlaydi)."""
        import secrets
        raw = "qd_" + secrets.token_urlsafe(32)
        cls.objects.filter(user=user, expires_at__lt=timezone.now()).delete()
        cls.objects.create(user=user, doctor=doctor, token_hash=cls.hash(raw), client=client[:40],
                           expires_at=timezone.now() + dt.timedelta(days=cls.TTL_DAYS))
        return raw


class Slot(models.Model):
    FREE, BOOKED, BLOCKED, OFF = "free", "booked", "blocked", "off"
    STATUS_CHOICES = [
        (FREE, "bo'sh"), (BOOKED, "band"),
        (BLOCKED, "yopilgan"),  # shifokor bu vaqtda band emas (yig'ilish va h.k.)
        (OFF, "jadvaldan chiqarilgan"),  # jadval o'zgargan, eski yozuv tarix uchun qoldi
    ]

    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="slots")
    date = models.DateField("sana")
    start_time = models.TimeField("vaqt")
    duration_minutes = models.PositiveSmallIntegerField("davomiyligi (daqiqa)", default=30)
    status = models.CharField("holat", max_length=10, choices=STATUS_CHOICES, default=FREE)

    @property
    def end_time(self):
        return (dt.datetime.combine(self.date, self.start_time) + dt.timedelta(minutes=self.duration_minutes)).time()

    class Meta:
        verbose_name = "slot"
        verbose_name_plural = "slotlar"
        unique_together = ("doctor", "date", "start_time")
        ordering = ["date", "start_time"]
        indexes = [models.Index(fields=["date", "status"])]

    def __str__(self):
        return f"{self.doctor.full_name} {self.date} {self.start_time:%H:%M}"


class Booking(models.Model):
    CHANNEL_CHOICES = [("telegram", "Telegram"), ("web", "Veb-chat (AI)"), ("site", "Veb-sayt")]
    ACTIVE, CANCELLED = "active", "cancelled"
    STATUS_CHOICES = [(ACTIVE, "faol"), (CANCELLED, "bekor qilingan")]

    # README'da OneToOne edi; bekor qilingan slotni qayta band qilish uchun FK +
    # "bitta slotda faqat bitta faol booking" sharti (docs/DECISIONS.md).
    slot = models.ForeignKey(Slot, on_delete=models.PROTECT, related_name="bookings")
    patient_name = models.CharField("bemor", max_length=150)
    phone = models.CharField("telefon", max_length=13)
    channel = models.CharField("kanal", max_length=10, choices=CHANNEL_CHOICES)
    status = models.CharField("holat", max_length=10, choices=STATUS_CHOICES, default=ACTIVE)
    created_at = models.DateTimeField("yaratilgan", auto_now_add=True)

    class Meta:
        verbose_name = "qabul"
        verbose_name_plural = "qabullar"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["slot"], condition=models.Q(status="active"), name="one_active_booking_per_slot"
            )
        ]

    def __str__(self):
        return f"{self.patient_name} — {self.slot}"


class Conversation(models.Model):
    # clinic bo'sh = bosh sahifadagi yo'naltiruvchi suhbat (klinika hali tanlanmagan)
    clinic = models.ForeignKey(Clinic, on_delete=models.CASCADE, related_name="conversations", null=True, blank=True)
    channel = models.CharField(max_length=10)
    external_id = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)
    # Tasdiq kutilayotgan slot: book_slot faqat bemorning KEYINGI xabaridan keyin bajariladi
    pending_slot_id = models.IntegerField(null=True, blank=True)
    pending_user_msg_id = models.IntegerField(null=True, blank=True)
    # Bemor aytgan ism/telefon: tarix qisqartirilsa ham yo'qolmasin (har so'rovda promptga qo'shiladi)
    patient_name = models.CharField(max_length=150, blank=True)
    patient_phone = models.CharField(max_length=13, blank=True)
    # Bemor brauzerdan yuborgan joylashuv (yo'naltiruvchi suhbatda eng aniq manba)
    user_lat = models.FloatField(null=True, blank=True)
    user_lng = models.FloatField(null=True, blank=True)

    class Meta:
        verbose_name = "suhbat"
        verbose_name_plural = "suhbatlar"
        unique_together = ("clinic", "channel", "external_id")

    def __str__(self):
        return f"{self.channel}:{self.external_id}"


class Message(models.Model):
    ROLE_CHOICES = [("user", "user"), ("model", "model"), ("tool", "tool")]

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=10, choices=ROLE_CHOICES)
    content = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]


class VisitNote(models.Model):
    """AI-kotib: qabul suhbatidan tuzilgan tibbiy yozuv. Shifokor tekshirib tasdiqlaydi.

    Audio faqat klinikada «store_audio» yoqilgan bo'lsa saqlanadi (ScribeAudio, shifrlangan).
    Pasport va JSHSHIR bazada shifrlangan; ko'rinadigan transkriptda raqamlar yashiriladi.
    """

    DRAFT, FINAL = "draft", "final"
    STATUS_CHOICES = [(DRAFT, "qoralama"), (FINAL, "tasdiqlangan")]
    SOURCE_CHOICES = [("audio", "ovoz"), ("text", "matn"), ("telegram", "Telegram bot (ovoz)"),
                      ("desktop", "Desktop / brauzer kengaytmasi (ovoz)"), ("103", "103 mobil ilova (ovoz)")]
    FIELDS = [
        ("complaint", "Shikoyatlar"),
        ("history", "Kasallik tarixi (anamnez)"),
        ("examination", "Ko'rik natijalari"),
        ("diagnosis", "Tashxis (shifokor aytgani)"),
        ("plan", "Tavsiya va davolash rejasi"),
        ("next_visit", "Keyingi qabul / nazorat"),
    ]
    # Bemor shaxsiy ma'lumoti — AI suhbatdan ajratadi (faqat aytilgan bo'lsa), shifokor tekshiradi
    PATIENT_FIELDS = [
        ("patient_full_name", "Bemor F.I.Sh."),
        ("patient_birth", "Tug'ilgan sana / yosh"),
        ("patient_gender", "Jinsi"),
        ("patient_address", "Manzil"),
        ("patient_passport", "Pasport seriya va raqami"),
        ("patient_pinfl", "JSHSHIR (PINFL)"),
    ]
    # Ko'rsatkichlar alohida maydon: Excel'da alohida ustun, JSON'da alohida kalit (qidirish/tahlil uchun)
    local_notes = ()  # bazaga yozilmaydi: lokal model qoidalari topgan shubhali joylar (checks() ko'rsatadi)
    VITALS = [
        ("bp", "Qon bosimi"), ("pulse", "Puls"), ("temp", "Harorat"), ("spo2", "SpO₂"),
        ("resp", "Nafas soni"), ("weight", "Vazn"), ("height", "Bo'y"),
    ]
    MED_KEYS = [("name", "Dori"), ("dose", "Doza"), ("how", "Qanday qabul qilinadi"), ("duration", "Muddati")]

    # Yozuv qabulga bog'langan (panelda) yoki qabulsiz — shifokor botga audio yuborgan. Shifokor har doim ma'lum.
    booking = models.OneToOneField(Booking, on_delete=models.CASCADE, related_name="note", verbose_name="qabul",
                                   null=True, blank=True)
    doctor = models.ForeignKey("Doctor", on_delete=models.PROTECT, related_name="notes", verbose_name="shifokor",
                               null=True, blank=True)
    vitals = models.JSONField("ko'rsatkichlar", default=dict, blank=True)
    medications = models.JSONField("dorilar", default=list, blank=True)
    tests_ordered = models.TextField("tayinlangan tahlil va tekshiruvlar", blank=True)
    allergies = models.CharField("allergiya", max_length=300, blank=True)
    icd10 = models.CharField("MKB-10 kodi", max_length=40, blank=True,
                             help_text="AI taklif qiladi (taxmin), shifokor tekshiradi")
    transcript = models.TextField("suhbat matni", blank=True)
    patient_full_name = models.CharField("bemor F.I.Sh.", max_length=200, blank=True)
    patient_birth = models.CharField("tug'ilgan sana / yosh", max_length=50, blank=True)
    patient_gender = models.CharField("jinsi", max_length=20, blank=True)
    patient_address = models.CharField("manzil", max_length=300, blank=True)
    # Shifokor pasportni ovoz chiqarib o'qisa AI ajratadi; bazada shifrlangan (max_length — ochiq matn chegarasi)
    patient_passport = EncryptedTextField("pasport seriya va raqami", max_length=20, blank=True)
    patient_pinfl = EncryptedTextField("JSHSHIR (PINFL)", max_length=20, blank=True)
    complaint = models.TextField("shikoyatlar", blank=True)
    history = models.TextField("anamnez", blank=True)
    examination = models.TextField("ko'rik", blank=True)
    diagnosis = models.TextField("tashxis (shifokor aytgani)", blank=True)
    plan = models.TextField("tavsiya va davolash", blank=True)
    next_visit = models.TextField("keyingi qabul", blank=True)
    source = models.CharField("manba", max_length=10, choices=SOURCE_CHOICES, default="text")
    status = models.CharField("holat", max_length=10, choices=STATUS_CHOICES, default=DRAFT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="visit_notes")
    created_at = models.DateTimeField("yaratilgan", auto_now_add=True)
    updated_at = models.DateTimeField("o'zgartirilgan", auto_now=True)
    finalized_at = models.DateTimeField("tasdiqlangan", null=True, blank=True)
    # AI'ning asl qoralamasi: shifokor nimani tuzatganini bilish va AI'ni shu shifokor uslubiga moslash uchun
    ai_draft = models.JSONField("AI qoralamasi", default=dict, blank=True)

    class Meta:
        verbose_name = "tibbiy yozuv (AI-kotib)"
        verbose_name_plural = "tibbiy yozuvlar (AI-kotib)"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Yozuv #{self.id} — {self.patient_label}"

    def save(self, *args, **kwargs):
        if self.doctor_id is None and self.booking_id:
            self.doctor_id = self.booking.slot.doctor_id
        super().save(*args, **kwargs)

    # --- qabulli va qabulsiz (bot) yozuvlar uchun bir xil ma'lumot ---
    @property
    def the_doctor(self):
        return self.doctor if self.doctor_id else (self.booking.slot.doctor if self.booking_id else None)

    @property
    def visit_date(self):
        from django.utils import timezone as tz
        return self.booking.slot.date if self.booking_id else tz.localtime(self.created_at).date()

    @property
    def visit_time(self):
        from django.utils import timezone as tz
        t = self.booking.slot.start_time if self.booking_id else tz.localtime(self.created_at).time()
        return t.strftime("%H:%M")

    @property
    def patient_label(self):
        return self.patient_full_name or (self.booking.patient_name if self.booking_id else "Bemor (ismi aytilmagan)")

    @property
    def phone(self):
        return self.booking.phone if self.booking_id else ""

    def as_dict(self):
        d = self.the_doctor
        return {
            "note_id": self.id,
            "status": self.status,
            "clinic": d.specialty.clinic.name if d else "",
            "doctor": d.full_name if d else "",
            "specialty": d.specialty.name if d else "",
            "booking_id": self.booking_id,
            "visit_date": self.visit_date.isoformat(),
            "visit_time": self.visit_time,
            "patient": {"name": self.patient_label, "phone": self.phone,
                        "booking_name": self.booking.patient_name if self.booking_id else "",
                        "birth": self.patient_birth, "gender": self.patient_gender, "address": self.patient_address,
                        "passport": self.patient_passport, "pinfl": self.patient_pinfl},
            "note": {key: getattr(self, key) for key, _ in self.FIELDS},
            "vitals": {key: (self.vitals or {}).get(key, "") for key, _ in self.VITALS},
            "medications": [{k: m.get(k, "") for k, _ in self.MED_KEYS} for m in (self.medications or [])],
            "tests_ordered": [x.strip("- ").strip() for x in self.tests_ordered.splitlines() if x.strip()],
            "allergies": self.allergies,
            "icd10": self.icd10,
            "transcript": self.transcript,
            "source": self.source,
            "audio_saved": ScribeAudio.objects.filter(note_id=self.pk).exists() if self.pk else False,
            "finalized_at": self.finalized_at.isoformat() if self.finalized_at else None,
        }


class ScribeAudio(models.Model):
    """AI-kotib audiosi + transkripsiya — o'z nutq modelimizni o'qitish uchun (faqat Clinic.store_audio bo'lsa).

    Audio diskda shifrlangan fayl (AUDIO_STORE_DIR), matnlar bazada shifrlangan. transcript_ai — AI chiqargani
    (raqamlar yashirilmagan), transcript_fixed — shifokor tuzatgani (o'qitishda shu ustun).
    """

    clinic = models.ForeignKey(Clinic, on_delete=models.CASCADE, related_name="scribe_audios")
    doctor = models.ForeignKey("Doctor", on_delete=models.SET_NULL, null=True, blank=True, related_name="scribe_audios")
    note = models.OneToOneField(VisitNote, on_delete=models.SET_NULL, null=True, blank=True, related_name="audio")
    file_name = models.CharField("fayl (shifrlangan)", max_length=80, unique=True)
    mime = models.CharField(max_length=30)
    size = models.PositiveIntegerField("hajmi (bayt)")
    sha256 = models.CharField(max_length=64, help_text="asl audio xeshi (takrorni aniqlash uchun)")
    transcript_ai = EncryptedTextField("AI transkripsiyasi", blank=True)
    transcript_fixed = EncryptedTextField("tuzatilgan transkripsiya", blank=True)
    consent = models.BooleanField("klinika rozilik olishni tasdiqlagan", default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "AI-kotib audiosi"
        verbose_name_plural = "AI-kotib audiolari"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Audio #{self.pk} ({self.clinic.slug})"


class EmergencyCall(models.Model):
    """103 chaqiruv kartasi: brigada shifokori telefonda ovoz yozadi -> AI tibbiy qismini to'ldiradi (VisitNote).

    Natija (olib ketildi / joyida yordam ...) va manzilni shifokor tanlaydi; AI faqat taklif qiladi.
    """

    ON_SITE, HOSPITAL, REFUSED, FALSE_CALL, DIED = "on_site", "hospital", "refused", "false", "died"
    OUTCOME_CHOICES = [(ON_SITE, "Joyida yordam ko'rsatildi"), (HOSPITAL, "Shifoxonaga olib ketildi"),
                       (REFUSED, "Bemor rad etdi"), (FALSE_CALL, "Yolg'on / bekor chaqiruv"),
                       (DIED, "Brigada kelguncha vafot etgan")]
    URGENT, NORMAL = "urgent", "normal"
    PRIORITY_CHOICES = [(URGENT, "shoshilinch"), (NORMAL, "kechiktirib bo'lmaydigan")]

    doctor = models.ForeignKey(Doctor, on_delete=models.PROTECT, related_name="calls", verbose_name="brigada shifokori")
    note = models.OneToOneField(VisitNote, on_delete=models.SET_NULL, null=True, blank=True, related_name="call",
                                verbose_name="tibbiy qism (AI-kotib)")
    address = models.CharField("chaqiruv manzili", max_length=300, blank=True)
    reason = models.CharField("chaqiruv sababi", max_length=300, blank=True)
    priority = models.CharField("shoshilinchlik", max_length=10, choices=PRIORITY_CHOICES, default=URGENT)
    outcome = models.CharField("natija", max_length=12, choices=OUTCOME_CHOICES, blank=True)
    hospital = models.CharField("qaysi shifoxonaga", max_length=200, blank=True)
    received_at = models.DateTimeField("qabul qilindi", default=timezone.now)
    closed_at = models.DateTimeField("yopildi", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "103 chaqiruvi"
        verbose_name_plural = "103 chaqiruvlari"
        ordering = ["-received_at"]

    def __str__(self):
        return f"Chaqiruv #{self.pk} — {self.address or 'manzilsiz'}"

    @property
    def closed(self):
        return self.closed_at is not None


class SinovNatija(models.Model):
    """Gipoteza sinovi natijasi: bitta qabul, bitta usul (qo'lda yoki SI yozuvini tekshirish)."""
    QOLDA, SI = "qolda", "si"
    MODE_CHOICES = [(QOLDA, "Qo'lda to'ldirish"), (SI, "SI yozuvini tekshirish")]

    clinic = models.ForeignKey(Clinic, on_delete=models.CASCADE, related_name="sinov_natijalari")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    scenario = models.PositiveSmallIntegerField("ssenariy")
    mode = models.CharField("usul", max_length=8, choices=MODE_CHOICES)
    seconds = models.FloatField("vaqt, soniya")
    ai_seconds = models.FloatField("AI ishlash vaqti, soniya", null=True, blank=True)
    dose_errors = models.PositiveSmallIntegerField("doza xatolari", default=0)
    details = models.JSONField("izohlar", default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        verbose_name = "sinov natijasi"
        verbose_name_plural = "sinov natijalari"

    def __str__(self):
        return f"{self.scenario}-ssenariy, {self.get_mode_display()}: {self.seconds:.0f} s"


class AIUsage(models.Model):
    """Har bir AI-kotib so'rovining haqiqiy sarfi (Gemini qaytargan tokenlar) — biznes panel xarajatni shundan hisoblaydi."""
    clinic = models.ForeignKey(Clinic, on_delete=models.CASCADE, related_name="ai_usage")
    doctor = models.ForeignKey("Doctor", on_delete=models.SET_NULL, null=True, blank=True, related_name="ai_usage")
    source = models.CharField("qayerdan", max_length=12)  # panel, kengaytma/desktop, telegram, 103
    model = models.CharField(max_length=60, blank=True)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    audio_seconds = models.PositiveIntegerField("audio (soniya)", default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "AI sarfi"
        verbose_name_plural = "AI sarfi"
