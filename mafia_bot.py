# -*- coding: utf-8 -*-
"""ربات گرداننده‌ی مافیا - فقط با کتابخانه‌های خود پایتون (بدون نصب چیزی)."""
import html
import json
import os
import random
import secrets
import time
import urllib.error
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE, "mafia_data.json")
TOKEN_FILE = os.path.join(BASE, "token.txt")
TOKEN = ""

TEAMS = {"c": "شهروند", "m": "مافیا", "i": "مستقل"}
ABILITIES = {
    "kill": "کشتن", "save": "نجات", "check": "استعلام", "silence": "ساکت‌کردن",
    "block": "بستن توانایی", "armor": "زره", "jester": "برد با اعدام شدن", "none": "بدون توانایی",
}
DESCRIPTIONS = {
    "kill": "شب‌ها می‌تواند یک بازیکن را بکشد (فقط یک بار در بازی).",
    "save": "شب‌ها یک بازیکن را از مرگ نجات می‌دهد (خودش را هم می‌تواند).",
    "check": "شب‌ها می‌فهمد یک بازیکن مافیاست یا نه.",
    "silence": "شب‌ها یک بازیکن را برای روز بعد ساکت می‌کند.",
    "block": "شب‌ها توانایی یک بازیکن را از کار می‌اندازد.",
    "armor": "از اولین حمله‌ی شبانه جان سالم به در می‌برد.",
    "jester": "اگر در رأی‌گیری اعدام شود، برنده است.",
    "none": "توانایی خاصی ندارد؛ با بحث و رأی بازی می‌کند.",
}
KEYWORDS = [
    ("kill", "جلاد قاتل تیرانداز تک‌تیرانداز اسنایپر شکارچی آدمکش ترور سرباز حرفه"),
    ("save", "دکتر پزشک پرستار لکتر جراح ناجی امدادگر"),
    ("check", "کارآگاه بازپرس پلیس جاسوس بازرس خبرنگار فالگیر"),
    ("silence", "ساکت روانپزشک روان‌پزشک روانشناس سانسور خفه"),
    ("block", "جادوگر گروگان زندانبان ساحر هکر مذاکره"),
    ("armor", "زره رویین‌تن جان‌سخت ضدگلوله قهرمان"),
    ("jester", "جوکر دلقک احمق"),
]
UNLIMITED_KILLERS = ("قاتل زنجیره‌ای",)


def default_data():
    roles = {}
    base = [
        ("پدرخوانده", "m", "none"), ("دکتر لکتر", "m", "save"), ("مذاکره‌کننده", "m", "block"),
        ("دکتر", "c", "save"), ("کارآگاه", "c", "check"), ("تک‌تیرانداز", "c", "kill"),
        ("زره‌پوش", "c", "armor"), ("روان‌پزشک", "c", "silence"),
        ("جوکر", "i", "jester"), ("قاتل زنجیره‌ای", "i", "kill"),
    ]
    for n, (name, team, ability) in enumerate(base, 1):
        roles[str(n)] = {"name": name, "team": team, "ability": ability, "on": True}
    return {
        "owner": 0, "admins": [], "banned": [], "channels": [], "force_join": False,
        "users": {}, "roles": roles, "next_role": len(base) + 1, "games_played": 0,
        "settings": {"night": 60, "day": 120, "vote": 60, "min": 4, "max": 12},
    }


DB = default_data()
GAMES = {}      # code -> game
PENDING = {}    # user_id -> منتظر متن از کاربر


def load():
    global DB
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, encoding="utf-8") as f:
            DB = json.load(f)


def save():
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(DB, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DATA_FILE)


# ---------- ارتباط با تلگرام ----------
def api(method, _body=None, _ctype="application/json", **params):
    body = _body if _body is not None else json.dumps(params).encode()
    req = urllib.request.Request(
        "https://api.telegram.org/bot%s/%s" % (TOKEN, method), body, {"Content-Type": _ctype})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            res = json.load(e)
        except ValueError:
            return {"ok": False}
        wait = res.get("parameters", {}).get("retry_after")
        if wait:
            time.sleep(min(wait, 30))
            return api(method, _body, _ctype, **params)
        return res
    except (OSError, ValueError) as e:
        print("خطای شبکه:", type(e).__name__)
        return {"ok": False}


def kb(*rows):
    return {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in rows]}


def send(chat, text, markup=None):
    p = {"chat_id": chat, "text": text, "parse_mode": "HTML"}
    if markup:
        p["reply_markup"] = markup
    return api("sendMessage", **p).get("ok", False)


def send_backup(chat):
    save()
    mark = secrets.token_hex(12)
    with open(DATA_FILE, "rb") as f:
        content = f.read()
    body = (("--%s\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n%d\r\n" % (mark, chat)).encode()
            + ("--%s\r\nContent-Disposition: form-data; name=\"document\"; filename=\"mafia_data.json\"\r\n"
               "Content-Type: application/json\r\n\r\n" % mark).encode()
            + content + ("\r\n--%s--\r\n" % mark).encode())
    api("sendDocument", _body=body, _ctype="multipart/form-data; boundary=" + mark)


def is_admin(uid):
    return uid == DB["owner"] or uid in DB["admins"]


def pname(game, uid):
    return html.escape(game["players"][uid]["name"])


# ---------- عضویت اجباری ----------
def joined_channels(uid):
    if not DB["force_join"] or is_admin(uid):
        return True
    for ch in DB["channels"]:
        r = api("getChatMember", chat_id=ch, user_id=uid)
        if not r.get("ok") or r["result"]["status"] in ("left", "kicked"):
            return False
    return True


def ask_join(chat):
    rows = [[{"text": "عضویت در " + c, "url": "https://t.me/" + c[1:]}] for c in DB["channels"]]
    rows.append([{"text": "✅ عضو شدم", "callback_data": "home"}])
    send(chat, "اول در کانال‌ها عضو شو:", {"inline_keyboard": rows})


# ---------- اتاق ----------
def game_of(uid):
    for g in GAMES.values():
        if uid in g["players"]:
            return g
    return None


def say(game, text, markup=None):
    """پیام گرداننده: در گروه، یا برای همه‌ی بازیکنان اتاق داخل ربات."""
    if game["group"]:
        send(game["group"], text, markup)
    else:
        for uid in list(game["players"]):
            send(uid, text, markup)


def home(chat):
    send(chat, "🎭 به ربات مافیا خوش آمدی.\nدر گروه هم می‌توانی دستور /mafia را بزنی.",
         kb([("🏠 ساخت اتاق", "new")], [("🔑 پیوستن با کد", "code")], [("🚪 خروج از اتاق", "leave")]))


def ask_size(chat):
    lo, hi = DB["settings"]["min"], DB["settings"]["max"]
    nums = [(str(n), "size:%d" % n) for n in range(lo, hi + 1)]
    send(chat, "اتاق چند نفره باشد؟", kb(*[nums[i:i + 4] for i in range(0, len(nums), 4)]))


def create_room(user, size, group):
    uid = user["id"]
    if game_of(uid):
        return "تو الان در یک اتاق هستی."
    if group and any(g["group"] == group for g in GAMES.values()):
        return "در این گروه یک بازی فعال هست."
    if not DB["settings"]["min"] <= size <= DB["settings"]["max"]:
        return "تعداد مجاز نیست."
    if not send(uid, "✅ اتاق ساخته شد."):
        return "اول ربات را در پیوی استارت کن."
    code = str(random.randint(10000, 99999))
    while code in GAMES:
        code = str(random.randint(10000, 99999))
    g = {"code": code, "group": group, "creator": uid, "size": size, "phase": "lobby",
         "players": {}, "deadline": time.time() + 600, "round": 0, "actions": {}, "votes": {}}
    GAMES[code] = g
    add_player(g, user)
    if group:
        send(group, "🎭 اتاق مافیا %d نفره ساخته شد.\n(هر بازیکن باید قبلاً ربات را استارت کرده باشد)" % size,
             kb([("➕ پیوستن", "join:" + code)], [("❌ لغو بازی", "cancel:" + code)]))
    else:
        send(uid, "کد اتاق: <code>%s</code>\nاین کد را برای دوستانت بفرست." % code,
             kb([("❌ لغو بازی", "cancel:" + code)]))
    return None


def add_player(g, user):
    uid = user["id"]
    if g["phase"] != "lobby" or len(g["players"]) >= g["size"]:
        return "ظرفیت پر است یا بازی شروع شده."
    if game_of(uid):
        return "تو الان در یک اتاق هستی."
    if uid != g["creator"] and not send(uid, "✅ وارد اتاق %s شدی." % g["code"]):
        return "اول ربات را در پیوی استارت کن."
    g["players"][uid] = {"name": user.get("first_name", "بازیکن")[:30], "alive": True}
    say(g, "👤 %s وارد شد (%d/%d)" % (pname(g, uid), len(g["players"]), g["size"]))
    if len(g["players"]) == g["size"]:
        start_game(g)
    return None


def leave(uid):
    g = game_of(uid)
    if not g:
        return "در هیچ اتاقی نیستی."
    if g["phase"] == "lobby":
        if uid == g["creator"]:
            end_game(g, "اتاق توسط سازنده لغو شد.")
        else:
            del g["players"][uid]
        return "خارج شدی."
    p = g["players"][uid]
    if p["alive"]:
        p["alive"] = False
        say(g, "🚪 %s بازی را ترک کرد." % pname(g, uid))
        check_win(g)
    return "از بازی کنار رفتی."


def end_game(g, text):
    say(g, text)
    GAMES.pop(g["code"], None)


# ---------- پخش نقش ----------
def build_roles(n):
    on = [dict(r) for r in DB["roles"].values() if r["on"]]

    def pick(team, count):
        pool = [r for r in on if r["team"] == team]
        random.shuffle(pool)
        # نقش‌های اصلی در اولویت هستند
        pool.sort(key=lambda r: r["name"] not in ("پدرخوانده", "دکتر", "کارآگاه"))
        return pool[:count]

    mafia_count = max(1, n // 3)
    mafia = pick("m", mafia_count)
    mafia += [{"name": "مافیای ساده", "team": "m", "ability": "none"}] * (mafia_count - len(mafia))
    indep = pick("i", 1) if n >= 7 else []
    rest = n - mafia_count - len(indep)
    # حداقل یک‌سوم شهروندها ساده می‌مانند
    citizens = pick("c", rest - rest // 3)
    citizens += [{"name": "شهروند ساده", "team": "c", "ability": "none"}] * (rest - len(citizens))
    roles = mafia + indep + citizens
    random.shuffle(roles)
    return roles


def start_game(g):
    DB["games_played"] += 1
    save()
    for uid, role in zip(list(g["players"]), build_roles(len(g["players"]))):
        p = g["players"][uid]
        p.update(role=role, used=False, armor=role["ability"] == "armor")
    mafia = [u for u, p in g["players"].items() if p["role"]["team"] == "m"]
    for uid, p in g["players"].items():
        r = p["role"]
        text = "🎭 نقش تو: <b>%s</b>\nتیم: %s\n%s" % (
            html.escape(r["name"]), TEAMS[r["team"]], DESCRIPTIONS[r["ability"]])
        if uid in mafia:
            text += "\n\nیاران مافیا: " + "، ".join(
                "%s (%s)" % (pname(g, m), html.escape(g["players"][m]["role"]["name"])) for m in mafia)
        send(uid, text)
    say(g, "🃏 نقش‌ها در پیوی پخش شد. بازی شروع شد!")
    start_night(g)


def alive(g):
    return [u for u, p in g["players"].items() if p["alive"]]


# ---------- شب ----------
def start_night(g):
    g["round"] += 1
    g.update(phase="night", actions={}, deadline=time.time() + DB["settings"]["night"])
    for p in g["players"].values():
        p["silent"] = False
    say(g, "🌙 شب %d شد. همه ساکت؛ نقش‌دارها در پیوی انتخاب کنند." % g["round"])
    for uid in alive(g):
        for kind in needed(g, uid):
            targets = [t for t in alive(g)
                       if (kind == "save" or t != uid)
                       and not (kind == "shot" and g["players"][t]["role"]["team"] == "m")]
            title = "🔫 شلیک مافیا" if kind == "shot" else "✨ " + ABILITIES[kind]
            send(uid, title + ": چه کسی؟", kb(*[
                [(g["players"][t]["name"], "act:%s:%d:%s:%d" % (g["code"], g["round"], kind, t))]
                for t in targets]))


def needed(g, uid):
    p = g["players"][uid]
    ab = p["role"]["ability"]
    kinds = ["shot"] if p["role"]["team"] == "m" else []
    if ab in ("save", "check", "silence", "block") or (ab == "kill" and not p["used"]):
        kinds.append(ab)
    return kinds


def night_done(g):
    return all((u, k) in g["actions"] for u in alive(g) for k in needed(g, u))


def end_night(g):
    pl = g["players"]
    acts = {k: t for k, t in g["actions"].items() if pl[k[0]]["alive"]}
    blocked = {t for (u, k), t in acts.items() if k == "block"}
    acts = {(u, k): t for (u, k), t in acts.items() if k == "block" or u not in blocked}
    saved = {t for (u, k), t in acts.items() if k == "save"}
    attacks = [t for (u, k), t in acts.items() if k == "kill"]
    for (u, k) in acts:
        if k == "kill" and pl[u]["role"]["name"] not in UNLIMITED_KILLERS:
            pl[u]["used"] = True
    shots = [t for (u, k), t in acts.items() if k == "shot"]
    if shots:
        top = max(shots.count(t) for t in shots)
        attacks.append(random.choice([t for t in set(shots) if shots.count(t) == top]))
    for (u, k), t in acts.items():
        if k == "check":
            r = pl[t]["role"]
            bad = r["team"] == "m" and r["name"] != "پدرخوانده"
            send(u, "🔎 %s: %s" % (pname(g, t), "مافیا است 🔴" if bad else "مافیا نیست 🟢"))
        elif k == "silence":
            pl[t]["silent"] = True
    dead = []
    for t in set(attacks):
        if t in saved or not pl[t]["alive"]:
            continue
        if pl[t]["armor"]:
            pl[t]["armor"] = False
            continue
        pl[t]["alive"] = False
        dead.append(t)
    news = "دیشب کشته شد: " + "، ".join(pname(g, u) for u in dead) if dead else "دیشب کسی کشته نشد."
    say(g, "☀️ صبح شد.\n" + news)
    if check_win(g):
        return
    g.update(phase="day", deadline=time.time() + DB["settings"]["day"])
    quiet = [pname(g, u) for u in alive(g) if pl[u]["silent"]]
    text = "🗣 وقت بحث (%d ثانیه).\nزنده‌ها: %s" % (
        DB["settings"]["day"], "، ".join(pname(g, u) for u in alive(g)))
    if quiet:
        text += "\n🤐 امروز ساکت: " + "، ".join(quiet)
    if not g["group"]:
        text += "\nپیامت را همین‌جا بنویس تا به بقیه برسد."
    say(g, text)


# ---------- رأی ----------
def start_vote(g):
    g.update(phase="vote", votes={}, deadline=time.time() + DB["settings"]["vote"])
    say(g, "🗳 رأی‌گیری! چه کسی اعدام شود؟", kb(*[
        [(g["players"][t]["name"], "vote:%s:%d:%d" % (g["code"], g["round"], t))] for t in alive(g)
    ], [("🚫 هیچ‌کس", "vote:%s:%d:0" % (g["code"], g["round"]))]))


def voters(g):
    return [u for u in alive(g) if not g["players"][u]["silent"]]


def end_vote(g):
    votes = [t for u, t in g["votes"].items() if g["players"][u]["alive"]]
    count = {t: votes.count(t) for t in set(votes)}
    top = max(count.values(), default=0)
    best = [t for t in count if count[t] == top]
    if len(best) != 1 or best[0] == 0 or not g["players"][best[0]]["alive"]:
        say(g, "⚖️ کسی اعدام نشد.")
    else:
        t = best[0]
        g["players"][t]["alive"] = False
        role = g["players"][t]["role"]
        say(g, "⚰️ %s با %d رأی اعدام شد." % (pname(g, t), top))
        if role["ability"] == "jester":
            return finish(g, "🤡 %s (%s) برنده شد!" % (pname(g, t), html.escape(role["name"])))
    if not check_win(g):
        start_night(g)


def check_win(g):
    live = [g["players"][u]["role"] for u in alive(g)]
    mafia = sum(r["team"] == "m" for r in live)
    killers = sum(r["team"] == "i" and r["ability"] == "kill" for r in live)
    if killers and len(live) <= 2:
        finish(g, "🔪 قاتل مستقل برنده شد!")
    elif not mafia and not killers:
        finish(g, "🎉 شهروندها برنده شدند!" if live else "همه مردند؛ بازی بی‌برنده تمام شد.")
    elif not killers and mafia >= len(live) - mafia:
        finish(g, "😈 مافیا برنده شد!")
    elif g["round"] >= 30:
        finish(g, "⌛️ بازی خیلی طولانی شد و مساوی تمام شد.")
    else:
        return False
    return True


def finish(g, text):
    reveal = "\n".join("%s %s: %s" % ("✅" if p["alive"] else "💀", pname(g, u), html.escape(p["role"]["name"]))
                       for u, p in g["players"].items())
    end_game(g, text + "\n\n" + reveal)


def tick():
    now = time.time()
    for g in list(GAMES.values()):
        if g["code"] not in GAMES:
            continue
        late = now >= g["deadline"]
        if g["phase"] == "lobby" and late:
            end_game(g, "⌛️ اتاق پر نشد و بسته شد.")
        elif g["phase"] == "night" and (late or night_done(g)):
            end_night(g)
        elif g["phase"] == "day" and late:
            start_vote(g)
        elif g["phase"] == "vote" and (late or all(u in g["votes"] for u in voters(g))):
            end_vote(g)


# ---------- پنل مالک ----------
def panel(chat, uid):
    rows = [
        [("➕ افزودن نقش", "p:add"), ("➖ حذف نقش", "p:del")],
        [("🔄 روشن/خاموش نقش", "p:tog")],
        [("⏱ زمان‌ها و تعداد", "p:set"), ("🎮 بازی‌های فعال", "p:games")],
        [("🚫 مسدود کردن", "p:ban"), ("✅ رفع مسدودی", "p:unban")],
        [("📊 آمار", "p:stats"), ("📢 پیام همگانی", "p:cast")],
    ]
    if uid == DB["owner"]:
        rows += [[("👮 ادمین‌ها", "p:admins"), ("🔒 عضویت اجباری", "p:join")],
                 [("🗂 پشتیبان", "p:backup")]]
    send(chat, "👑 پنل مالک", kb(*rows))


def guess(name):
    clean = name.replace("‌", "")
    for ability, words in KEYWORDS:
        if any(w.replace("‌", "") in clean for w in words.split()):
            return ability
    return None


def ability_buttons(chat):
    items = [(v, "p:ab:" + k) for k, v in ABILITIES.items()]
    send(chat, "این نقش چه توانایی داشته باشد؟", kb(*[items[i:i + 2] for i in range(0, len(items), 2)]))


def preview(chat, uid):
    d = PENDING[uid]
    send(chat, "<b>%s</b>\nتیم: %s\nتوانایی: %s\n%s" % (
        html.escape(d["name"]), TEAMS[d["team"]], ABILITIES[d["ability"]], DESCRIPTIONS[d["ability"]]),
        kb([("✅ تأیید", "p:ok")], [("✏️ تغییر توانایی", "p:change"), ("❌ لغو", "p:cancel")]))


def panel_click(chat, uid, parts):
    cmd = parts[1]
    arg = parts[2] if len(parts) > 2 else None
    if cmd in ("admins", "adminadd", "admindel", "join", "chadd", "chdel", "chtog", "backup") \
            and uid != DB["owner"]:
        return
    if cmd == "add":
        send(chat, "نقش برای کدام تیم؟", kb([(v, "p:team:" + k) for k, v in TEAMS.items()]))
    elif cmd == "team" and arg in TEAMS:
        PENDING[uid] = {"step": "rolename", "team": arg}
        send(chat, "اسم نقش را بفرست:")
    elif cmd in ("ab", "ok", "change"):
        d = PENDING.get(uid)
        if not d or "name" not in d:
            return
        if cmd == "change":
            ability_buttons(chat)
        elif cmd == "ab" and arg in ABILITIES:
            d["ability"] = arg
            preview(chat, uid)
        elif cmd == "ok" and "ability" in d:
            DB["roles"][str(DB["next_role"])] = {
                "name": d["name"], "team": d["team"], "ability": d["ability"], "on": True}
            DB["next_role"] += 1
            save()
            del PENDING[uid]
            send(chat, "✅ نقش اضافه شد.")
    elif cmd == "cancel":
        PENDING.pop(uid, None)
        send(chat, "لغو شد.")
    elif cmd in ("del", "tog"):
        send(chat, "کدام تیم؟", kb([(v, "p:%slist:%s" % (cmd, k)) for k, v in TEAMS.items()]))
    elif cmd in ("dellist", "toglist"):
        rows = [[("%s %s" % ("✅" if r["on"] else "❌", r["name"]),
                  "p:%s:%s" % ("delask" if cmd == "dellist" else "flip", i))]
                for i, r in DB["roles"].items() if r["team"] == arg]
        send(chat, "نقش را انتخاب کن:" if rows else "نقشی در این تیم نیست.", kb(*rows) if rows else None)
    elif cmd in ("flip", "delask", "delyes") and arg in DB["roles"]:
        r = DB["roles"][arg]
        if cmd == "delask":
            send(chat, "«%s» حذف شود؟" % html.escape(r["name"]),
                 kb([("بله", "p:delyes:" + arg), ("نه", "p:cancel")]))
            return
        if cmd == "flip":
            r["on"] = not r["on"]
            send(chat, "%s: %s" % (html.escape(r["name"]), "روشن ✅" if r["on"] else "خاموش ❌"))
        else:
            del DB["roles"][arg]
            send(chat, "🗑 حذف شد.")
        save()
    elif cmd == "set":
        labels = {"night": "زمان شب", "day": "زمان بحث", "vote": "زمان رأی",
                  "min": "حداقل بازیکن", "max": "حداکثر بازیکن"}
        send(chat, "کدام را تغییر می‌دهی؟", kb(*[
            [("%s: %d" % (v, DB["settings"][k]), "p:num:" + k)] for k, v in labels.items()]))
    elif cmd == "num" and arg in DB["settings"]:
        PENDING[uid] = {"step": "num", "key": arg}
        send(chat, "عدد جدید را بفرست (زمان‌ها به ثانیه):")
    elif cmd in ("ban", "unban", "adminadd", "chadd", "cast"):
        PENDING[uid] = {"step": cmd}
        prompt = {"chadd": "یوزرنیم کانال را بفرست (مثل @mychannel). ربات باید در آن ادمین باشد.",
                  "cast": "متن پیام همگانی را بفرست:"}.get(cmd, "آیدی عددی کاربر را بفرست:")
        send(chat, prompt + "\nلغو: /cancel")
    elif cmd == "admins":
        rows = [[("➖ حذف %s" % user_label(a), "p:admindel:%d" % a)] for a in DB["admins"]]
        send(chat, "ادمین‌ها:", kb([("➕ افزودن ادمین", "p:adminadd")], *rows))
    elif cmd == "admindel":
        if int(arg) in DB["admins"]:
            DB["admins"].remove(int(arg))
            save()
        send(chat, "حذف شد.")
    elif cmd == "join":
        rows = [[("➖ حذف " + c, "p:chdel:" + c)] for c in DB["channels"]]
        send(chat, "عضویت اجباری: " + ("روشن ✅" if DB["force_join"] else "خاموش ❌"),
             kb([("🔄 روشن/خاموش", "p:chtog"), ("➕ افزودن کانال", "p:chadd")], *rows))
    elif cmd == "chtog":
        DB["force_join"] = not DB["force_join"]
        save()
        send(chat, "عضویت اجباری " + ("روشن شد ✅" if DB["force_join"] else "خاموش شد ❌"))
    elif cmd == "chdel":
        if arg in DB["channels"]:
            DB["channels"].remove(arg)
            save()
        send(chat, "حذف شد.")
    elif cmd == "games":
        rows = [[("⛔️ توقف %s (%d نفر)" % (c, len(g["players"])), "p:stop:" + c)] for c, g in GAMES.items()]
        send(chat, "بازی‌های فعال:" if rows else "بازی فعالی نیست.", kb(*rows) if rows else None)
    elif cmd == "stop" and arg in GAMES:
        end_game(GAMES[arg], "⛔️ بازی توسط مدیریت متوقف شد.")
        send(chat, "متوقف شد.")
    elif cmd == "stats":
        send(chat, "📊 کاربران: %d\nبازی‌ها: %d\nفعال: %d\nمسدود: %d" % (
            len(DB["users"]), DB["games_played"], len(GAMES), len(DB["banned"])))
    elif cmd == "backup":
        send_backup(chat)


def user_label(uid):
    return DB["users"].get(str(uid), str(uid))


def handle_pending(chat, uid, text):
    d = PENDING[uid]
    step = d["step"]
    if step == "code":
        del PENDING[uid]
        g = GAMES.get(text.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")))
        if not g or g["group"]:
            send(chat, "کد اشتباه است.")
        else:
            err = add_player(g, {"id": uid, "first_name": user_label(uid)})
            if err:
                send(chat, err)
        return
    if not is_admin(uid):
        del PENDING[uid]
        return
    if step == "rolename":
        if not text or len(text) > 25 or any(r["name"] == text for r in DB["roles"].values()):
            send(chat, "اسم باید تا ۲۵ حرف و غیرتکراری باشد. دوباره بفرست:")
            return
        d.update(name=text, step="confirm")
        ability = guess(text)
        if ability:
            d["ability"] = ability
            preview(chat, uid)
        else:
            ability_buttons(chat)
        return
    if step == "confirm":
        return
    if step == "cast":
        del PENDING[uid]
        ok = 0
        for target in list(DB["users"]):
            ok += send(int(target), html.escape(text))
            time.sleep(0.05)
        send(chat, "برای %d نفر ارسال شد." % ok)
        return
    if step == "chadd":
        if not (text.startswith("@") and text[1:].replace("_", "").isalnum() and len(text) <= 33):
            send(chat, "یوزرنیم درست نیست.")
            return
        if text not in DB["channels"]:
            DB["channels"].append(text)
    else:
        try:
            n = int(text)
        except ValueError:
            send(chat, "فقط عدد بفرست.")
            return
        if step == "num":
            key = d["key"]
            new = dict(DB["settings"], **{key: n})
            valid = (4 <= new["min"] <= new["max"] <= 20) and (key in ("min", "max") or 15 <= n <= 900)
            if not valid:
                send(chat, "مجاز: بازیکن ۴ تا ۲۰ ، زمان ۱۵ تا ۹۰۰ ثانیه.")
                return
            DB["settings"] = new
        elif step == "adminadd" and uid == DB["owner"]:
            if n not in DB["admins"] and n != DB["owner"]:
                DB["admins"].append(n)
        elif step == "ban" and not is_admin(n):
            if n not in DB["banned"]:
                DB["banned"].append(n)
            if game_of(n):
                leave(n)
        elif step == "unban" and n in DB["banned"]:
            DB["banned"].remove(n)
    del PENDING[uid]
    save()
    send(chat, "✅ انجام شد.")


# ---------- دریافت پیام‌ها ----------
CLAIM_CODE = secrets.token_hex(4)


def on_message(m):
    user, chat = m.get("from"), m["chat"]
    text = (m.get("text") or "").strip()
    if not user or not text:
        return
    uid = user["id"]
    if uid in DB["banned"]:
        return
    cmd = text.split()[0].split("@")[0]
    if chat["type"] != "private":
        g = game_of(uid)
        if cmd in ("/mafia", "/start"):
            if joined_channels(uid):
                ask_size(chat["id"])
            else:
                ask_join(chat["id"])
        elif g and g["group"] == chat["id"] and g["phase"] != "lobby":
            p = g["players"][uid]
            if g["phase"] == "night" or not p["alive"] or p.get("silent"):
                api("deleteMessage", chat_id=chat["id"], message_id=m["message_id"])
        return
    DB["users"][str(uid)] = user.get("first_name", "")[:30]
    save()
    if cmd == "/owner" and not DB["owner"]:
        if text.split()[-1] == CLAIM_CODE:
            DB["owner"] = uid
            save()
            send(uid, "👑 تو مالک ربات شدی. دستور پنل: /مالک")
        return
    if cmd == "/id":
        send(uid, "آیدی تو: <code>%d</code>" % uid)
    elif cmd == "/cancel":
        PENDING.pop(uid, None)
        send(uid, "لغو شد.")
    elif cmd in ("/مالک", "/panel"):
        if is_admin(uid):
            PENDING.pop(uid, None)
            panel(uid, uid)
    elif not joined_channels(uid):
        ask_join(uid)
    elif cmd == "/start":
        PENDING.pop(uid, None)
        home(uid)
    elif uid in PENDING:
        handle_pending(uid, uid, text)
    else:
        g = game_of(uid)
        if g and not g["group"]:
            p = g["players"][uid]
            if g["phase"] == "night" or (g["phase"] != "lobby" and (not p["alive"] or p.get("silent"))):
                send(uid, "الان نمی‌توانی صحبت کنی.")
                return
            for other in g["players"]:
                if other != uid:
                    send(other, "💬 <b>%s</b>: %s" % (pname(g, uid), html.escape(text[:1000])))
        else:
            home(uid)


def on_callback(q):
    user, data = q["from"], q.get("data", "")
    uid = user["id"]
    msg = q.get("message")
    chat = msg["chat"]["id"] if msg else uid
    private = not msg or msg["chat"]["type"] == "private"
    note = None
    parts = data.split(":")
    kind = parts[0]
    if uid in DB["banned"]:
        note = "مسدود هستی."
    elif kind == "p":
        if is_admin(uid) and private:
            panel_click(chat, uid, parts)
    elif kind in ("home", "new", "code", "size", "join") and not joined_channels(uid):
        note = "اول در کانال‌ها عضو شو."
        ask_join(chat)
    elif kind == "home":
        home(uid)
    elif kind == "new":
        ask_size(uid)
    elif kind == "code":
        PENDING[uid] = {"step": "code"}
        DB["users"].setdefault(str(uid), user.get("first_name", "")[:30])
        send(uid, "کد اتاق را بفرست:")
    elif kind == "leave":
        note = leave(uid)
    elif kind == "size":
        note = create_room(user, int(parts[1]), None if private else chat)
    else:
        g = GAMES.get(parts[1]) if len(parts) > 1 else None
        if not g:
            note = "این بازی تمام شده."
        elif kind == "join":
            note = add_player(g, user) if g["group"] == chat else "این دکمه معتبر نیست."
        elif kind == "cancel":
            if uid == g["creator"] or is_admin(uid):
                end_game(g, "❌ بازی لغو شد.")
            else:
                note = "فقط سازنده می‌تواند لغو کند."
        elif uid not in g["players"] or not g["players"][uid]["alive"]:
            note = "تو در این بازی نیستی یا حذف شده‌ای."
        elif int(parts[2]) != g["round"]:
            note = "این دکمه قدیمی است."
        elif kind == "act" and g["phase"] == "night":
            action, target = parts[3], int(parts[4])
            if action in needed(g, uid) and target in alive(g):
                g["actions"][(uid, action)] = target
                note = "ثبت شد: " + g["players"][target]["name"]
        elif kind == "vote" and g["phase"] == "vote":
            target = int(parts[3])
            if g["players"][uid]["silent"]:
                note = "امروز ساکت شده‌ای."
            elif target == 0 or target in alive(g):
                g["votes"][uid] = target
                note = "رأی ثبت شد."
        else:
            note = "الان وقتش نیست."
    answer = {"callback_query_id": q["id"]}
    if note:
        answer.update(text=note, show_alert=True)
    api("answerCallbackQuery", **answer)


def main():
    global TOKEN
    load()
    if os.path.exists(TOKEN_FILE):
        with open(TOKEN_FILE) as f:
            TOKEN = f.read().strip()
    if not TOKEN:
        TOKEN = input("توکن ربات را وارد کن: ").strip()
    me = api("getMe")
    if not me.get("ok"):
        print("اتصال نشد. توکن یا اینترنت (فیلترشکن) را بررسی کن.")
        return
    with open(TOKEN_FILE, "w") as f:
        f.write(TOKEN)
    print("ربات روشن شد: @" + me["result"]["username"])
    if not DB["owner"]:
        print("برای مالک شدن، در پیوی ربات بفرست:\n/owner " + CLAIM_CODE)
    offset = 0
    while True:
        res = api("getUpdates", offset=offset, timeout=2)
        if not res.get("ok"):
            time.sleep(3)
        for up in res.get("result", []):
            offset = up["update_id"] + 1
            try:
                if "message" in up:
                    on_message(up["message"])
                elif "callback_query" in up:
                    on_callback(up["callback_query"])
            except Exception as e:  # یک پیام خراب نباید ربات را خاموش کند
                print("خطا:", repr(e))
        try:
            tick()
        except Exception as e:
            print("خطا:", repr(e))


if __name__ == "__main__":
    main()
