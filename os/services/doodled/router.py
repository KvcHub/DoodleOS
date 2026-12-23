"""Rule-based router: handles simple requests instantly, with no AI.

route(text) returns a dict describing an instant action, or None when the
request should go to the AI model. It never executes anything itself:
doodled decides what to run, so the router stays pure and easy to test.
"""
import ast
import operator
import re

import answers

_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Mod: operator.mod, ast.Pow: operator.pow,
    ast.USub: operator.neg, ast.UAdd: operator.pos,
}

def safe_math(expr):
    """Evaluate + - * / % ** and brackets only. Returns a number or None."""
    expr = (expr.replace("×", "*").replace("÷", "/").replace("−", "-")
                .replace("^", "**").replace(",", ""))
    expr = re.sub(r"(?<=[\d)])\s*x\s*(?=[\d(])", "*", expr)
    if not re.fullmatch(r"[\d\s+\-*/().%]+", expr) or not re.search(r"\d", expr):
        return None
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        return None

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            left, right = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Pow) and abs(right) > 1000:
                raise ValueError("exponent too large")
            return _OPS[type(n.op)](left, right)
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        raise ValueError("not allowed")

    try:
        r = ev(tree)
    except (ValueError, ZeroDivisionError, OverflowError):
        return None
    if isinstance(r, float):
        r = round(r, 8)
        if r.is_integer():
            r = int(r)
    return r

def route(text, app_names=()):
    s = text.strip().lower()
    if not s:
        return None

    m = re.fullmatch(r"(?:open|launch|start)\s+(?:the\s+)?(.+)", s)
    if m:
        want = m.group(1)
        for name in app_names:
            if want in name.lower():
                return {"action": "open_app", "app": name, "text": f"Opening {name}."}

    if re.search(r"\b(dark|night) mode\b", s):
        return {"action": "theme", "value": "dark", "text": "Dark mode on."}
    if re.search(r"\blight mode\b", s):
        return {"action": "theme", "value": "light", "text": "Light mode on."}

    do = lambda name, text, **args: {"action": "do", "name": name, "args": args, "text": text}
    if re.fullmatch(r"(?:please\s+)?(?:take|make)\s+a\s+(?:screenshot|picture of (?:the|my) screen)(?:\s+of\s+(?:the|my)\s+screen)?|screenshot", s):
        return do("take_screenshot", "Take a screenshot.", what="screen")
    m = re.fullmatch(r"(start|stop|end)\s+(?:the\s+|a\s+)?(?:screen\s+)?recording|record\s+(?:the|my)\s+screen", s)
    if m:
        start = (m.group(1) or "start") == "start"
        return do("screen_recording", "Start recording the screen." if start else "Stop the recording.", what="start" if start else "stop")
    m = re.fullmatch(r"(?:turn\s+)?(on|off)?\s*(?:the\s+)?(do not disturb|low[ -]power(?: mode)?|night light)\s*(on|off)?", s)
    if m and (m.group(1) or m.group(3)):
        on, what = (m.group(1) or m.group(3)) == "on", re.sub(r"[ -]", "_", m.group(2).replace(" mode", ""))
        return do("set_switch", f"{m.group(2).capitalize()} {'on' if on else 'off'}.", what=what, on=on)
    m = re.fullmatch(r"(play|pause|next|previous|skip)(?:\s+(?:the\s+)?(?:music|song|track|video))?", s)
    if m and s not in ("next", "previous"):
        return do("media", m.group(1).capitalize() + ".", what={"skip": "next"}.get(m.group(1), m.group(1)))
    if re.fullmatch(r"(?:lock|lock (?:the |my )?(?:screen|computer))", s):
        return do("power", "Lock the screen.", what="lock")

    m = re.search(r"timer (?:for )?(\d+)\s*(s|sec|secs|seconds?|m|min|mins|minutes?)\b", s)
    if m:
        n = int(m.group(1))
        sec = n if m.group(2).startswith("s") else n * 60
        unit = "second" if m.group(2).startswith("s") else "minute"
        return {"action": "timer", "seconds": sec, "text": f"Timer set for {n} {unit}{'s' if n != 1 else ''}."}

    m = re.fullmatch(r"(?:turn\s+)?(wi-?fi|bluetooth)\s+(on|off)|(?:turn\s+)?(on|off)\s+(wi-?fi|bluetooth)", s)
    if m:
        dev = (m.group(1) or m.group(4)).replace("-", "")
        state = m.group(2) or m.group(3)
        return {"action": dev, "value": state, "text": f"{'Wi-Fi' if dev == 'wifi' else 'Bluetooth'} {state}."}

    m = re.fullmatch(r"(?:set\s+)?volume\s+(?:to\s+)?(up|down|mute|unmute|\d{1,3})%?", s)
    if m:
        return {"action": "volume", "value": m.group(1), "text": f"Volume {m.group(1)}."}

    r = answers.answer(text)                          # sums, units, dates, the time elsewhere
    if r:
        return {"action": "answer", **r}

    return None
