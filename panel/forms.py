from django import forms

from core.models import WEEKDAY_CHOICES, Doctor, Specialty


class TimeInput(forms.TimeInput):
    input_type = "time"

    def __init__(self, **kw):
        super().__init__(format="%H:%M", **kw)


DEFAULT_DOCS = "- Pasport yoki ID karta"


class DoctorForm(forms.ModelForm):
    # Mutaxassislik erkin yoziladi: ro'yxatda bo'lsa o'shani oladi, bo'lmasa yangisini yaratadi
    specialty_name = forms.CharField(
        label="Mutaxassislik", max_length=100,
        widget=forms.TextInput(attrs={"list": "specialty-list", "autocomplete": "off",
                                      "placeholder": "Masalan: Nevrolog, LOR, Ginekolog..."}),
        help_text="Ro'yxatdan tanlang yoki yangisini yozing — yangi mutaxassislik avtomatik qo'shiladi.",
    )
    work_days = forms.MultipleChoiceField(
        label="Ish kunlari", choices=WEEKDAY_CHOICES, widget=forms.CheckboxSelectMultiple
    )

    field_order = ["full_name", "specialty_name"]

    class Meta:
        model = Doctor
        fields = ["full_name", "experience_years", "about", "slot_minutes", "work_start", "work_end",
                  "lunch_start", "lunch_end", "work_days", "active"]
        widgets = {
            "about": forms.Textarea(attrs={"rows": 3, "maxlength": 600,
                                           "placeholder": "Masalan: kattalar va bolalar tish davolash, implant. O'zbek va rus tilida."}),
            "experience_years": forms.NumberInput(attrs={"min": 0, "max": 70}),
            "work_start": TimeInput(), "work_end": TimeInput(),
            "lunch_start": TimeInput(), "lunch_end": TimeInput(),
            "slot_minutes": forms.NumberInput(attrs={"min": 5, "max": 240, "step": 5}),
        }
        help_texts = {
            "slot_minutes": "Bitta bemorga taxminan qancha vaqt ketadi. Masalan 20 daqiqa bo'lsa, soatiga 3 bemor yoziladi.",
            "lunch_start": "Tushlik bo'lmasa, ikkalasini bo'sh qoldiring.",
        }

    def __init__(self, *args, clinic, **kwargs):
        super().__init__(*args, **kwargs)
        self.clinic = clinic
        self.specialty_names = list(Specialty.objects.filter(clinic=clinic).values_list("name", flat=True))
        if self.instance and self.instance.pk:
            self.initial["work_days"] = [str(d) for d in sorted(self.instance.workdays)]
            self.initial["specialty_name"] = self.instance.specialty.name
        elif not self.is_bound:
            self.initial.setdefault("work_days", ["0", "1", "2", "3", "4", "5"])

    def clean_specialty_name(self):
        name = " ".join(self.cleaned_data["specialty_name"].split())
        if len(name) < 2:
            raise forms.ValidationError("Mutaxassislik nomini yozing.")
        return name[:1].upper() + name[1:]

    def save(self, commit=True):
        name = self.cleaned_data["specialty_name"]
        spec = Specialty.objects.filter(clinic=self.clinic, name__iexact=name).first()
        if spec is None:
            spec = Specialty.objects.create(clinic=self.clinic, name=name, required_docs=DEFAULT_DOCS)
            self.created_specialty = spec
        self.instance.specialty = spec
        return super().save(commit)

    def clean_work_days(self):
        return ",".join(sorted(self.cleaned_data["work_days"]))

    def clean_slot_minutes(self):
        m = self.cleaned_data["slot_minutes"]
        if not 5 <= m <= 240:
            raise forms.ValidationError("5 dan 240 daqiqagacha bo'lishi kerak.")
        return m

    def clean(self):
        c = super().clean()
        ws, we = c.get("work_start"), c.get("work_end")
        ls, le = c.get("lunch_start"), c.get("lunch_end")
        if ws and we and ws >= we:
            self.add_error("work_end", "Ish tugashi boshlanishidan keyin bo'lishi kerak.")
        if bool(ls) != bool(le):
            self.add_error("lunch_end", "Tushlikning boshlanishi va tugashini birga kiriting (yoki ikkalasini bo'sh qoldiring).")
        elif ls and le:
            if ls >= le:
                self.add_error("lunch_end", "Tushlik tugashi boshlanishidan keyin bo'lishi kerak.")
            elif ws and we and not (ws <= ls and le <= we):
                self.add_error("lunch_start", "Tushlik ish vaqti ichida bo'lishi kerak.")
        m = c.get("slot_minutes")
        if ws and we and m and (we.hour * 60 + we.minute) - (ws.hour * 60 + ws.minute) < m:
            self.add_error("slot_minutes", "Ish vaqti bitta qabulga ham yetmaydi.")
        return c


class DoctorSelfForm(DoctorForm):
    """Shifokor o'z ma'lumotini o'zi to'ldiradi. Mutaxassislik va faollikni faqat klinika admini o'zgartiradi."""

    specialty_name = None  # meros formadan olib tashlanadi

    class Meta(DoctorForm.Meta):
        fields = ["full_name", "experience_years", "about", "slot_minutes", "work_start", "work_end",
                  "lunch_start", "lunch_end", "work_days"]

    def __init__(self, *args, **kwargs):
        forms.ModelForm.__init__(self, *args, **kwargs)
        if self.instance and self.instance.pk:
            self.initial["work_days"] = [str(d) for d in sorted(self.instance.workdays)]

    def save(self, commit=True):
        return forms.ModelForm.save(self, commit)


class DoctorAccessForm(forms.Form):
    username = forms.CharField(
        label="Shifokor logini", max_length=150, min_length=3,
        help_text="Lotin harf va raqam. Parol avtomatik yaratiladi va bir marta ko'rsatiladi.")

    def clean_username(self):
        from django.contrib.auth import get_user_model
        import re
        u = self.cleaned_data["username"].strip().lower()
        if not re.fullmatch(r"[a-z0-9_.-]{3,150}", u):
            raise forms.ValidationError("Faqat lotin harf, raqam, '.', '_' va '-'.")
        if get_user_model().objects.filter(username__iexact=u).exists():
            raise forms.ValidationError("Bu login band. Boshqasini yozing.")
        return u


class SpecialtyForm(forms.ModelForm):
    def __init__(self, *args, clinic, **kwargs):
        super().__init__(*args, **kwargs)
        self.clinic = clinic
        self.instance.clinic = clinic

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        qs = Specialty.objects.filter(clinic=self.clinic, name__iexact=name).exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("Bu mutaxassislik allaqachon bor.")
        return name

    class Meta:
        model = Specialty
        fields = ["name", "required_docs"]
        widgets = {"required_docs": forms.Textarea(attrs={"rows": 4, "placeholder": "- Pasport yoki ID karta\n- ..."})}
        help_texts = {"required_docs": "Bot bemorga shu ro'yxatni aytadi. Har qatorni '- ' bilan boshlang."}
