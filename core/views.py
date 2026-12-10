import json, re, hmac, hashlib, time
from datetime import timedelta
from functools import wraps
from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db.models import Sum, Count
from django.http import JsonResponse, HttpResponseForbidden, Http404
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST
from .models import Profile, Lesson, Participation, Event, new_class_code

ROLES = {"teacher": "Преподаватель", "student": "Студент"}
PIN_STEP = 60
NAME_RE = re.compile(r"^[\w.\-]{1,40}$")

def role_of(u):
    p = Profile.objects.filter(user=u).first()
    return p.role if p else ("teacher" if u.is_staff else "student")

def only(role):
    def deco(f):
        @wraps(f)
        @login_required
        def w(request, *a, **k):
            if role_of(request.user) != role:
                return HttpResponseForbidden("Эта страница доступна только для роли: " + ROLES[role])
            return f(request, *a, **k)
        return w
    return deco
teacher_only, student_only = only("teacher"), only("student")

def fullname(u): return f"{u.last_name} {u.first_name}".strip() or u.username

def pin_at(l, w):
    h = hmac.new((settings.SECRET_KEY + l.secret).encode(), str(w).encode(), hashlib.sha256).hexdigest()
    return f"{int(h[:8], 16) % 1000000:06d}"
def current_pin(l):
    t = time.time(); return pin_at(l, int(t // PIN_STEP)), PIN_STEP - int(t % PIN_STEP)
def find_lesson(pin):
    w = int(time.time() // PIN_STEP)
    for l in Lesson.objects.filter(is_active=True, created__gte=timezone.now() - timedelta(hours=6)):
        if pin in (pin_at(l, w), pin_at(l, w - 1)): return l

def clean_files(d, limit=12):
    out = {}
    if isinstance(d, dict):
        for k, v in list(d.items())[:limit]:
            if isinstance(k, str) and NAME_RE.match(k) and isinstance(v, str): out[k] = v[:50000]
    return out

def bonus_for(place): return settings.SPEED_BONUS.get(place or 0, 0)

def score(p):
    """Баллы за занятие: фиксированные за участие плюс бонус первым трём."""
    p.points = settings.LESSON_POINTS + bonus_for(p.place)

ONLINE_SECONDS = 120   # студент копирует код в другом окне, вкладка в фоне пингует редко

def timer_info(l):
    if not l.timer_end: return None
    return {"remaining": max(0, int((l.timer_end - timezone.now()).total_seconds())), "total": l.timer_total, "end": int(l.timer_end.timestamp())}

def standings(year):
    qs = (Participation.objects.filter(finished_at__isnull=False, lesson__created__year=year)
          .values("student_id", "student__username", "student__first_name", "student__last_name")
          .annotate(points=Sum("points"), n=Count("id")).order_by("-points", "student__username"))
    rows = list(qs)
    for i, r in enumerate(rows, 1):
        r["rank"] = i; r["level"] = level_info(r["points"])["name"]
        r["name"] = f'{r["student__last_name"]} {r["student__first_name"]}'.strip() or r["student__username"]
    return rows

def level_info(points):
    cur, nxt = settings.LEVELS[0], None
    for i, (t, n) in enumerate(settings.LEVELS):
        if points >= t:
            cur = (t, n); nxt = settings.LEVELS[i + 1] if i + 1 < len(settings.LEVELS) else None
    prog = 100 if not nxt else int((points - cur[0]) * 100 / (nxt[0] - cur[0]))
    return {"name": cur[1], "next_name": nxt[1] if nxt else None, "need": (nxt[0] - points) if nxt else 0, "progress": prog}

def find_users(first, last, role):
    f, l = first.strip().casefold(), last.strip().casefold()
    return [u for u in User.objects.filter(first_name__isnull=False) if u.first_name.casefold() == f and u.last_name.casefold() == l and role_of(u) == role]

def make_username(first, last):
    base = re.sub(r"\W+", "", f"{last}{first}".lower()) or "user"; u, i = base, 1
    while User.objects.filter(username=u).exists(): i += 1; u = f"{base}{i}"
    return u

# ---------- вход / регистрация ----------
class LoginForm(forms.Form):
    first_name = forms.CharField(label="Имя", max_length=60)
    last_name = forms.CharField(label="Фамилия", max_length=60)
    password = forms.CharField(label="Пароль", widget=forms.PasswordInput)
    class_code = forms.CharField(label="Код класса", max_length=8, required=False, help_text="Его даёт преподаватель. Можно ввести позже на своей доске.")
    teacher_code = forms.CharField(label="Код преподавателя", max_length=60, required=False, widget=forms.PasswordInput,
                                   help_text="Нужен только при первой регистрации преподавателя.")
    def __init__(self, *a, role="student", **k):
        super().__init__(*a, **k)
        if role != "student": del self.fields["class_code"]
        if role != "teacher": del self.fields["teacher_code"]
def link_class(user, teacher_profile):
    pr = Profile.objects.get_or_create(user=user, defaults={"role": "student"})[0]
    if not pr.teacher_id: pr.teacher = teacher_profile.user; pr.save()
def landing(request): return render(request, "core/landing.html")

def login_view(request, role):
    """Одна форма: имя, фамилия, пароль. Нет аккаунта: он создаётся сам. Студент может сразу ввести код класса."""
    if role not in ROLES: raise Http404
    form = LoginForm(request.POST or None, role=role)
    if request.method == "POST" and form.is_valid():
        c = form.cleaned_data; f, l, pw = c["first_name"].strip().title(), c["last_name"].strip().title(), c["password"]
        other = "student" if role == "teacher" else "teacher"
        code = (c.get("class_code") or "").strip().upper()
        cls = Profile.objects.filter(role="teacher", class_code=code).first() if code else None
        same = find_users(f, l, role)
        if code and not cls:
            form.add_error("class_code", "Такого класса нет. Проверьте код.")
        elif same:
            u = next((u for u in same if u.check_password(pw)), None)
            if u:
                if cls: link_class(u, cls)
                login(request, u); return redirect("home")
            form.add_error("password", "Неверный пароль. Если вы здесь впервые, проверьте имя и фамилию: возможно, такой человек уже есть.")
        elif find_users(f, l, other):
            form.add_error(None, f"Под этим именем уже есть аккаунт «{ROLES[other]}». Вернитесь на главную и выберите другую роль.")
        elif len(pw) < 4:
            form.add_error("password", "Придумайте пароль не короче 4 символов.")
        elif role == "teacher" and not hmac.compare_digest(c.get("teacher_code") or "", settings.TEACHER_CODE):
            form.add_error("teacher_code", "Неверный код преподавателя.")
        else:
            u = User.objects.create_user(make_username(f, l), password=pw, first_name=f, last_name=l)
            tp = Profile.objects.filter(role="teacher")
            teacher = cls.user if cls else (tp.first().user if role == "student" and tp.count() == 1 else None)
            Profile.objects.create(user=u, role=role, teacher=teacher)
            login(request, u); return redirect("home")
    return render(request, "core/auth.html", {"form": form, "r": role, "rname": ROLES[role]})

# ---------- кабинеты ----------
@login_required
def home(request):
    if role_of(request.user) == "teacher":
        pr = Profile.objects.get_or_create(user=request.user, defaults={"role": "teacher"})[0]
        if not pr.class_code:
            while True:
                code = new_class_code()
                if not Profile.objects.filter(class_code=code).exists(): break
            pr.class_code = code; pr.save()
        return render(request, "core/teacher_home.html", {"lessons": Lesson.objects.filter(teacher=request.user).order_by("-created"), "class_code": pr.class_code})
    year = timezone.now().year; st = standings(year)
    me = next((r for r in st if r["student_id"] == request.user.id), None); pts = me["points"] if me else 0
    pr = Profile.objects.get_or_create(user=request.user, defaults={"role": "student"})[0]
    recent = Participation.objects.filter(student=request.user, finished_at__isnull=False).select_related("lesson").order_by("-finished_at")[:5]
    return render(request, "core/student_home.html", {"year": year, "me": me, "pts": pts, "lv": level_info(pts),
        "recent": recent, "cls_teacher": fullname(pr.teacher) if pr.teacher else "",
        "cert_ok": pts >= settings.CERT_POINTS or (me and me["rank"] <= 3 and pts > 0), "cert_points": settings.CERT_POINTS})

@student_only
@require_POST
def join_class(request):
    t = Profile.objects.filter(role="teacher", class_code=request.POST.get("code", "").strip().upper()).first()
    if t:
        pr = Profile.objects.get_or_create(user=request.user, defaults={"role": "student"})[0]; pr.teacher = t.user; pr.save()
    else: messages.error(request, "Такого класса нет.")
    return redirect("home")

@login_required
def rating(request):
    year = int(request.GET.get("year") or timezone.now().year)
    years = sorted({d.year for d in Lesson.objects.dates("created", "year")} | {timezone.now().year}, reverse=True)
    st = standings(year)
    return render(request, "core/rating.html", {"rows": st, "top": st[:3], "year": year, "years": years, "prizes": settings.PRIZES})

@student_only
def certificate(request):
    year = timezone.now().year
    me = next((r for r in standings(year) if r["student_id"] == request.user.id), None)
    if not me or not (me["points"] >= settings.CERT_POINTS or me["rank"] <= 3):
        messages.error(request, f"Сертификат откроется после {settings.CERT_POINTS} баллов."); return redirect("home")
    return render(request, "core/certificate.html", {"me": me, "year": year})

# ---------- занятия ----------
@student_only
@require_POST
def join(request):
    l = find_lesson(request.POST.get("pin", "").strip())
    if l:
        pr = Profile.objects.get_or_create(user=request.user, defaults={"role": "student"})[0]
        if not pr.teacher_id: pr.teacher = l.teacher; pr.save()
        Participation.objects.get_or_create(lesson=l, student=request.user)
        return redirect("student_lesson", pk=l.pk)
    messages.error(request, "PIN неверный или устарел: он меняется каждую минуту. Посмотрите актуальный на экране преподавателя.")
    return redirect("home")

@student_only
def student_lesson(request, pk):
    l = get_object_or_404(Lesson, pk=pk); p = get_object_or_404(Participation, lesson=l, student=request.user)
    if not l.is_active and not p.finished_at: return redirect("home")
    return render(request, "core/student_lesson.html", {"lesson": l, "part": p})

@teacher_only
@require_POST
def lesson_new(request):
    l = Lesson.objects.create(teacher=request.user, title=request.POST.get("title") or "Новое занятие")
    return redirect("lesson_live", pk=l.pk)

@teacher_only
def lesson_live(request, pk): return render(request, "core/lesson_live.html", {"lesson": get_object_or_404(Lesson, pk=pk, teacher=request.user)})
@teacher_only
def lesson_report(request, pk): return render(request, "core/lesson_report.html", {"lesson": get_object_or_404(Lesson, pk=pk, teacher=request.user)})

@login_required
def api_ping(request): return JsonResponse({"ok": True})

def is_online(profile, now): return bool(profile.last_seen and (now - profile.last_seen).total_seconds() < ONLINE_SECONDS)

@teacher_only
def api_roster(request):
    now = timezone.now()
    rows = [{"uid": p.user_id, "name": fullname(p.user), "online": is_online(p, now)}
            for p in Profile.objects.filter(teacher=request.user, role="student").select_related("user")]
    return JsonResponse({"students": sorted(rows, key=lambda r: r["name"])})

@teacher_only
@require_POST
def api_roster_remove(request):
    uid = json.loads(request.body or b"{}").get("uid")
    Profile.objects.filter(role="student", teacher=request.user, user_id=uid).update(teacher=None)
    return JsonResponse({"ok": True})

@teacher_only
def api_state(request, pk):
    """Список класса = студенты, привязанные к преподавателю по коду класса, плюс все, кто вошёл в это занятие.
    Кто есть в списке, но не вошёл в занятие, считается «не заходил»."""
    l = get_object_or_404(Lesson, pk=pk, teacher=request.user); now = timezone.now()
    parts = {p.student_id: p for p in l.parts.select_related("student")}
    roster = {pr.user_id: pr for pr in Profile.objects.filter(teacher=request.user, role="student").select_related("user")}
    for pr in Profile.objects.filter(user_id__in=list(parts)).select_related("user"): roster.setdefault(pr.user_id, pr)
    rows = []
    for uid, pr in roster.items():
        o = is_online(pr, now); p = parts.get(uid)
        base = {"uid": uid, "name": fullname(pr.user), "online": o}
        if p: rows.append({**base, "id": p.id, "status": p.live_status(), "help": p.help_requested, "points": p.points, "place": p.place})
        else: rows.append({**base, "id": None, "status": "waiting" if o else "absent", "help": False, "points": 0, "place": None})
    pin, ttl = current_pin(l)
    return JsonResponse({"students": sorted(rows, key=lambda r: r["name"]), "pin": pin, "ttl": ttl, "timer": timer_info(l), "active": l.is_active})

@teacher_only
@require_POST
def api_ctl(request, pk):
    l = get_object_or_404(Lesson, pk=pk, teacher=request.user); d = json.loads(request.body or b"{}"); a = d.get("action")
    if a == "files":
        f = clean_files(d.get("files"))
        if f: l.files = f
    elif a == "broadcast": l.bc_id += 1; l.bc_text = str(d.get("text", ""))[:200]
    elif a == "timer":
        m = float(d.get("minutes") or 0)
        if 0 < m <= 240: l.timer_total = int(m * 60); l.timer_end = timezone.now() + timedelta(seconds=l.timer_total)
    elif a == "timer_stop": l.timer_end = None
    elif a == "close": l.is_active = False
    l.save(); return JsonResponse({"ok": True})

def sync_payload(p):
    l = p.lesson
    return {"files": l.files, "active": l.is_active, "bc": {"id": l.bc_id, "text": l.bc_text}, "timer": timer_info(l)}

@student_only
@require_POST
def api_sync(request, pk):
    p = get_object_or_404(Participation, lesson_id=pk, student=request.user)
    if p.finished_at: return JsonResponse(sync_payload(p))
    d = json.loads(request.body or b"{}")
    p.state = "active"; p.last_seen = timezone.now(); p.help_requested = bool(d.get("help"))
    p.save(); return JsonResponse(sync_payload(p))

@student_only
@require_POST
def api_finish(request, pk):
    p = get_object_or_404(Participation, lesson_id=pk, student=request.user)
    if not p.finished_at:
        p.place = Participation.objects.filter(lesson=p.lesson, finished_at__isnull=False).count() + 1
        score(p); p.finished_at = timezone.now(); p.help_requested = False; p.save()
    return JsonResponse({"points": p.points, "place": p.place, "bonus": bonus_for(p.place)})
