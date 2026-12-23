"""Answers Spotlight gives while you type, without AI and without the internet: sums, units, dates, times in other places.

Pure functions: text in, {"text", "copy"} or None out. router.py asks here first."""
import ast
import datetime
import math
import operator
import re

OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Mod: operator.mod, ast.Pow: operator.pow,
       ast.FloorDiv: operator.floordiv, ast.USub: operator.neg, ast.UAdd: operator.pos}
FUNCS = {"sqrt": math.sqrt, "sin": lambda x: math.sin(math.radians(x)), "cos": lambda x: math.cos(math.radians(x)), "tan": lambda x: math.tan(math.radians(x)), "log": math.log10, "ln": math.log,
         "abs": abs, "round": round, "floor": math.floor, "ceil": math.ceil, "factorial": lambda n: math.factorial(int(n)) if 0 <= n <= 170 else float("nan")}
NAMES = {"pi": math.pi, "e": math.e, "tau": math.tau}

def pretty(v):
    """1234567.5 -> "1,234,567.5": no noise from how computers store numbers."""
    if isinstance(v, int) or float(v).is_integer() and abs(v) < 1e15:
        return f"{int(v):,}" if abs(v) < 1e18 else f"{v:.10g}"
    if abs(v) >= 1e15 or abs(v) < 1e-6:
        return f"{v:.8g}"
    s = f"{v:,.{max(0, 10 - len(str(int(abs(v)))))}f}".rstrip("0").rstrip(".")
    return s if s not in ("0", "-0") else f"{v:.8g}"

def maths(expr):
    """The value of a sum, or None. Only numbers, operators, brackets and the functions above: it can't run anything."""
    s = expr.lower().replace("×", "*").replace("·", "*").replace("÷", "/").replace("−", "-").replace("^", "**").replace("π", "pi").replace("√", "sqrt")
    s = re.sub(r"(?<=\d),(?=\d{3}(\D|$))", "", s)                                                # 1,000
    s = re.sub(r"(?<=[\d)])\s*x\s*(?=[\d(.])", "*", s)
    s = re.sub(r"([\d.]+)\s*%\s*(?:of|von|de)\s+", r"(\1/100)*", s)                              # 15% of 80
    s = re.sub(r"([\d.)]+)\s*([+-])\s*([\d.]+)\s*%(?!\s*[\d(])", r"(\1*(1\2\3/100))", s)         # 80 + 20%
    s = re.sub(r"([\d.]+)\s*%(?!\s*[\d(.])", r"(\1/100)", s)
    s = re.sub(r"(\d+)!", r"factorial(\1)", s)
    s = re.sub(r"sqrt\s*([\d.]+)", r"sqrt(\1)", s)
    s = re.sub(r"(?<=\d)\s*(?=pi\b|\()", "*", s)                                                 # 2pi, 3(4+1)
    s = re.sub(r"\)\s*\(", ")*(", s)
    if len(s) > 200 or not re.fullmatch(r"[\d\s+\-*/().%,a-z]+", s) or not re.search(r"[+\-*/%(]", s.strip().lstrip("-+")):
        return None
    if any(w not in FUNCS and w not in NAMES for w in re.findall(r"(?<![\d.])[a-z]+", re.sub(r"\d+e[+-]?\d+", "1", s))):
        return None
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return n.value
        if isinstance(n, ast.Name) and n.id in NAMES:
            return NAMES[n.id]
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Pow) and (abs(b) > 1000 or abs(a) > 1e9 and abs(b) > 30):
                raise ValueError
            return OPS[type(n.op)](a, b)
        if isinstance(n, ast.UnaryOp) and type(n.op) in OPS:
            return OPS[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FUNCS and len(n.args) == 1 and not n.keywords:
            return FUNCS[n.func.id](ev(n.args[0]))
        raise ValueError
    try:
        v = ev(ast.parse(re.sub(r"\b0+(?=\d)", "", s.strip()), mode="eval"))
        if isinstance(v, complex) or v != v or v in (math.inf, -math.inf) or isinstance(v, int) and v.bit_length() > 2000:
            return None
        return round(v, 10) if isinstance(v, float) else v
    except (ValueError, TypeError, SyntaxError, ZeroDivisionError, OverflowError, RecursionError, MemoryError):
        return None

# ---------------------------------------------------------------- units: how many of the first one make one of these
UNITS = {
    "length": {"mm": .001, "cm": .01, "dm": .1, "m": 1, "km": 1000, "inch": .0254, "foot": .3048, "yard": .9144, "mile": 1609.344, "nautical mile": 1852, "light year": 9.4607304725808e15},
    "weight": {"mg": 1e-6, "g": .001, "kg": 1, "tonne": 1000, "ounce": .028349523125, "pound": .45359237, "stone": 6.35029318},
    "volume": {"ml": .001, "cl": .01, "dl": .1, "litre": 1, "m³": 1000, "teaspoon": .00492892159, "tablespoon": .01478676478, "fluid ounce": .0295735296, "cup": .2365882365, "pint": .473176473, "quart": .946352946, "gallon": 3.785411784},
    "area": {"cm²": 1e-4, "m²": 1, "km²": 1e6, "hectare": 1e4, "acre": 4046.8564224, "square foot": .09290304, "square mile": 2589988.110336},
    "speed": {"m/s": 1, "km/h": 1 / 3.6, "mph": .44704, "knot": .514444444},
    "time": {"ms": .001, "second": 1, "minute": 60, "hour": 3600, "day": 86400, "week": 604800, "month": 2629746, "year": 31556952},
    "data": {"bit": .125, "byte": 1, "KB": 1e3, "MB": 1e6, "GB": 1e9, "TB": 1e12, "KiB": 1024, "MiB": 1024 ** 2, "GiB": 1024 ** 3, "TiB": 1024 ** 4, "Mbit": 125e3, "Gbit": 125e6},
    "energy": {"J": 1, "kJ": 1000, "cal": 4.184, "kcal": 4184, "Wh": 3600, "kWh": 3.6e6},
    "power": {"W": 1, "kW": 1000, "hp": 745.699872},
    "pressure": {"Pa": 1, "hPa": 100, "kPa": 1000, "bar": 1e5, "psi": 6894.757293, "atm": 101325, "mmHg": 133.322387},
    "angle": {"degree": math.pi / 180, "radian": 1},
}
ALSO = {"millimeter": "mm", "millimetre": "mm", "centimeter": "cm", "centimetre": "cm", "meter": "m", "metre": "m", "kilometer": "km", "kilometre": "km", "in": "inch", '"': "inch", "ft": "foot", "feet": "foot", "'": "foot",
        "yd": "yard", "mi": "mile", "nmi": "nautical mile", "ly": "light year", "gram": "g", "gramme": "g", "kilo": "kg", "kilogram": "kg", "milligram": "mg", "ton": "tonne", "t": "tonne", "oz": "ounce", "lb": "pound", "lbs": "pound", "st": "stone",
        "l": "litre", "liter": "litre", "milliliter": "ml", "millilitre": "ml", "tsp": "teaspoon", "tbsp": "tablespoon", "fl oz": "fluid ounce", "floz": "fluid ounce", "pt": "pint", "gal": "gallon", "m3": "m³",
        "m2": "m²", "sqm": "m²", "km2": "km²", "cm2": "cm²", "ha": "hectare", "sqft": "square foot", "sq ft": "square foot", "square feet": "square foot", "square meter": "m²", "square metre": "m²", "ft2": "square foot",
        "kmh": "km/h", "kph": "km/h", "mps": "m/s", "kn": "knot", "s": "second", "sec": "second", "min": "minute", "h": "hour", "hr": "hour", "millisecond": "ms",
        "b": "byte", "kilobyte": "KB", "megabyte": "MB", "gigabyte": "GB", "terabyte": "TB", "joule": "J", "watt": "W", "calorie": "cal", "horsepower": "hp", "deg": "degree", "rad": "radian"}
DEGREES = {"c": "°C", "°c": "°C", "celsius": "°C", "f": "°F", "°f": "°F", "fahrenheit": "°F", "k": "K", "kelvin": "K"}
FOUND = {}
for _kind, _units in UNITS.items():
    for _u in _units:
        FOUND.setdefault(_u.lower(), (_kind, _u))
for _a, _u in ALSO.items():
    FOUND[_a] = next((k, _u) for k, us in UNITS.items() if _u in us)
for _a, (_k, _u) in list(FOUND.items()):
    if _a.isalpha() and len(_a) > 2 or " " in _a:
        FOUND.setdefault(_a + "s", (_k, _u))
        FOUND.setdefault(_a + "es", (_k, _u))
PLURAL = {"foot": "feet", "inch": "inches", "square foot": "square feet"}
USUAL = {"mile": "km", "km": "mile", "foot": "m", "inch": "cm", "cm": "inch", "pound": "kg", "kg": "pound", "ounce": "g", "gallon": "litre", "mph": "km/h", "km/h": "mph", "°F": "°C", "°C": "°F", "yard": "m", "acre": "hectare", "cup": "ml", "stone": "kg"}

def _say(n, u):
    if len(u) > 2 and u.replace(" ", "").isalpha() and u.islower() and abs(n) != 1 and u not in ("mph", "bar", "psi", "atm", "cal", "kcal"):
        u = PLURAL.get(u, u + "s")
    return f"{pretty(n)} {PLURAL.get(u, u) if abs(n) != 1 else u}"

def _degrees(v, a, b):
    c = v if a == "°C" else (v - 32) * 5 / 9 if a == "°F" else v - 273.15
    return c if b == "°C" else c * 9 / 5 + 32 if b == "°F" else c + 273.15

def units(s):
    """"5 miles in km", "72f to c", "180 lb" (then in the unit most people want to know)."""
    m = re.fullmatch(r"(-?[\d.,]+)\s*([a-z°²³/\"' ]+?\d?)(?:\s*(?:=|\bto\b|\bin\b|\binto\b|\bas\b|->)\s*([a-z°²³/ ]+?\d?))?\s*\??", s)
    if not m:
        return None
    raw = m[1]
    raw = raw.replace(",", "") if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", raw) else raw.replace(",", ".")
    try:
        v = float(raw)
    except ValueError:
        return None
    a, b = m[2].strip(), (m[3] or "").strip()
    if a in DEGREES and (not b or b in DEGREES):
        if not b and a in ("k", "c", "f") and " " in s.strip():
            return None                                                     # "5 k" is more likely something else
        u = DEGREES[a]
        w = DEGREES[b] if b else USUAL.get(u, "°C")
        r = round(_degrees(v, u, w), 2)
        return {"text": f"{pretty(v)} {u} = {pretty(r)} {w}", "copy": pretty(r).replace(",", "")}
    fa = FOUND.get(a)
    if not fa:
        return None
    fb = FOUND.get(b) if b else (fa[0], USUAL[fa[1]]) if fa[1] in USUAL else None
    if not fb or fa[0] != fb[0]:
        return None
    r = v * UNITS[fa[0]][fa[1]] / UNITS[fb[0]][fb[1]]
    r = float(f"{r:.7g}")
    return {"text": f"{_say(v, fa[1])} = {_say(round(r, 2) if abs(r) >= 1 else float(f'{r:.4g}'), fb[1])}", "copy": pretty(r).replace(",", "")}

# ---------------------------------------------------------------- dates and times
MONTHS = {m: i % 12 + 1 for i, m in enumerate("january february march april may june july august september october november december jan feb mar apr may jun jul aug sep oct nov dec".split())}
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
FEASTS = {"christmas": (12, 25), "christmas eve": (12, 24), "new year": (1, 1), "new year's": (1, 1), "new years": (1, 1), "halloween": (10, 31), "valentine's day": (2, 14), "valentines day": (2, 14)}

def date(text, now):
    """The next day somebody means with "25 december", "2027-03-01", "friday", "christmas"."""
    t = text.strip().lower().removeprefix("the ").removeprefix("next ")
    def ahead(mo, d, y=None):
        try:
            x = datetime.date(y or now.year, mo, d)
            return x if y or x >= now else datetime.date(now.year + 1, mo, d)
        except ValueError:
            return None
    if t in ("today", "tomorrow", "yesterday"):
        return now + datetime.timedelta({"today": 0, "tomorrow": 1, "yesterday": -1}[t])
    if t in FEASTS:
        return ahead(*FEASTS[t])
    if t in DAYS:
        return now + datetime.timedelta((DAYS.index(t) - now.weekday() - 1) % 7 + 1)
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
    if m:
        return ahead(int(m[2]), int(m[3]), int(m[1]))
    m = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th|\.)?\s+(?:of\s+)?([a-z]+)\.?,?(?:\s+(\d{4}))?", t) or re.fullmatch(r"([a-z]+)\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?(?:\s+(\d{4}))?", t)
    if m:
        d, mo = (m[1], m[2]) if m[1].isdigit() else (m[2], m[1])
        if mo in MONTHS:
            return ahead(MONTHS[mo], int(d), int(m[3]) if m[3] else None)
    return None

def _long(d):
    return f"{DAYS[d.weekday()].capitalize()}, {d.day} {d.strftime('%B')} {d.year}"

def dates(s, now):
    m = re.fullmatch(r"(?:how many\s+)?(?:days?|time)\s+(?:until|till|to|before)\s+(.+?)\??|how long (?:until|till|to)\s+(.+?)\??", s)
    if m and (d := date(m[1] or m[2], now)):
        n = (d - now).days
        return {"text": f"{n} day{'s' * (n != 1)} until {_long(d)}", "copy": str(n)}
    m = re.fullmatch(r"days? (?:since|from)\s+(.+?)\??", s)
    if m and (d := date(m[1], now)):
        if d > now and not re.search(r"\d{4}", m[1]):
            d = d.replace(year=d.year - 1)
        n = (now - d).days
        return {"text": f"{n} day{'s' * (n != 1)} since {_long(d)}", "copy": str(n)} if n >= 0 else None
    m = re.fullmatch(r"(?:what day is\s+)?(\d{1,4}) (days?|weeks?) (from now|ago|from today)\??|in (\d{1,4}) (days?|weeks?)", s)
    if m:
        n = int(m[1] or m[4]) * (7 if (m[2] or m[5]).startswith("w") else 1) * (-1 if m[3] == "ago" else 1)
        d = now + datetime.timedelta(n)
        return {"text": _long(d), "copy": d.isoformat()}
    m = re.fullmatch(r"(?:what day (?:is|was)|when is)\s+(.+?)\??", s)
    if m and (d := date(m[1], now)):
        return {"text": _long(d), "copy": d.isoformat()}
    return None

CITIES = {"new york": "America/New_York", "nyc": "America/New_York", "washington": "America/New_York", "boston": "America/New_York", "miami": "America/New_York", "san francisco": "America/Los_Angeles", "california": "America/Los_Angeles", "seattle": "America/Los_Angeles",
          "la": "America/Los_Angeles", "texas": "America/Chicago", "houston": "America/Chicago", "uk": "Europe/London", "england": "Europe/London", "germany": "Europe/Berlin", "munich": "Europe/Berlin", "france": "Europe/Paris", "spain": "Europe/Madrid", "italy": "Europe/Rome",
          "turkey": "Europe/Istanbul", "ankara": "Europe/Istanbul", "india": "Asia/Kolkata", "delhi": "Asia/Kolkata", "mumbai": "Asia/Kolkata", "china": "Asia/Shanghai", "beijing": "Asia/Shanghai", "japan": "Asia/Tokyo", "osaka": "Asia/Tokyo", "korea": "Asia/Seoul",
          "brazil": "America/Sao_Paulo", "rio": "America/Sao_Paulo", "netherlands": "Europe/Amsterdam", "sweden": "Europe/Stockholm", "greece": "Europe/Athens", "egypt": "Africa/Cairo", "utc": "UTC", "gmt": "UTC"}

def clock(s, moment):
    m = re.fullmatch(r"(?:what(?:'s| is) the )?(?:time|clock)(?: is it)? in ([a-z .'-]+?)\??|what time is it in ([a-z .'-]+?)\??|([a-z .'-]+?) time", s)
    if not m:
        return None
    import zoneinfo
    want = (m[1] or m[2] or m[3]).strip()
    zone = CITIES.get(want) or next((z for z in sorted(zoneinfo.available_timezones()) if "/" in z and not z.startswith("Etc") and z.split("/")[-1].lower().replace("_", " ") == want), None)
    if not zone:
        return None
    try:
        t = moment.astimezone(zoneinfo.ZoneInfo(zone))
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        return None
    off = (t.date() - moment.date()).days
    when = {0: "", 1: ", tomorrow", -1: ", yesterday"}.get(off, "")
    return {"text": f"{t:%H:%M} in {zone.split('/')[-1].replace('_', ' ') if want not in CITIES else want.title() if len(want) > 3 else want.upper()}{when}", "copy": f"{t:%H:%M}"}

def answer(text, moment=None):
    moment = moment or datetime.datetime.now().astimezone()
    s = " ".join(text.strip().lower().split())
    if not s or len(s) > 200:
        return None
    s = re.sub(r"^(?:what is|what's|whats|calc|calculate|convert|=)\s+", "", s)
    r = units(s) or dates(s, moment.date()) or clock(s, moment)
    if r:
        return r
    e = s.rstrip("?= ")
    if not re.search(r"\d", e):
        return None
    v = maths(e)
    if v is None or re.fullmatch(r"[\d-]+", e) and e.count("-") == 2:         # 2026-12-13 is a date, not a sum
        return None
    return {"text": f"{e} = {pretty(v)}", "copy": pretty(v).replace(",", "")}

# ---------------------------------------------------------------- "yt cats": straight to a site's own search
SITES = {"w": ("Wikipedia", "https://en.wikipedia.org/w/index.php?search="), "wiki": ("Wikipedia", "https://en.wikipedia.org/w/index.php?search="), "yt": ("YouTube", "https://www.youtube.com/results?search_query="), "youtube": ("YouTube", "https://www.youtube.com/results?search_query="),
         "gh": ("GitHub", "https://github.com/search?q="), "maps": ("OpenStreetMap", "https://www.openstreetmap.org/search?query="), "img": ("Pictures", "https://duckduckgo.com/?iax=images&ia=images&q="), "images": ("Pictures", "https://duckduckgo.com/?iax=images&ia=images&q="),
         "news": ("News", "https://duckduckgo.com/?iar=news&ia=news&q="), "g": ("Google", "https://www.google.com/search?q="), "google": ("Google", "https://www.google.com/search?q="), "r": ("Reddit", "https://www.reddit.com/search/?q="), "define": ("Wiktionary", "https://en.wiktionary.org/w/index.php?search=")}

def site(q):
    """("YouTube", address, words) for "yt cats", and the address itself for "example.com"."""
    from urllib.parse import quote
    first, _, rest = q.strip().partition(" ")
    if rest.strip() and first.lower() in SITES:
        n, u = SITES[first.lower()]
        return {"name": n, "url": u + quote(rest.strip()), "words": rest.strip()}
    if re.fullmatch(r"(https://)?([a-z0-9-]+\.)+(com|org|net|io|dev|de|uk|eu|fr|es|it|nl|tr|jp|app|gov|edu|info|co|me|tv|ai)(/\S*)?", q.strip(), re.I):
        u = q.strip()
        return {"name": u.removeprefix("https://"), "url": u if u.startswith("https://") else "https://" + u, "words": None}
    return None
