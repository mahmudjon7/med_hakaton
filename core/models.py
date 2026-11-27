from django.db import models


class Specialty(models.Model):
    name = models.CharField("nomi", max_length=100, unique=True)
    required_docs = models.TextField("kerakli hujjatlar", blank=True)

    class Meta:
        verbose_name = "mutaxassislik"
        verbose_name_plural = "mutaxassisliklar"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Doctor(models.Model):
    full_name = models.CharField("F.I.Sh.", max_length=150)
    specialty = models.ForeignKey(Specialty, on_delete=models.PROTECT, related_name="doctors")
    active = models.BooleanField("faol", default=True)

    class Meta:
        verbose_name = "shifokor"
        verbose_name_plural = "shifokorlar"
        ordering = ["full_name"]

    def __str__(self):
        return f"{self.full_name} ({self.specialty})"


class Slot(models.Model):
    FREE, BOOKED = "free", "booked"
    STATUS_CHOICES = [(FREE, "bo'sh"), (BOOKED, "band")]

    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="slots")
    date = models.DateField("sana")
    start_time = models.TimeField("vaqt")
    status = models.CharField("holat", max_length=10, choices=STATUS_CHOICES, default=FREE)

    class Meta:
        verbose_name = "slot"
        verbose_name_plural = "slotlar"
        unique_together = ("doctor", "date", "start_time")
        ordering = ["date", "start_time"]
        indexes = [models.Index(fields=["date", "status"])]

    def __str__(self):
        return f"{self.doctor.full_name} {self.date} {self.start_time:%H:%M}"


class Booking(models.Model):
    CHANNEL_CHOICES = [("telegram", "Telegram"), ("web", "Veb")]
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
    channel = models.CharField(max_length=10)
    external_id = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)
    # Tasdiq kutilayotgan slot: book_slot faqat bemorning KEYINGI xabaridan keyin bajariladi
    pending_slot_id = models.IntegerField(null=True, blank=True)
    pending_user_msg_id = models.IntegerField(null=True, blank=True)

    class Meta:
        verbose_name = "suhbat"
        verbose_name_plural = "suhbatlar"
        unique_together = ("channel", "external_id")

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
