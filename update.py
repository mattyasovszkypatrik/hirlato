#!/usr/bin/env python3
"""Hírlátó: RSS-hírek gyűjtése, Claude-os válogatás + magyar összefoglalás, statikus oldal generálása."""
import json, os, re, sys, html
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

CATS = ["Politika", "Választások", "Gazdaság", "Sport", "Környezet", "Tudomány", "Kultúra"]
MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5")
MAX_AGE_H = 40
TARGET = 20
HU_MONTHS = ["jan.", "febr.", "márc.", "ápr.", "máj.", "jún.", "júl.", "aug.", "szept.", "okt.", "nov.", "dec."]
HU_DAYS = ["hétfő", "kedd", "szerda", "csütörtök", "péntek", "szombat", "vasárnap"]
HU_MONTHS_LONG = ["január", "február", "március", "április", "május", "június", "július",
                  "augusztus", "szeptember", "október", "november", "december"]


def clean(t):
    t = re.sub(r"<[^>]+>", " ", t or "")
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def fetch(feeds, now):
    import feedparser
    cutoff = now - timedelta(hours=MAX_AGE_H)
    out, seen = [], set()
    for f in feeds:
        try:
            d = feedparser.parse(f["url"], agent="Mozilla/5.0 (compatible; HirlatoBot/1.0)")
        except Exception as e:  # egy hibás csatorna nem állíthatja le a futást
            print("HIBA csatorna:", f["url"], e, file=sys.stderr)
            continue
        n = 0
        for e in d.entries:
            link, title = e.get("link", ""), clean(e.get("title"))
            if not link.startswith("https://") or not title:
                continue
            ts = e.get("published_parsed") or e.get("updated_parsed")
            when = datetime(*ts[:6], tzinfo=timezone.utc) if ts else now
            if when < cutoff:
                continue
            key = re.sub(r"\W+", "", title.lower())[:70]
            if key in seen:
                continue
            seen.add(key)
            out.append({"id": len(out), "source": f["source"], "section": f["section"], "title": title,
                        "summary": clean(e.get("summary"))[:350], "link": link, "when": when})
            n += 1
            if n >= f.get("max", 10):
                break
        print(f"{f['source']} / {f['section']}: {n} hír", file=sys.stderr)
    return out


SYSTEM = f"""Te egy magyar nyelvű nemzetközi hírportál szerkesztője vagy. A kapott, számozott hírjelöltekből
kiválasztod a világ legfontosabb, legrelevánsabb és legérdekesebb híreit.
Szabályok:
- Pontosan {TARGET} hírt válassz (ha kevesebb jó van, annyit), rovatok szerint kiegyensúlyozva. Rovatok: {', '.join(CATS)}.
  A "Választások" rovatba csak a szavazásokkal, jelöltekkel, eredményekkel, kampányokkal kapcsolatos hírek kerülnek.
- Csak jelentős hír kell. Kerüld a bulvárt, a pletykát, a kattintásvadász, szponzorált vagy életmód-tartalmat,
  a sztárok magánéletét, a horoszkópot, a vásárlási tippeket. Ugyanarról az eseményről csak egy hír legyen.
- Minden hírhez: t = tömör magyar cím, s = 2 mondatos magyar összefoglaló SAJÁT SZAVAKKAL (nincs idézet, nem fordítod
  szó szerint, és kizárólag a megadott cím és kivonat alapján dolgozol: semmit ne tégy hozzá, amit nem tartalmaz),
  c = rovat, id = a jelölt száma.
- Pontosan egy hír kapjon hero:true jelölést: a nap legfontosabb hírét.
- Kizárólag érvényes JSON-t adj vissza, magyarázat és kódblokk nélkül:
{{"items":[{{"id":0,"c":"Politika","t":"...","s":"...","hero":false}}]}}"""


def select(cands):
    import anthropic
    client = anthropic.Anthropic()
    lines = [f"[{c['id']}] ({c['source']}, {c['section']}) {c['title']} — {c['summary']}" for c in cands]
    msg = client.messages.create(model=MODEL, max_tokens=8000, system=SYSTEM,
                                 messages=[{"role": "user", "content": "Hírjelöltek:\n" + "\n".join(lines)}])
    txt = "".join(b.text for b in msg.content if b.type == "text").strip()
    txt = re.sub(r"^```(?:json)?|```$", "", txt, flags=re.M).strip()
    return json.loads(txt)["items"]


def mock_select(cands):
    picked, per = [], {}
    for c in cands:
        if per.get(c["section"], 0) < 3:
            per[c["section"]] = per.get(c["section"], 0) + 1
            picked.append({"id": c["id"], "c": c["section"], "t": c["title"], "s": c["summary"], "hero": not picked})
    return picked


def build(picked, cands, now):
    by_id = {c["id"]: c for c in cands}
    items, used = [], set()
    for p in picked:
        c = by_id.get(p.get("id"))
        if not c or c["id"] in used or p.get("c") not in CATS:
            continue
        if not isinstance(p.get("t"), str) or not isinstance(p.get("s"), str):
            continue
        used.add(c["id"])
        loc = c["when"].astimezone(ZoneInfo("Europe/Budapest"))
        items.append({"c": p["c"], "t": p["t"].strip(), "s": p["s"].strip(), "src": c["source"],
                      "u": c["link"], "d": f"{HU_MONTHS[loc.month-1]} {loc.day}.", "hero": bool(p.get("hero"))})
    if len(items) < 8:
        raise RuntimeError(f"Túl kevés érvényes hír ({len(items)})")
    heroes = [i for i in items if i["hero"]]
    for i in items:
        i["hero"] = False
    (heroes[0] if heroes else items[0])["hero"] = True
    loc = now.astimezone(ZoneInfo("Europe/Budapest"))
    return {"items": items,
            "date": f"{loc.year}. {HU_MONTHS_LONG[loc.month-1]} {loc.day}., {HU_DAYS[loc.weekday()]}",
            "updated": loc.strftime("%Y. %m. %d. %H:%M")}


def render(data):
    tpl = Path("template.html").read_text(encoding="utf-8")
    js = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    out = Path("site"); out.mkdir(exist_ok=True)
    (out / "index.html").write_text(tpl.replace("/*DATA*/null", js), encoding="utf-8")
    (out / "news.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def main():
    mock = "--mock" in sys.argv
    now = datetime.now(timezone.utc)
    if "--fixture" in sys.argv:  # offline teszt: cands.json
        cands = json.loads(Path(sys.argv[sys.argv.index("--fixture") + 1]).read_text())
        for c in cands:
            c["when"] = now
    else:
        cands = fetch(json.loads(Path("feeds.json").read_text()), now)
    if len(cands) < 15:
        raise RuntimeError(f"Kevés jelölt ({len(cands)}), a csatornák nem elérhetők?")
    picked = mock_select(cands) if mock else select(cands)
    data = build(picked, cands, now)
    render(data)
    print(f"Kész: {len(data['items'])} hír, {data['updated']}")


if __name__ == "__main__":
    main()
