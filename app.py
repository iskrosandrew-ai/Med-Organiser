"""تيتا حبيبتنا — Family Medication Tracker Web App (Plotly Dash)."""

from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta

from dash import ALL, Dash, Input, Output, State, ctx, dcc, html, no_update
from dotenv import load_dotenv

import db
from verses import get_daily_verse

load_dotenv()

APP_PASSWORD = os.getenv("APP_PASSWORD", "Teta2027")
SECRET_KEY = os.getenv("SECRET_KEY", "teta-habibetna-secret-2027")

db.init_db()

ARABIC_WEEKDAYS = {
    0: "الإثنين",
    1: "الثلاثاء",
    2: "الأربعاء",
    3: "الخميس",
    4: "الجمعة",
    5: "السبت",
    6: "الأحد",
}

ARABIC_MONTHS = {
    1: "يناير",
    2: "فبراير",
    3: "مارس",
    4: "أبريل",
    5: "مايو",
    6: "يونيو",
    7: "يوليو",
    8: "أغسطس",
    9: "سبتمبر",
    10: "أكتوبر",
    11: "نوفمبر",
    12: "ديسمبر",
}


def format_arabic_date_full(d: date) -> str:
    """Format a date as 'الجمعة، 11 ديسمبر 2026'."""
    weekday = ARABIC_WEEKDAYS[d.weekday()]
    month = ARABIC_MONTHS[d.month]
    return f"{weekday}، {d.day} {month} {d.year}"


def format_time_ar(hhmm: str) -> str:
    """Format 24h HH:MM into 12h Arabic string like '08:00 ص' or '02:30 م'."""
    try:
        hh, mm = map(int, hhmm.split(":"))
    except Exception:
        return hhmm
    suffix = "ص" if hh < 12 else "م"
    display_h = hh % 12
    if display_h == 0:
        display_h = 12
    return f"{display_h:02d}:{mm:02d} {suffix}"


def format_schedule_summary(med: dict) -> str:
    """Return a concise Arabic description of a medicine's schedule."""
    if med["schedule_type"] == "interval":
        hours = med["interval_hours"]
        hours_str = int(hours) if float(hours).is_integer() else hours
        return (
            f"{med['times_per_day']} مرات يومياً • "
            f"كل {hours_str} ساعات • "
            f"يبدأ {format_time_ar(med['start_time'])}"
        )
    return f"{len(med['times'])} أوقات محددة يومياً"


dash_app = Dash(
    __name__,
    assets_folder=os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets"),
    suppress_callback_exceptions=True,
    title="تيتا حبيبتنا",
    meta_tags=[
        {
            "name": "viewport",
            "content": "width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no",
        },
        {"name": "theme-color", "content": "#1f6f66"},
    ],
)
server = dash_app.server
app = server
server.secret_key = SECRET_KEY

dash_app.index_string = """<!DOCTYPE html>
<html lang="ar" dir="rtl">
    <head>
        {%metas%}
        <title>{%title%}</title>
        {%favicon%}
        <link rel="preconnect" href="https://fonts.googleapis.com">
        <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
        <link href="https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700;800&display=swap" rel="stylesheet">
        {%css%}
    </head>
    <body>
        {%app_entry%}
        <footer>
            {%config%}
            {%scripts%}
            {%renderer%}
        </footer>
    </body>
</html>
"""


def build_login_view() -> html.Div:
    """Render the shared-password family login screen."""
    return html.Div(
        className="login-page",
        children=[
            html.Div(
                className="login-card",
                children=[
                    html.Div("💚", className="login-logo"),
                    html.H1("تيتا حبيبتنا", className="login-title"),
                    html.P(
                        "جدول متابعة أدوية تيتا اليومي للعائلة",
                        className="login-subtitle",
                    ),
                    html.Div(
                        className="form-group",
                        children=[
                            html.Label("كلمة المرور المشتركة", className="form-label"),
                            dcc.Input(
                                id="login-password-input",
                                type="password",
                                placeholder="أدخل كلمة المرور",
                                className="text-input",
                                n_submit=0,
                            ),
                        ],
                    ),
                    html.Div(
                        className="form-group",
                        children=[
                            html.Label(
                                "اسمك (اختياري - لمعرفة من أعطى الجرعة)",
                                className="form-label",
                            ),
                            dcc.Input(
                                id="login-name-input",
                                type="text",
                                placeholder="مثلاً: أندرو، ماما، تيتا...",
                                className="text-input",
                                n_submit=0,
                            ),
                        ],
                    ),
                    html.Div(id="login-error-msg", className="error-msg"),
                    html.Button(
                        "دخول",
                        id="login-submit-btn",
                        n_clicks=0,
                        className="btn btn-primary btn-block",
                    ),
                ],
            )
        ],
    )


def build_main_shell(user_name: str, active_tab: str) -> html.Div:
    """Render the authenticated application shell with header and top tabs."""
    greeting = f"أهلاً {user_name}" if user_name else "متابعة العائلة"
    initial_content = (
        build_medicines_tab(None, None)
        if active_tab == "medicines"
        else build_calendar_tab(date.today().isoformat(), 0)
    )
    return html.Div(
        className="app-shell",
        children=[
            html.Header(
                className="top-header",
                children=[
                    html.Div(
                        className="header-brand",
                        children=[
                            html.Span("💚", className="brand-icon"),
                            html.Div(
                                children=[
                                    html.H1("تيتا حبيبتنا", className="brand-title"),
                                    html.Span(greeting, className="brand-subtitle"),
                                ]
                            ),
                        ],
                    ),
                    html.Button(
                        "خروج",
                        id="logout-btn",
                        n_clicks=0,
                        className="btn-logout",
                    ),
                ],
            ),
            html.Nav(
                className="top-tabs",
                children=[
                    html.Button(
                        "📅 جدول الأدوية",
                        id="tab-btn-calendar",
                        n_clicks=0,
                        className=f"tab-btn {'tab-btn-active' if active_tab == 'calendar' else ''}",
                    ),
                    html.Button(
                        "💊 تعديل الأدوية",
                        id="tab-btn-medicines",
                        n_clicks=0,
                        className=f"tab-btn {'tab-btn-active' if active_tab == 'medicines' else ''}",
                    ),
                ],
            ),
            html.Main(
                id="tab-content-container",
                className="main-content",
                children=initial_content,
            ),
        ],
    )


def build_calendar_tab(selected_date_str: str, week_offset: int) -> html.Div:
    """Render the Bible verse banner, clickable calendar bar, and day dose rows."""
    today = date.today()
    try:
        selected_d = date.fromisoformat(selected_date_str)
    except Exception:
        selected_d = today
        selected_date_str = today.isoformat()

    verse_text, verse_ref = get_daily_verse(selected_d)

    # 7-day window starting 2 days before today + week_offset * 7
    start_d = today + timedelta(days=week_offset * 7 - 2)
    day_pills = []
    for i in range(7):
        d = start_d + timedelta(days=i)
        d_iso = d.isoformat()
        is_selected = d_iso == selected_date_str
        is_today = d == today
        classes = "day-pill"
        if is_selected:
            classes += " day-pill-selected"
        if is_today:
            classes += " day-pill-today"

        day_pills.append(
            html.Button(
                id={"type": "day-pill-btn", "date": d_iso},
                n_clicks=0,
                className=classes,
                children=[
                    html.Span(ARABIC_WEEKDAYS[d.weekday()], className="pill-weekday"),
                    html.Span(str(d.day), className="pill-daynum"),
                    html.Span(ARABIC_MONTHS[d.month], className="pill-month"),
                    html.Span("اليوم", className="pill-today-tag") if is_today else None,
                ],
            )
        )

    schedule = db.get_day_schedule(selected_date_str)
    total_doses = len(schedule)
    given_doses = sum(1 for item in schedule if item["given"])
    pct = int((given_doses / total_doses) * 100) if total_doses > 0 else 0

    is_viewing_today = selected_d == today
    now_hhmm = datetime.now().strftime("%H:%M")
    next_dose_key: tuple[int, str] | None = None
    if is_viewing_today:
        pending = [item for item in schedule if not item["given"]]
        if pending:
            upcoming = [item for item in pending if item["scheduled_time"] >= now_hhmm]
            target = upcoming[0] if upcoming else pending[0]
            next_dose_key = (target["medicine_id"], target["scheduled_time"])

    if is_viewing_today:
        day_context_badge = html.Span("📍 اليوم", className="day-context-badge day-context-today")
    elif selected_d < today:
        day_context_badge = html.Span("◀ يوم سابق", className="day-context-badge day-context-past")
    else:
        day_context_badge = html.Span("▶ يوم قادم", className="day-context-badge day-context-future")

    all_done_banner = (
        html.Div(
            "🎉 تم إعطاء جميع جرعات هذا اليوم بنجاح!",
            className="all-done-banner",
        )
        if (total_doses > 0 and given_doses == total_doses)
        else None
    )

    if total_doses == 0:
        dose_list_children = [
            html.Div(
                className="empty-state",
                children=[
                    html.Div("💊", className="empty-icon"),
                    html.P("لا توجد أدوية مضافة بعد.", className="empty-text"),
                    html.Button(
                        "إضافة دواء الآن",
                        id={"type": "goto-medicines-btn", "idx": 0},
                        n_clicks=0,
                        className="btn btn-primary",
                    ),
                ],
            )
        ]
    else:
        dose_list_children = []
        for item in schedule:
            dose_payload = json.dumps(
                {
                    "medicine_id": item["medicine_id"],
                    "dose_date": item["dose_date"],
                    "scheduled_time": item["scheduled_time"],
                    "medicine_name": item["medicine_name"],
                    "target_given": not item["given"],
                }
            )
            note_payload = json.dumps(
                {
                    "medicine_id": item["medicine_id"],
                    "dose_date": item["dose_date"],
                    "scheduled_time": item["scheduled_time"],
                    "medicine_name": item["medicine_name"],
                    "note": item["note"],
                }
            )
            is_next_dose = (
                next_dose_key is not None
                and (item["medicine_id"], item["scheduled_time"]) == next_dose_key
            )
            row_cls = "dose-row dose-row-given" if item["given"] else "dose-row"
            if is_next_dose:
                row_cls += " dose-row-next"
            check_cls = "check-btn check-btn-given" if item["given"] else "check-btn"
            check_icon = "✓" if item["given"] else "○"

            next_badge = None
            if is_next_dose:
                next_label = "⏰ مستحقة الآن" if item["scheduled_time"] <= now_hhmm else "⏰ الجرعة القادمة"
                next_badge = html.Span(next_label, className="next-dose-pill")

            status_meta = []
            if item["given"]:
                given_info = f"تم الإعطاء {format_time_ar(item['given_at'])}" if item["given_at"] else "تم الإعطاء"
                if item["given_by"]:
                    given_info += f" • بواسطة {item['given_by']}"
                status_meta.append(html.Span(given_info, className="dose-given-meta"))

            if item["dosage_note"]:
                status_meta.append(html.Span(item["dosage_note"], className="dose-subnote"))

            has_note = bool(item["note"].strip())
            note_btn_cls = "note-btn note-btn-active" if has_note else "note-btn"

            dose_list_children.append(
                html.Div(
                    className=row_cls,
                    children=[
                        html.Button(
                            check_icon,
                            id={"type": "dose-check-btn", "payload": dose_payload},
                            n_clicks=0,
                            className=check_cls,
                            title="تحديد الجرعة كمعطاة",
                            **{"aria-label": "تحديد الجرعة كمعطاة"},
                        ),
                        html.Div(
                            className="dose-info",
                            children=[
                                html.Div(
                                    className="dose-top-line",
                                    children=[
                                        html.Span(
                                            format_time_ar(item["scheduled_time"]),
                                            className="dose-time-badge",
                                        ),
                                        html.Span(
                                            item["medicine_name"],
                                            dir="ltr",
                                            className="med-name-ltr",
                                        ),
                                        next_badge,
                                    ],
                                ),
                                html.Div(status_meta, className="dose-meta-line")
                                if status_meta
                                else None,
                                html.Div(
                                    f"📝 {item['note']}",
                                    className="dose-note-preview",
                                )
                                if has_note
                                else None,
                            ],
                        ),
                        html.Button(
                            "📝",
                            id={"type": "dose-note-btn", "payload": note_payload},
                            n_clicks=0,
                            className=note_btn_cls,
                            title="إضافة أو تعديل ملاحظة",
                            **{"aria-label": "إضافة أو تعديل ملاحظة"},
                        ),
                    ],
                )
            )

    return html.Div(
        className="calendar-tab",
        children=[
            html.Div(
                className="verse-card",
                children=[
                    html.Div("✨ آية اليوم", className="verse-label"),
                    html.Blockquote(f"«{verse_text}»", className="verse-text"),
                    html.Div(verse_ref, className="verse-ref"),
                ],
            ),
            html.Div(
                className="calendar-bar-card",
                children=[
                    html.Div(
                        className="calendar-nav-row",
                        children=[
                            html.Button(
                                "‹ السابق",
                                id="cal-prev-week-btn",
                                n_clicks=0,
                                className="cal-nav-btn",
                            ),
                            html.Button(
                                "📍 العودة لليوم" if (not is_viewing_today or week_offset != 0) else "📍 اليوم",
                                id="cal-today-btn",
                                n_clicks=0,
                                className=(
                                    "cal-today-btn cal-today-btn-highlight"
                                    if (not is_viewing_today or week_offset != 0)
                                    else "cal-today-btn"
                                ),
                            ),
                            html.Button(
                                "التالي ›",
                                id="cal-next-week-btn",
                                n_clicks=0,
                                className="cal-nav-btn",
                            ),
                        ],
                    ),
                    html.Div(day_pills, className="days-strip"),
                ],
            ),
            html.Div(
                className="day-header-card",
                children=[
                    html.Div(
                        className="day-header-top",
                        children=[
                            html.Div(
                                className="day-title-wrap",
                                children=[
                                    html.H2(
                                        format_arabic_date_full(selected_d),
                                        className="selected-day-title",
                                    ),
                                    day_context_badge,
                                ],
                            ),
                            html.Span(
                                f"{given_doses} / {total_doses} جرعات",
                                className="progress-badge",
                            ),
                        ],
                    ),
                    html.Div(
                        className="progress-track",
                        children=[
                            html.Div(
                                className="progress-fill",
                                style={"width": f"{pct}%"},
                            )
                        ],
                    ),
                    all_done_banner,
                ],
            ),
            html.Div(dose_list_children, className="dose-list"),
        ],
    )


def build_medicines_tab(edit_med_id: int | None, delete_confirm_id: int | None) -> html.Div:
    """Render the medicine management tab (add/edit form + existing medicines list)."""
    editing_med = db.get_medicine(edit_med_id) if edit_med_id else None

    default_name = editing_med["name"] if editing_med else ""
    default_dosage = editing_med["dosage_note"] if editing_med else ""
    default_mode = editing_med["schedule_type"] if editing_med else "interval"
    default_tpd = editing_med["times_per_day"] if editing_med else 3
    default_interval = editing_med["interval_hours"] if editing_med else 8
    default_start = editing_med["start_time"] if editing_med else "08:00"
    default_specific = ", ".join(editing_med["times"]) if editing_med else "08:00, 14:00, 21:00"

    form_title = f"تعديل الدواء: {editing_med['name']}" if editing_med else "إضافة دواء جديد"

    medicines = db.list_medicines(active_only=True)
    db_warning = (
        html.Div(
            "⚠️ تنبيه: لم يتم ربط متغيرات Supabase على Vercel بعد (يتم الحفظ مؤقتاً فقط). تأكد من إضافة SUPABASE_URL و SUPABASE_KEY ثم عمل Redeploy.",
            className="error-msg",
        )
        if (os.getenv("VERCEL") and not db.use_supabase())
        else None
    )
    med_cards = []
    if not medicines:
        med_cards.append(
            html.Div(
                className="empty-state",
                children=[
                    html.Div("📋", className="empty-icon"),
                    html.P("لا توجد أدوية مسجلة حالياً. أضف أول دواء من النموذج أعلاه.", className="empty-text"),
                ],
            )
        )
    else:
        for med in medicines:
            is_confirming = delete_confirm_id == med["id"]
            times_badges = [
                html.Span(format_time_ar(t), className="time-chip") for t in med["times"]
            ]

            actions = (
                html.Div(
                    className="confirm-delete-row",
                    children=[
                        html.Span("متأكد من الحذف؟", className="confirm-text"),
                        html.Button(
                            "نعم، احذف",
                            id={"type": "med-delete-confirm-btn", "id": med["id"]},
                            n_clicks=0,
                            className="btn btn-danger btn-sm",
                        ),
                        html.Button(
                            "إلغاء",
                            id={"type": "med-delete-cancel-btn", "id": med["id"]},
                            n_clicks=0,
                            className="btn btn-secondary btn-sm",
                        ),
                    ],
                )
                if is_confirming
                else html.Div(
                    className="med-card-actions",
                    children=[
                        html.Button(
                            "✏️ تعديل",
                            id={"type": "med-edit-btn", "id": med["id"]},
                            n_clicks=0,
                            className="btn btn-secondary btn-sm",
                        ),
                        html.Button(
                            "🗑️ حذف",
                            id={"type": "med-delete-btn", "id": med["id"]},
                            n_clicks=0,
                            className="btn btn-danger-outline btn-sm",
                        ),
                    ],
                )
            )

            med_cards.append(
                html.Div(
                    className="med-card",
                    children=[
                        html.Div(
                            className="med-card-header",
                            children=[
                                html.Div(
                                    children=[
                                        html.Div(med["name"], dir="ltr", className="med-card-name"),
                                        html.Div(med["dosage_note"], className="med-card-dosage")
                                        if med["dosage_note"]
                                        else None,
                                    ]
                                ),
                                actions,
                            ],
                        ),
                        html.Div(format_schedule_summary(med), className="med-card-summary"),
                        html.Div(times_badges, className="time-chips-wrap"),
                    ],
                )
            )

    return html.Div(
        className="medicines-tab",
        children=[
            html.Div(
                className="form-card",
                children=[
                    db_warning,
                    html.H2(form_title, className="section-title"),
                    html.Div(
                        className="form-group",
                        children=[
                            html.Label("اسم الدواء (بالإنجليزي أو العربي)", className="form-label"),
                            dcc.Input(
                                id="med-name-input",
                                type="text",
                                value=default_name,
                                placeholder="مثال: Panadol Extra",
                                className="text-input",
                            ),
                        ],
                    ),
                    html.Div(
                        className="form-group",
                        children=[
                            html.Label("تفاصيل الجرعة (اختياري)", className="form-label"),
                            dcc.Input(
                                id="med-dosage-input",
                                type="text",
                                value=default_dosage,
                                placeholder="مثال: قرص واحد بعد الأكل",
                                className="text-input",
                            ),
                        ],
                    ),
                    html.Div(
                        className="form-group",
                        children=[
                            html.Label("نظام المواعيد", className="form-label"),
                            dcc.RadioItems(
                                id="med-mode-radio",
                                options=[
                                    {"label": " كل عدة ساعات (تلقائي)", "value": "interval"},
                                    {"label": " أوقات محددة باليوم", "value": "specific"},
                                ],
                                value=default_mode,
                                className="radio-group",
                                inputClassName="radio-input",
                                labelClassName="radio-label",
                            ),
                        ],
                    ),
                    html.Div(
                        id="interval-fields-wrap",
                        style={"display": "block" if default_mode == "interval" else "none"},
                        children=[
                            html.Div(
                                className="form-grid-3",
                                children=[
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            html.Label("عدد المرات باليوم", className="form-label"),
                                            dcc.Input(
                                                id="med-tpd-input",
                                                type="number",
                                                min=1,
                                                max=24,
                                                step=1,
                                                value=default_tpd,
                                                className="text-input",
                                            ),
                                        ],
                                    ),
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            html.Label("كل كام ساعة", className="form-label"),
                                            dcc.Input(
                                                id="med-interval-input",
                                                type="number",
                                                min=1,
                                                max=24,
                                                step=0.5,
                                                value=default_interval,
                                                className="text-input",
                                            ),
                                        ],
                                    ),
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            html.Label("يبدأ من الساعة", className="form-label"),
                                            dcc.Input(
                                                id="med-start-input",
                                                type="text",
                                                value=default_start,
                                                placeholder="08:00",
                                                className="text-input",
                                            ),
                                        ],
                                    ),
                                ],
                            ),
                        ],
                    ),
                    html.Div(
                        id="specific-fields-wrap",
                        style={"display": "block" if default_mode == "specific" else "none"},
                        children=[
                            html.Div(
                                className="form-group",
                                children=[
                                    html.Label(
                                        "أوقات الجرعات (بصيغة 24 ساعة مفصولة بفاصلة، مثال: 08:00, 14:00, 21:00)",
                                        className="form-label",
                                    ),
                                    dcc.Input(
                                        id="med-specific-input",
                                        type="text",
                                        value=default_specific,
                                        placeholder="08:00, 14:00, 21:00",
                                        className="text-input",
                                    ),
                                ],
                            )
                        ],
                    ),
                    html.Div(id="med-times-preview", className="times-preview-box"),
                    html.Div(id="med-form-feedback", className="form-feedback"),
                    html.Div(
                        className="form-actions",
                        children=[
                            html.Button(
                                "💾 حفظ التعديلات" if editing_med else "➕ إضافة الدواء",
                                id="med-save-btn",
                                n_clicks=0,
                                className="btn btn-primary",
                            ),
                            html.Button(
                                "إلغاء التعديل",
                                id="med-cancel-edit-btn",
                                n_clicks=0,
                                className="btn btn-secondary",
                                style={"display": "inline-block" if editing_med else "none"},
                            ),
                        ],
                    ),
                ],
            ),
            html.H2(f"الأدوية الحالية ({len(medicines)})", className="section-title list-title"),
            html.Div(med_cards, className="med-cards-list"),
        ],
    )


dash_app.layout = html.Div(
    children=[
        dcc.Store(id="auth-store", storage_type="local"),
        dcc.Store(id="selected-date-store", storage_type="memory", data=date.today().isoformat()),
        dcc.Store(id="week-offset-store", storage_type="memory", data=0),
        dcc.Store(id="active-tab-store", storage_type="memory", data="calendar"),
        dcc.Store(id="refresh-trigger", storage_type="memory", data=0),
        dcc.Store(id="note-modal-target", storage_type="memory", data=None),
        dcc.Store(id="edit-med-id-store", storage_type="memory", data=None),
        dcc.Store(id="delete-confirm-id-store", storage_type="memory", data=None),
        dcc.Interval(id="auto-refresh-interval", interval=15_000, n_intervals=0),
        html.Div(id="app-root"),
        html.Div(
            id="note-modal-backdrop",
            className="modal-backdrop",
            style={"display": "none"},
            children=[
                html.Div(
                    className="modal-card",
                    children=[
                        html.H3("ملاحظة على الجرعة", className="modal-title"),
                        html.Div(id="note-modal-subtitle", className="modal-subtitle"),
                        dcc.Textarea(
                            id="note-modal-textarea",
                            placeholder="اكتب أي ملاحظة هنا (مثلاً: أخذته بعد الغداء، نصف قرص...)",
                            className="textarea-input",
                        ),
                        html.Div(
                            className="modal-actions",
                            children=[
                                html.Button(
                                    "حفظ الملاحظة",
                                    id="note-save-btn",
                                    n_clicks=0,
                                    className="btn btn-primary",
                                ),
                                html.Button(
                                    "إغلاق",
                                    id="note-close-btn",
                                    n_clicks=0,
                                    className="btn btn-secondary",
                                ),
                            ],
                        ),
                    ],
                )
            ],
        ),
    ]
)


# ---------------------------------------------------------------------------
# Auth & Navigation Callbacks
# ---------------------------------------------------------------------------


@dash_app.callback(
    Output("app-root", "children"),
    Input("auth-store", "data"),
    Input("active-tab-store", "data"),
)
def render_root(auth_data, active_tab):
    """Render login screen or main authenticated shell."""
    if not auth_data or not auth_data.get("authenticated"):
        return build_login_view()
    return build_main_shell(auth_data.get("user_name", ""), active_tab or "calendar")


@dash_app.callback(
    Output("auth-store", "data"),
    Output("login-error-msg", "children"),
    Input("login-submit-btn", "n_clicks"),
    Input("login-password-input", "n_submit"),
    Input("login-name-input", "n_submit"),
    State("login-password-input", "value"),
    State("login-name-input", "value"),
    prevent_initial_call=True,
)
def handle_login(_clicks, _pw_sub, _name_sub, password, user_name):
    """Validate shared password and store auth state."""
    if not password or password.strip() != APP_PASSWORD:
        return no_update, "كلمة المرور غير صحيحة، حاول مرة أخرى."
    clean_name = (user_name or "").strip()
    return {"authenticated": True, "user_name": clean_name}, ""


@dash_app.callback(
    Output("auth-store", "data", allow_duplicate=True),
    Input("logout-btn", "n_clicks"),
    prevent_initial_call=True,
)
def handle_logout(n_clicks):
    """Log out the current user."""
    if not n_clicks:
        return no_update
    return {"authenticated": False, "user_name": ""}


@dash_app.callback(
    Output("active-tab-store", "data"),
    Input("tab-btn-calendar", "n_clicks"),
    Input("tab-btn-medicines", "n_clicks"),
    prevent_initial_call=True,
)
def switch_top_tab(_cal_clicks, _med_clicks):
    """Switch between Calendar tab and Medicines tab."""
    triggered = ctx.triggered_id
    if triggered == "tab-btn-medicines":
        return "medicines"
    if triggered == "tab-btn-calendar":
        return "calendar"
    return no_update


@dash_app.callback(
    Output("active-tab-store", "data", allow_duplicate=True),
    Input({"type": "goto-medicines-btn", "idx": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def goto_medicines_from_empty(n_clicks_list):
    """Jump to the Medicines tab from the empty-state button."""
    if n_clicks_list and any(c for c in n_clicks_list if c):
        return "medicines"
    return no_update


# ---------------------------------------------------------------------------
# Tab Content Rendering
# ---------------------------------------------------------------------------


@dash_app.callback(
    Output("tab-content-container", "children"),
    Input("active-tab-store", "data"),
    Input("selected-date-store", "data"),
    Input("week-offset-store", "data"),
    Input("refresh-trigger", "data"),
    Input("edit-med-id-store", "data"),
    Input("delete-confirm-id-store", "data"),
    Input("auto-refresh-interval", "n_intervals"),   # ← this is the problem
    Input("auth-store", "data"),
)
def render_active_tab(
    active_tab,
    selected_date,
    week_offset,
    _refresh,
    edit_med_id,
    delete_confirm_id,
    _interval,          # ← this parameter also
    auth_data,
):
    """Render the currently selected tab content."""
    if not auth_data or not auth_data.get("authenticated"):
        return no_update
    if active_tab == "medicines":
        return build_medicines_tab(edit_med_id, delete_confirm_id)
    return build_calendar_tab(selected_date or date.today().isoformat(), week_offset or 0)


# ---------------------------------------------------------------------------
# Calendar Navigation & Dose Actions
# ---------------------------------------------------------------------------


@dash_app.callback(
    Output("selected-date-store", "data"),
    Output("week-offset-store", "data"),
    Input({"type": "day-pill-btn", "date": ALL}, "n_clicks"),
    Input("cal-prev-week-btn", "n_clicks"),
    Input("cal-next-week-btn", "n_clicks"),
    Input("cal-today-btn", "n_clicks"),
    State("selected-date-store", "data"),
    State("week-offset-store", "data"),
    prevent_initial_call=True,
)
def handle_calendar_navigation(
    day_clicks,
    _prev,
    _next,
    _today,
    current_selected,
    current_offset,
):
    """Handle clicking a day pill or shifting the calendar bar."""
    triggered = ctx.triggered_id
    if triggered == "cal-prev-week-btn":
        return current_selected, (current_offset or 0) - 1
    if triggered == "cal-next-week-btn":
        return current_selected, (current_offset or 0) + 1
    if triggered == "cal-today-btn":
        return date.today().isoformat(), 0
    if isinstance(triggered, dict) and triggered.get("type") == "day-pill-btn":
        if any(c for c in (day_clicks or []) if c):
            return triggered["date"], current_offset
    return no_update, no_update


@dash_app.callback(
    Output("refresh-trigger", "data"),
    Input({"type": "dose-check-btn", "payload": ALL}, "n_clicks"),
    State("auth-store", "data"),
    State("refresh-trigger", "data"),
    prevent_initial_call=True,
)
def handle_dose_check(n_clicks_list, auth_data, current_refresh):
    """Idempotently mark/unmark a dose as given without duplications."""
    if not auth_data or not auth_data.get("authenticated"):
        return no_update
    if not n_clicks_list or not any(c for c in n_clicks_list if c):
        return no_update

    triggered = ctx.triggered_id
    if not isinstance(triggered, dict) or triggered.get("type") != "dose-check-btn":
        return no_update

    payload = json.loads(triggered["payload"])
    db.set_dose_given(
        medicine_id=int(payload["medicine_id"]),
        dose_date=payload["dose_date"],
        scheduled_time=payload["scheduled_time"],
        given=bool(payload["target_given"]),
        given_by=auth_data.get("user_name", ""),
    )
    return (current_refresh or 0) + 1


# ---------------------------------------------------------------------------
# Dose Note Modal Callbacks
# ---------------------------------------------------------------------------


@dash_app.callback(
    Output("note-modal-backdrop", "style"),
    Output("note-modal-target", "data"),
    Output("note-modal-subtitle", "children"),
    Output("note-modal-textarea", "value"),
    Output("refresh-trigger", "data", allow_duplicate=True),
    Input({"type": "dose-note-btn", "payload": ALL}, "n_clicks"),
    Input("note-save-btn", "n_clicks"),
    Input("note-close-btn", "n_clicks"),
    State("note-modal-target", "data"),
    State("note-modal-textarea", "value"),
    State("refresh-trigger", "data"),
    prevent_initial_call=True,
)
def handle_note_modal(
    note_btn_clicks,
    _save_clicks,
    _close_clicks,
    current_target,
    note_text,
    current_refresh,
):
    """Open, save, or close the dose note modal."""
    triggered = ctx.triggered_id

    if triggered == "note-close-btn":
        return {"display": "none"}, None, "", "", no_update

    if triggered == "note-save-btn" and current_target:
        db.save_dose_note(
            medicine_id=int(current_target["medicine_id"]),
            dose_date=current_target["dose_date"],
            scheduled_time=current_target["scheduled_time"],
            note=note_text or "",
        )
        return {"display": "none"}, None, "", "", (current_refresh or 0) + 1

    if isinstance(triggered, dict) and triggered.get("type") == "dose-note-btn":
        if not note_btn_clicks or not any(c for c in note_btn_clicks if c):
            return no_update, no_update, no_update, no_update, no_update
        payload = json.loads(triggered["payload"])
        subtitle = (
            f"{payload['medicine_name']} • "
            f"{format_time_ar(payload['scheduled_time'])}"
        )
        return (
            {"display": "flex"},
            payload,
            subtitle,
            payload.get("note", ""),
            no_update,
        )

    return no_update, no_update, no_update, no_update, no_update


# ---------------------------------------------------------------------------
# Medicine Management Callbacks
# ---------------------------------------------------------------------------


@dash_app.callback(
    Output("interval-fields-wrap", "style"),
    Output("specific-fields-wrap", "style"),
    Output("med-times-preview", "children"),
    Input("med-mode-radio", "value"),
    Input("med-tpd-input", "value"),
    Input("med-interval-input", "value"),
    Input("med-start-input", "value"),
    Input("med-specific-input", "value"),
)
def update_schedule_preview(mode, tpd, interval_h, start_time, specific_raw):
    """Toggle schedule inputs and show live Arabic preview of daily times."""
    interval_style = {"display": "block" if mode == "interval" else "none"}
    specific_style = {"display": "block" if mode == "specific" else "none"}

    try:
        if mode == "interval":
            times = db.compute_interval_times(
                int(tpd or 1),
                float(interval_h or 24),
                str(start_time or "08:00"),
            )
        else:
            times = db.parse_specific_times(str(specific_raw or ""))
        formatted = "  •  ".join(format_time_ar(t) for t in times)
        preview = html.Div(
            [
                html.Span("المواعيد اليومية: ", className="preview-label"),
                html.Span(formatted, className="preview-times"),
            ]
        )
    except Exception:
        preview = html.Span(
            "تأكد من إدخال الأوقات بصيغة صحيحة مثل 08:00",
            className="preview-error",
        )

    return interval_style, specific_style, preview


@dash_app.callback(
    Output("med-form-feedback", "children"),
    Output("edit-med-id-store", "data"),
    Output("refresh-trigger", "data", allow_duplicate=True),
    Input("med-save-btn", "n_clicks"),
    Input("med-cancel-edit-btn", "n_clicks"),
    State("edit-med-id-store", "data"),
    State("med-name-input", "value"),
    State("med-dosage-input", "value"),
    State("med-mode-radio", "value"),
    State("med-tpd-input", "value"),
    State("med-interval-input", "value"),
    State("med-start-input", "value"),
    State("med-specific-input", "value"),
    State("refresh-trigger", "data"),
    prevent_initial_call=True,
)
def handle_save_medicine(
    _save_clicks,
    _cancel_clicks,
    edit_med_id,
    name,
    dosage,
    mode,
    tpd,
    interval_h,
    start_time,
    specific_raw,
    current_refresh,
):
    """Add a new medicine or save edits to an existing medicine."""
    triggered = ctx.triggered_id
    if triggered == "med-cancel-edit-btn":
        return "", None, (current_refresh or 0) + 1

    if triggered != "med-save-btn":
        return no_update, no_update, no_update

    clean_name = (name or "").strip()
    if not clean_name:
        return html.Span("من فضلك اكتب اسم الدواء.", className="error-msg"), no_update, no_update

    try:
        if mode == "interval":
            tpd_val = int(tpd or 1)
            interval_val = float(interval_h or 24)
            start_val = db.normalize_time_str(str(start_time or "08:00"))
            times = db.compute_interval_times(tpd_val, interval_val, start_val)
        else:
            tpd_val = 1
            interval_val = 24.0
            start_val = "08:00"
            times = db.parse_specific_times(str(specific_raw or ""))
            tpd_val = len(times)
    except Exception:
        return (
            html.Span("يرجى مراجعة صيغة الأوقات (مثال: 08:00).", className="error-msg"),
            no_update,
            no_update,
        )

    if edit_med_id:
        try:
            db.update_medicine(
                med_id=int(edit_med_id),
                name=clean_name,
                dosage_note=dosage or "",
                schedule_type=mode,
                times_per_day=tpd_val,
                interval_hours=interval_val,
                start_time=start_val,
                times=times,
            )
        except Exception as exc:
            return (
                html.Span(f"تعذر حفظ التعديلات: {exc}", className="error-msg"),
                no_update,
                no_update,
            )
        return (
            html.Span("تم حفظ تعديلات الدواء بنجاح ✓", className="success-msg"),
            None,
            (current_refresh or 0) + 1,
        )

    try:
        db.add_medicine(
            name=clean_name,
            dosage_note=dosage or "",
            schedule_type=mode,
            times_per_day=tpd_val,
            interval_hours=interval_val,
            start_time=start_val,
            times=times,
        )
    except Exception as exc:
        return (
            html.Span(f"تعذر إضافة الدواء: {exc}", className="error-msg"),
            no_update,
            no_update,
        )
    return (
        html.Span("تمت إضافة الدواء بنجاح ✓", className="success-msg"),
        None,
        (current_refresh or 0) + 1,
    )


@dash_app.callback(
    Output("edit-med-id-store", "data", allow_duplicate=True),
    Output("delete-confirm-id-store", "data"),
    Output("refresh-trigger", "data", allow_duplicate=True),
    Input({"type": "med-edit-btn", "id": ALL}, "n_clicks"),
    Input({"type": "med-delete-btn", "id": ALL}, "n_clicks"),
    Input({"type": "med-delete-confirm-btn", "id": ALL}, "n_clicks"),
    Input({"type": "med-delete-cancel-btn", "id": ALL}, "n_clicks"),
    State("refresh-trigger", "data"),
    prevent_initial_call=True,
)
def handle_medicine_card_actions(
    edit_clicks,
    del_clicks,
    confirm_clicks,
    cancel_del_clicks,
    current_refresh,
):
    """Handle Edit, Delete, Confirm Delete, and Cancel Delete on medicine cards."""
    triggered = ctx.triggered_id

    if isinstance(triggered, dict):
        action_type = triggered.get("type")
        med_id = int(triggered["id"])

        if action_type == "med-delete-cancel-btn" and any(c for c in (cancel_del_clicks or []) if c):
            return no_update, None, no_update

        if action_type == "med-edit-btn" and any(c for c in (edit_clicks or []) if c):
            return med_id, None, no_update

        if action_type == "med-delete-btn" and any(c for c in (del_clicks or []) if c):
            return no_update, med_id, no_update

        if action_type == "med-delete-confirm-btn" and any(c for c in (confirm_clicks or []) if c):
            db.delete_medicine(med_id)
            return None, None, (current_refresh or 0) + 1

    return no_update, no_update, no_update


dash_app.clientside_callback(
    """
    function(editMedId) {
        if (editMedId !== null && editMedId !== undefined) {
            window.scrollTo({ top: 0, behavior: 'smooth' });
        }
        return window.dash_clientside.no_update;
    }
    """,
    Output("edit-med-id-store", "data", allow_duplicate=True),
    Input("edit-med-id-store", "data"),
    prevent_initial_call=True,
)


if __name__ == "__main__":
    dash_app.run(debug=True, host="0.0.0.0", port=int(os.getenv("PORT", "8050")))
