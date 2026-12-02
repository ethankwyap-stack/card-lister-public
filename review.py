#!/usr/bin/env python3
"""The review page. Look at every card he owns, set its condition, tick what to sell.

    python3 review.py     -> http://localhost:4750

Reads and writes cards.db. Nothing else runs on 4750.

ponytail: http.server, not Flask. The venv has no web framework and this is one
table on one machine for one person. Add a framework when there are two pages.
"""
import html as _html
import json, pathlib, sqlite3, sys, urllib.parse, webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

import price

HERE = pathlib.Path(__file__).parent
DB = HERE / "cards.db"
CARDS = HERE / "cards"
PORT = 4750

# Only these columns may be written from the page. Anything else is a bug or an
# attack, and either way it must not reach the SQL.
EDITABLE = {"condition", "selected", "status"}


def rows(db):
    """Every card, A-Z. He organises his cards alphabetically, so the page matches."""
    db.row_factory = sqlite3.Row
    return db.execute(
        "select * from cards order by name collate nocase, number").fetchall()


def edit(db, card_key, field, value):
    """Change one field on one card. Returns the card's new chosen_price."""
    if field not in EDITABLE:
        raise ValueError(f"not an editable column: {field!r}")
    if field == "condition" and value not in price.CONDITIONS:
        raise ValueError(f"not a known condition: {value!r}")

    db.execute(f"update cards set {field}=? where card_key=?", (value, card_key))
    if field == "condition":
        market = db.execute("select market_price from cards where card_key=?",
                            (card_key,)).fetchone()[0]
        new = price.chosen(market, value)
        db.execute("update cards set chosen_price=? where card_key=?",
                   (new, card_key))
    else:
        new = db.execute("select chosen_price from cards where card_key=?",
                         (card_key,)).fetchone()[0]
    db.commit()
    return new


def flagged(db):
    """Cards the ear could not settle. He decides these; nothing is guessed."""
    db.row_factory = sqlite3.Row
    return db.execute("select * from flagged order by source, card_num").fetchall()


# What he can pick on a flagged card. The ear gets the finish wrong as often as
# the name, and a plain card priced as a holo is the expensive kind of mistake.
FINISHES = {"normal": "plain", "holofoil": "holo",
            "reverseHolofoil": "reverse holo"}


def fix(db, source, card_num, name, number, set_name=None, variant=None):
    """He named a flagged card. Price it, add it, drop the flag."""
    # Each request opens its own connection, so this cannot rely on flagged()
    # having set the factory. Without it the row is a plain tuple and
    # row["variant"] raises "tuple indices must be integers".
    db.row_factory = sqlite3.Row
    row = db.execute("select * from flagged where source=? and card_num=?",
                     (source, card_num)).fetchone()
    if row is None:
        raise ValueError("no such flagged card")
    if variant not in FINISHES:
        variant = row["variant"] or "normal"
    info = price.lookup({"name": name, "number": number, "set": set_name,
                         "variant": variant})
    if not info or not info["market_price"]:
        raise ValueError(f"no card called {name!r} numbered {number} - "
                         "type the name on its own, no set and no finish")
    price.save(db, info, row["qty"] or 1, row["thumb"], source)
    db.execute("delete from flagged where source=? and card_num=?",
               (source, card_num))
    db.commit()
    return f"{info['name']} ({info['set_name']} {info['number']})"


def flag_html(db):
    """The 'needs you' strip. Empty string when nothing is flagged, so the page
    is unchanged on a clean run."""
    fl = flagged(db)
    if not fl:
        return ""

    def one(r):
        opts = "".join(
            '<option value="{}|{}|{}">{} &mdash; {} {}</option>'.format(
                _html.escape(o["name"]), _html.escape(o["number"]),
                _html.escape(o["set"]), _html.escape(o["name"]),
                _html.escape(o["set"]), _html.escape(o["number"]))
            for o in json.loads(r["options"] or "[]"))
        thumb = pathlib.Path(r["thumb"]).name if r["thumb"] else ""
        pic = ('<img src="/thumb/' + urllib.parse.quote(thumb) + '">' if thumb
               else '<div class=nopic>no photo</div>')
        many = f' &nbsp;x{r["qty"]}' if (r["qty"] or 1) > 1 else ""
        picker = ('<option value="">- pick the card -</option>' + opts if opts
                  else '<option value="">- nothing matched -</option>')
        heard_var = r["variant"] or "normal"
        fins = "".join(
            '<option value="{}"{}>{}</option>'.format(
                v, " selected" if v == heard_var else "", label)
            for v, label in FINISHES.items())
        return (
            '<div class=flag data-source="' + _html.escape(r["source"] or "")
            + '" data-num="' + str(r["card_num"]) + '">' + pic
            + '<div><div class=heard>heard: &ldquo;'
            + _html.escape(r["heard"] or "?") + '&rdquo; &nbsp;<b>'
            + _html.escape(r["number"] or "?") + '</b> out of <b>'
            + _html.escape(r["total"] or "?") + '</b>' + many + '</div>'
            '<div class=frow><select class=pick>' + picker + '</select>'
            '<input class=fname placeholder="or type the name" size=16>'
            '<input class=fnum placeholder="number" size=5>'
            '<select class=fvar>' + fins + '</select>'
            '<button class=fixit>fix</button><span class=msg></span>'
            '</div></div></div>')

    return ('<section id=flags><h2>' + str(len(fl))
            + ' card(s) need you &mdash; the ear was not sure</h2>'
            + "".join(one(r) for r in fl) + '</section>')


def remove(db, card_key):
    """Delete one card. Its run_cards rows go too, or the next price.py run
    would resurrect it with the old count."""
    n = db.execute("delete from cards where card_key=?", (card_key,)).rowcount
    if not n:
        raise ValueError("no such card")
    db.execute("delete from run_cards where card_key=?", (card_key,))
    db.commit()
    return n


def set_qty(db, card_key, qty):
    """He counted by hand. qty is the sum of run_cards, so the hand count goes
    in as its own 'hand' source - a rerun of a video then cannot undo it."""
    if not isinstance(qty, int) or qty < 1:
        raise ValueError("qty must be a whole number, 1 or more - use x to remove")
    videos = db.execute("select coalesce(sum(qty),0) from run_cards "
                        "where card_key=? and source!='hand'", (card_key,)).fetchone()[0]
    if not db.execute("update cards set qty=? where card_key=?",
                      (qty, card_key)).rowcount:
        raise ValueError("no such card")
    db.execute("INSERT OR REPLACE INTO run_cards VALUES ('hand',?,?)",
               (card_key, qty - videos))
    db.commit()
    return qty


def page(db):
    all_rows = rows(db)
    conds = list(price.CONDITIONS)
    letters = sorted({(r["name"] or "?")[0].upper() for r in all_rows})
    total = sum((r["chosen_price"] or 0) * (r["qty"] or 1) for r in all_rows)
    copies = sum(r["qty"] or 1 for r in all_rows)

    def cell(r):
        k = _html.escape(r["card_key"])
        thumb = pathlib.Path(r["frame_path"]).name if r["frame_path"] else ""
        opts = "".join(
            f'<option{" selected" if c == r["condition"] else ""}>{c}</option>'
            for c in conds)
        qty = r["qty"] or 1
        variant = "" if r["variant"] == "normal" else f' <b>{r["variant"]}</b>'
        return f'''
<tr data-key="{k}" data-name="{_html.escape((r["name"] or "").lower())}"
    data-price="{r["chosen_price"] or 0}" data-letter="{(r["name"] or "?")[0].upper()}"
    data-status="{r["status"]}" data-variant="{r["variant"] or "normal"}">
  <td><input type=checkbox class=sel {"checked" if r["selected"] else ""}></td>
  <td class=thumb>{f'<img src="/thumb/{urllib.parse.quote(thumb)}" loading=lazy>' if thumb else "&mdash;"}</td>
  <td class=name>{_html.escape(r["name"] or "?")}{variant}
      <span class=qbox><button class=qm>&minus;</button><span class=qty>x{qty}</span><button class=qp>+</button></span>
      <div class=sub>{_html.escape(r["set_name"] or "")} &middot; {_html.escape(r["number"] or "")}</div></td>
  <td class=num>${r["market_price"]:.2f}</td>
  <td><select class=cond>{opts}</select></td>
  <td class="num chosen">${r["chosen_price"]:.2f}</td>
  <td class=st>{r["status"]}</td>
  <td>{f'<a href="{_html.escape(r["tcg_url"])}" target=_blank rel=noreferrer>TCG</a>' if r["tcg_url"] else ""}</td>
  <td><button class=del title="remove this card">&times;</button></td>
</tr>'''

    jump = " ".join(f'<a href="#" data-jump="{L}">{L}</a>' for L in letters)
    return f"""<!doctype html><meta charset=utf-8>
<title>Card review</title>
<style>
 :root {{ color-scheme: dark; }}
 body {{ background:#111; color:#eee; font:14px system-ui,sans-serif; margin:0 }}
 header {{ position:sticky; top:0; background:#191919; border-bottom:1px solid #333;
          padding:12px 16px; z-index:2 }}
 h1 {{ font-size:16px; margin:0 0 8px }}
 .bar {{ display:flex; gap:8px; flex-wrap:wrap; align-items:center }}
 input, select {{ background:#222; color:#eee; border:1px solid #444;
                 border-radius:6px; padding:5px 7px; font:inherit }}
 .jump {{ margin-top:8px; font-size:12px; letter-spacing:2px }}
 .jump a {{ color:#8ab4f8; text-decoration:none }}
 table {{ border-collapse:collapse; width:100%; }}
 th, td {{ padding:7px 10px; border-bottom:1px solid #262626; text-align:left;
          vertical-align:middle }}
 th {{ position:sticky; top:96px; background:#191919; font-size:12px; color:#999;
      cursor:pointer; z-index:1 }}
 img {{ width:44px; border-radius:3px; display:block }}
 .num {{ text-align:right; font-variant-numeric:tabular-nums }}
 .chosen {{ color:#7ee787; font-weight:600 }}
 .sub {{ color:#888; font-size:12px }}
 .qty {{ background:#3a2f00; color:#ffd24a; border-radius:4px; padding:1px 5px;
        font-size:11px; margin-left:4px }}
 .qbox {{ white-space:nowrap }}
 .qm, .qp {{ background:none; border:1px solid #444; color:#ccc; border-radius:4px;
            padding:0 6px; cursor:pointer; margin-left:4px }}
 .name b {{ color:#c792ea; font-weight:600 }}
 tr.hide {{ display:none }}
 #flags {{ background:#2a1f1f; border-bottom:1px solid #5a3030; padding:12px 16px }}
 #flags h2 {{ font-size:14px; margin:0 0 10px; color:#ffb4a2 }}
 .flag {{ display:flex; gap:12px; align-items:center; padding:6px 0 }}
 .flag img {{ width:56px; border-radius:3px }}
 .nopic {{ width:56px; height:78px; background:#333; border-radius:3px; color:#777;
          font-size:10px; display:flex; align-items:center; justify-content:center }}
 .heard {{ color:#ddd; margin-bottom:5px }}
 .frow {{ display:flex; gap:6px; flex-wrap:wrap; align-items:center }}
 .msg {{ font-size:12px; color:#7ee787 }}
 .msg.bad {{ color:#ff8080 }}
 .del {{ background:none; border:1px solid #444; color:#888; border-radius:6px;
        padding:2px 7px; cursor:pointer; line-height:1 }}
 .del:hover {{ border-color:#a33; color:#ff8080 }}
 #tot {{ margin-left:auto; color:#7ee787; font-weight:600 }}
</style>
<header>
  <h1>Card review &nbsp;<span style=color:#888>{len(all_rows)} kinds &middot; {copies} cards</span></h1>
  <div class=bar>
    <input id=q placeholder="search name..." size=18>
    <input id=min type=number step=0.01 placeholder="min $" size=6 style=width:80px>
    <input id=max type=number step=0.01 placeholder="max $" size=6 style=width:80px>
    <select id=stat><option value="">all</option><option>unlisted</option>
      <option>listed</option><option>sold</option></select>
    <select id=fin><option value="">any finish</option><option value=normal>normal</option>
      <option value=holofoil>holo</option><option value=reverseHolofoil>reverse holo</option></select>
    <select id=order><option value=az>A-Z</option><option value=hi>highest $</option>
      <option value=lo>lowest $</option></select>
    <label><input type=checkbox id=onlysel> only ticked</label>
    <button id=all>tick all shown</button>
    <button id=none>untick all shown</button>
    <span id=tot>${total:.2f}</span>
  </div>
  <div class=jump>{jump}</div>
</header>
{flag_html(db)}
<table>
<thead><tr><th></th><th></th><th data-sort=name>card</th><th data-sort=market class=num>market</th>
<th>condition</th><th data-sort=price class=num>your price</th><th>status</th><th></th><th></th></tr></thead>
<tbody>{"".join(cell(r) for r in all_rows)}</tbody>
</table>
<script>
const $ = s => document.querySelector(s);
const trs = [...document.querySelectorAll('tbody tr')];

function post(key, field, value, tr) {{
  fetch('/set', {{method:'POST', headers:{{'Content-Type':'application/json'}},
    body: JSON.stringify({{key, field, value}})}})
    .then(r => r.json())
    .then(d => {{ if (tr && d.chosen != null) {{
        tr.querySelector('.chosen').textContent = '$' + d.chosen.toFixed(2);
        tr.dataset.price = d.chosen; total();
    }} }});
}}

function total() {{
  let t = 0;
  trs.filter(tr => !tr.classList.contains('hide')).forEach(tr =>
    t += +tr.dataset.price * +tr.querySelector('.qty').textContent.slice(1));
  $('#tot').textContent = '$' + t.toFixed(2);
}}

function filter() {{
  const q = $('#q').value.toLowerCase(), lo = parseFloat($('#min').value),
        hi = parseFloat($('#max').value), st = $('#stat').value,
        only = $('#onlysel').checked, fin = $('#fin').value;
  trs.forEach(tr => {{
    const p = +tr.dataset.price;
    const ok = tr.dataset.name.includes(q)
      && (isNaN(lo) || p >= lo) && (isNaN(hi) || p <= hi)
      && (!st || tr.dataset.status === st)
      && (!fin || tr.dataset.variant === fin)
      && (!only || tr.querySelector('.sel').checked);
    tr.classList.toggle('hide', !ok);
  }});
  total();
}}
['q','min','max','stat','onlysel','fin'].forEach(id =>
  $('#'+id).addEventListener('input', filter));

document.querySelectorAll('[data-jump]').forEach(a => a.onclick = e => {{
  e.preventDefault();
  const t = trs.find(tr => tr.dataset.letter === a.dataset.jump && !tr.classList.contains('hide'));
  if (t) t.scrollIntoView({{block:'center'}});
}});

let dir = 1;
document.querySelectorAll('[data-sort]').forEach(th => th.onclick = () => {{
  const how = th.dataset.sort; dir = -dir;
  const body = $('tbody');
  trs.sort((a, b) => how === 'name'
      ? dir * a.dataset.name.localeCompare(b.dataset.name)
      : dir * (+a.dataset.price - +b.dataset.price))
    .forEach(tr => body.appendChild(tr));
}});
$('#order').onchange = e => {{
  const o = e.target.value, body = $('tbody');
  trs.sort((a, b) => o === 'az' ? a.dataset.name.localeCompare(b.dataset.name)
      : (o === 'hi' ? 1 : -1) * (+b.dataset.price - +a.dataset.price))
    .forEach(tr => body.appendChild(tr));
}};

document.addEventListener('change', e => {{
  const tr = e.target.closest('tr'); if (!tr) return;
  if (e.target.classList.contains('cond'))
    post(tr.dataset.key, 'condition', e.target.value, tr);
  if (e.target.classList.contains('sel'))
    post(tr.dataset.key, 'selected', e.target.checked ? 1 : 0, tr);
}});

$('#all').onclick = () => bulk(true);
$('#none').onclick = () => bulk(false);
function bulk(on) {{
  trs.filter(tr => !tr.classList.contains('hide')).forEach(tr => {{
    const c = tr.querySelector('.sel');
    if (c.checked !== on) {{ c.checked = on; post(tr.dataset.key, 'selected', on ? 1 : 0, tr); }}
  }});
}}
total();

document.addEventListener('click', e => {{
  const up = e.target.classList.contains('qp');
  if (!up && !e.target.classList.contains('qm')) return;
  const tr = e.target.closest('tr'), q = tr.querySelector('.qty');
  const n = +q.textContent.slice(1) + (up ? 1 : -1);
  if (n < 1) return;
  fetch('/qty', {{method:'POST', headers:{{'Content-Type':'application/json'}},
    body: JSON.stringify({{key: tr.dataset.key, qty: n}})}})
    .then(r => r.json())
    .then(d => {{ if (d.error) {{ alert(d.error); return; }}
                 q.textContent = 'x' + d.qty; total(); }});
}});

document.addEventListener('click', e => {{
  if (!e.target.classList.contains('del')) return;
  const tr = e.target.closest('tr');
  const what = tr.dataset.name;
  if (!confirm('Remove ' + what + ' from your collection?')) return;
  fetch('/delete', {{method:'POST', headers:{{'Content-Type':'application/json'}},
    body: JSON.stringify({{key: tr.dataset.key}})}})
    .then(r => r.json())
    .then(d => {{ if (d.error) {{ alert(d.error); return; }}
                 tr.remove(); trs.splice(trs.indexOf(tr), 1); total(); }});
}});

document.querySelectorAll('.fixit').forEach(b => b.onclick = () => {{
  const box = b.closest('.flag'), msg = box.querySelector('.msg');
  const picked = box.querySelector('.pick').value.split('|');
  const typed = box.querySelector('.fname').value.trim();
  const name = typed || picked[0];
  const number = box.querySelector('.fnum').value.trim() || picked[1] || '';
  const set = typed ? '' : (picked[2] || '');
  if (!name) {{ msg.className='msg bad'; msg.textContent='pick one or type a name'; return; }}
  msg.className = 'msg'; msg.textContent = 'looking up...';
  fetch('/fix', {{method:'POST', headers:{{'Content-Type':'application/json'}},
    body: JSON.stringify({{source: box.dataset.source, card_num: +box.dataset.num,
                          name, number, set,
                          variant: box.querySelector('.fvar').value}})}})
    .then(r => r.json())
    .then(d => {{
      if (d.error) {{ msg.className='msg bad'; msg.textContent = d.error; return; }}
      msg.textContent = 'added ' + d.added + ' - reload to see it';
      b.disabled = true;
    }});
}});
</script>"""


class Handler(BaseHTTPRequestHandler):
    def _send(self, body, ctype, code=200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/thumb/"):
            # Only a bare filename inside cards/ — never a path he can climb out of.
            # Card keys contain spaces ("steam siege"), so the browser sends
            # them percent-encoded. Decode BEFORE looking on disk.
            name = pathlib.Path(urllib.parse.unquote(self.path[7:])).name
            f = CARDS / name
            if not f.is_file():
                return self._send(b"no such card photo", "text/plain", 404)
            return self._send(f.read_bytes(), "image/png")
        if self.path not in ("/", "/index.html"):
            return self._send(b"not found", "text/plain", 404)
        with sqlite3.connect(DB) as db:
            self._send(page(db).encode(), "text/html; charset=utf-8")

    def do_POST(self):
        if self.path == "/fix":
            n = int(self.headers.get("Content-Length", 0))
            try:
                m = json.loads(self.rfile.read(n))
                with sqlite3.connect(DB) as db:
                    added = fix(db, m["source"], m["card_num"], m["name"],
                                m.get("number"), m.get("set") or None,
                                m.get("variant"))
            except Exception as e:
                return self._send(json.dumps({"error": str(e)}).encode(),
                                  "application/json", 400)
            return self._send(json.dumps({"added": added}).encode(),
                              "application/json")
        if self.path == "/delete":
            n = int(self.headers.get("Content-Length", 0))
            try:
                m = json.loads(self.rfile.read(n))
                with sqlite3.connect(DB) as db:
                    remove(db, m["key"])
            except Exception as e:
                return self._send(json.dumps({"error": str(e)}).encode(),
                                  "application/json", 400)
            return self._send(b'{"ok":1}', "application/json")
        if self.path == "/qty":
            n = int(self.headers.get("Content-Length", 0))
            try:
                m = json.loads(self.rfile.read(n))
                with sqlite3.connect(DB) as db:
                    q = set_qty(db, m["key"], m["qty"])
            except Exception as e:
                return self._send(json.dumps({"error": str(e)}).encode(),
                                  "application/json", 400)
            return self._send(json.dumps({"qty": q}).encode(), "application/json")
        if self.path != "/set":
            return self._send(b"not found", "text/plain", 404)
        n = int(self.headers.get("Content-Length", 0))
        try:
            msg = json.loads(self.rfile.read(n))
            with sqlite3.connect(DB) as db:
                new = edit(db, msg["key"], msg["field"], msg["value"])
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
            return self._send(json.dumps({"error": str(e)}).encode(),
                              "application/json", 400)
        self._send(json.dumps({"chosen": new}).encode(), "application/json")

    def log_message(self, *a):
        pass          # ponytail: the terminal stays readable; errors still raise


def main():
    if not DB.exists():
        sys.exit(f"No {DB}. Run price.py first.")
    url = f"http://localhost:{PORT}"
    print(f"Card review -> {url}    (ctrl-C to stop)")
    webbrowser.open(url)
    # localhost only: this is his card collection, not a public site.
    HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
