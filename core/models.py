import datetime as dt

from django.conf import settings
from django.db import models
from django.utils import timezone


class Clinic(models.Model):
    """Platforma mijozi — klinika. Har klinikaning o'z shifokorlari, boti, admini va obunasi bor."""

    name = models.CharField("nomi", max_length=150)
    slug = models.SlugField("qisqa nom (havola uchun)", max_length=50, unique=True)
    address = models.CharField("manzil", max_length=250, blank=True)
    phone = models.CharField("registratura telefoni", max_length=30, blank=True)
    active = models.BooleanField("faol", default=True)
    paid_until = models.DateField("to'langan sana (shu kungacha)", null=True, blank=True)
    monthly_price = models.PositiveIntegerField("oylik narx (so'm)", null=True, blank=True)
    notes = models.TextField("izoh (faqat platforma uchun)", blank=True)
    telegram_bot_token = models.CharField("Telegram bot tokeni", max_length=100, blank=True)
    telegram_bot_username = models.CharField("Telegram bot", max_length=64, blank=True)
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


class ClinicStaff(models.Model):
    """Klinika xodimi (admin): faqat o'z klinikasining paneliga kiradi."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="clinic_staff")
    clinic = models.ForeignKey(Clinic, on_delete=models.CASCADE, related_name="staff")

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
    schedule_until = models.DateField("jadval shu kungacha tuzilgan", null=True, blank=True, editable=False)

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
    clinic = models.ForeignKey(Clinic, on_delete=models.CASCADE, related_name="conversations")
    channel = models.CharField(max_length=10)
    external_id = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)
    # Tasdiq kutilayotgan slot: book_slot faqat bemorning KEYINGI xabaridan keyin bajariladi
    pending_slot_id = models.IntegerField(null=True, blank=True)
    pending_user_msg_id = models.IntegerField(null=True, blank=True)
    # Bemor aytgan ism/telefon: tarix qisqartirilsa ham yo'qolmasin (har so'rovda promptga qo'shiladi)
    patient_name = models.CharField(max_length=150, blank=True)
    patient_phone = models.CharField(max_length=13, blank=True)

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

    Audio saqlanmaydi (maxfiylik) — faqat matn (transkripsiya) va tuzilgan maydonlar.
    """

    DRAFT, FINAL = "draft", "final"
    STATUS_CHOICES = [(DRAFT, "qoralama"), (FINAL, "tasdiqlangan")]
    SOURCE_CHOICES = [("audio", "ovoz"), ("text", "matn")]
    FIELDS = [
        ("complaint", "Shikoyatlar"),
        ("history", "Kasallik tarixi (anamnez)"),
        ("examination", "Ko'rik natijalari"),
        ("diagnosis", "Tashxis (shifokor aytgani)"),
        ("plan", "Tavsiya va davolash rejasi"),
        ("next_visit", "Keyingi qabul / nazorat"),
    ]

    booking = models.OneToOneField(Booking, on_delete=models.CASCADE, related_name="note", verbose_name="qabul")
    transcript = models.TextField("suhbat matni", blank=True)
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

    class Meta:
        verbose_name = "tibbiy yozuv (AI-kotib)"
        verbose_name_plural = "tibbiy yozuvlar (AI-kotib)"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Yozuv #{self.id} — {self.booking.patient_name}"

    def as_dict(self):
        b = self.booking
        return {
            "note_id": self.id,
            "status": self.status,
            "clinic": b.slot.doctor.specialty.clinic.name,
            "doctor": b.slot.doctor.full_name,
            "specialty": b.slot.doctor.specialty.name,
            "visit_date": b.slot.date.isoformat(),
            "visit_time": b.slot.start_time.strftime("%H:%M"),
            "patient": {"name": b.patient_name, "phone": b.phone},
            "note": {key: getattr(self, key) for key, _ in self.FIELDS},
            "transcript": self.transcript,
            "source": self.source,
            "finalized_at": self.finalized_at.isoformat() if self.finalized_at else None,
        }
