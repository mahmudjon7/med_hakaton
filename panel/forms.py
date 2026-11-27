from django import forms

from core.models import WEEKDAY_CHOICES, Doctor, Specialty


class TimeInput(forms.TimeInput):
    input_type = "time"

    def __init__(self, **kw):
        super().__init__(format="%H:%M", **kw)


class DoctorForm(forms.ModelForm):
    work_days = forms.MultipleChoiceField(
        label="Ish kunlari", choices=WEEKDAY_CHOICES, widget=forms.CheckboxSelectMultiple
    )

    class Meta:
        model = Doctor
        fields = ["full_name", "specialty", "slot_minutes", "work_start", "work_end",
                  "lunch_start", "lunch_end", "work_days", "active"]
        widgets = {
            "work_start": TimeInput(), "work_end": TimeInput(),
            "lunch_start": TimeInput(), "lunch_end": TimeInput(),
            "slot_minutes": forms.NumberInput(attrs={"min": 5, "max": 240, "step": 5}),
        }
        help_texts = {
            "slot_minutes": "Bitta bemorga taxminan qancha vaqt ketadi. Masalan 20 daqiqa bo'lsa, soatiga 3 bemor yoziladi.",
            "lunch_start": "Tushlik bo'lmasa, ikkalasini bo'sh qoldiring.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.initial["work_days"] = [str(d) for d in sorted(self.instance.workdays)]
        elif not self.is_bound:
            self.initial.setdefault("work_days", ["0", "1", "2", "3", "4", "5"])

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


class SpecialtyForm(forms.ModelForm):
    class Meta:
        model = Specialty
        fields = ["name", "required_docs"]
        widgets = {"required_docs": forms.Textarea(attrs={"rows": 4, "placeholder": "- Pasport yoki ID karta\n- ..."})}
        help_texts = {"required_docs": "Bot bemorga shu ro'yxatni aytadi. Har qatorni '- ' bilan boshlang."}
