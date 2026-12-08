import sqlite3, random, time, datetime
from flask import Flask, request, session, jsonify, render_template, g
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "change-this-secret"
DB = "gamezone.db"

# ---------- database ----------
def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d:
        d.close()

def init_db():
    c = sqlite3.connect(DB)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS players(id INTEGER PRIMARY KEY, username TEXT UNIQUE,
        password TEXT, display_name TEXT, created TEXT);
    CREATE TABLE IF NOT EXISTS scores(id INTEGER PRIMARY KEY, player_id INT, game TEXT,
        points INT, seconds INT, played_at TEXT);""")
    c.commit(); c.close()

# ---------- game registry: add a new game = add one class here + one entry in app.js ----------
GAMES = {}
def register(cls):
    GAMES[cls.id] = cls()
    return cls

class Game:
    id = title = about = ""
    def start(self):            # -> (state, view)
        raise NotImplementedError
    def move(self, s, d):       # -> (state, view, done, points)
        raise NotImplementedError

@register
class SnakeWaterGun(Game):
    id, title, about = "snake", "Snake Water Gun", "First to 3 points wins."
    BEATS = {"snake": "water", "water": "gun", "gun": "snake"}   # key beats value
    def start(self):
        return {"you": 0, "cpu": 0}, {"msg": "Pick one! First to 3 points wins.", "you": 0, "cpu": 0}
    def move(self, s, d):
        you, cpu = d.get("choice"), random.choice(list(self.BEATS))
        if you not in self.BEATS:
            return s, {"msg": "Invalid choice", "you": s["you"], "cpu": s["cpu"]}, False, 0
        if you == cpu: res = "Draw - no point"
        elif self.BEATS[you] == cpu: s["you"] += 1; res = "You get a point!"
        else: s["cpu"] += 1; res = "Computer gets a point"
        v = {"msg": f"You: {you} | CPU: {cpu} - {res}", "you": s["you"], "cpu": s["cpu"]}
        if s["you"] == 3: v["msg"] += " - YOU WIN THE GAME!"; return s, v, True, 30
        if s["cpu"] == 3: v["msg"] += " - Computer wins the game"; return s, v, True, 0
        return s, v, False, 0

@register
class TicTacToe(Game):
    id, title, about = "ttt", "Tic-Tac-Toe", "You are X. Beat the computer."
    LINES = [(0,1,2),(3,4,5),(6,7,8),(0,3,6),(1,4,7),(2,5,8),(0,4,8),(2,4,6)]
    def winner(self, b):
        for a, c, d in self.LINES:
            if b[a] and b[a] == b[c] == b[d]: return b[a]
    def line(self, b):
        return next((list(l) for l in self.LINES if b[l[0]] and b[l[0]] == b[l[1]] == b[l[2]]), None)
    def cpu_cell(self, b):
        free = [i for i in range(9) if not b[i]]
        for mark in ("O", "X"):   # win first, then block
            for i in free:
                b[i] = mark; w = self.winner(b); b[i] = ""
                if w: return i
        return random.choice(free)
    def start(self):
        return {"b": [""] * 9}, {"b": [""] * 9, "msg": "Your move"}
    def move(self, s, d):
        b, i = s["b"], d.get("cell", -1)
        if not (isinstance(i, int) and 0 <= i < 9) or b[i]:
            return s, {"b": b, "msg": "Pick an empty cell"}, False, 0
        b[i] = "X"
        if not self.winner(b) and "" in b:
            b[self.cpu_cell(b)] = "O"
        w = self.winner(b)
        if w == "X": return s, {"b": b, "msg": "You win!", "line": self.line(b)}, True, 30
        if w == "O": return s, {"b": b, "msg": "Computer wins", "line": self.line(b)}, True, 0
        if "" not in b: return s, {"b": b, "msg": "Draw"}, True, 10
        return s, {"b": b, "msg": "Your move"}, False, 0

@register
class NumberGuess(Game):
    id, title, about = "guess", "Number Guess", "Guess the number between 1 and 100."
    def start(self):
        return {"n": random.randint(1, 100), "t": 0}, {"msg": "I'm thinking of a number 1-100"}
    def move(self, s, d):
        try: g_ = int(d.get("guess"))
        except (TypeError, ValueError): return s, {"msg": "Enter a number"}, False, 0
        s["t"] += 1
        if g_ == s["n"]:
            return s, {"msg": f"Correct in {s['t']} tries!"}, True, max(10, 100 - s["t"] * 10)
        return s, {"msg": f"{'Too low' if g_ < s['n'] else 'Too high'} (tries: {s['t']})"}, False, 0

@register
class MemoryMatch(Game):
    id, title, about = "memory", "Memory Match", "Flip cards and find all 6 pairs."
    def start(self):
        cards = list("🍎🍌🍇🍒🍋🍉") * 2
        random.shuffle(cards)
        return {"c": cards, "done": [], "first": None, "m": 0}, {"n": 12, "msg": "Flip a card"}
    def move(self, s, d):
        i = d.get("i")
        if not (isinstance(i, int) and 0 <= i < 12) or i in s["done"] or i == s["first"]:
            return s, {"msg": ""}, False, 0
        c = s["c"]
        if s["first"] is None:
            s["first"] = i
            return s, {"show": [[i, c[i]]], "msg": ""}, False, 0
        j, s["first"] = s["first"], None
        s["m"] += 1
        view = {"show": [[i, c[i]]], "msg": f"Moves: {s['m']}"}
        if c[i] == c[j]:
            s["done"] += [i, j]
            if len(s["done"]) == 12:
                view["msg"] = f"All matched in {s['m']} moves!"
                return s, view, True, max(10, 100 - s["m"] * 5)
        else:
            view["hide"] = [i, j]
        return s, view, False, 0

@register
class WordScramble(Game):
    id, title, about = "word", "Word Scramble", "Unscramble 5 words."
    WORDS = ["python", "planet", "garden", "puzzle", "rocket", "monkey", "bridge", "guitar", "castle", "winter"]
    def scramble(self, w):
        l = list(w)
        while "".join(l) == w: random.shuffle(l)
        return "".join(l)
    def start(self):
        w = random.choice(self.WORDS)
        return {"w": w, "r": 0, "ok": 0}, {"scrambled": self.scramble(w), "msg": "Round 1/5"}
    def move(self, s, d):
        right = str(d.get("answer", "")).strip().lower() == s["w"]
        s["ok"] += right; s["r"] += 1
        res = "Correct!" if right else f"It was '{s['w']}'"
        if s["r"] >= 5:
            return s, {"scrambled": "", "msg": f"{res} Score {s['ok']}/5"}, True, s["ok"] * 20
        s["w"] = random.choice(self.WORDS)
        return s, {"scrambled": self.scramble(s["w"]), "msg": f"{res} Round {s['r']+1}/5"}, False, 0

def total_points(uid):
    return db().execute("SELECT COALESCE(SUM(points),0) FROM scores WHERE player_id=?", (uid,)).fetchone()[0]

def level_of(total):   # level n -> n+1 needs 100*n points (max level 100)
    lv = 1
    while lv < 100 and total >= 50 * lv * (lv + 1):
        lv += 1
    return lv

# ---------- routes ----------
@app.get("/")
def index():
    return render_template("index.html")

@app.get("/api/games")
def games():
    return jsonify([{"id": x.id, "title": x.title, "about": x.about, "icon": f"/static/img/{x.id}.png"} for x in GAMES.values()])

@app.post("/api/game/<gid>/start")
def start(gid):
    if gid not in GAMES: return jsonify(error="No such game"), 404
    s, v = GAMES[gid].start()
    session["play"] = {"id": gid, "s": s, "t0": time.time()}
    return jsonify(v)

@app.post("/api/game/<gid>/move")
def move(gid):
    p = session.get("play")
    if not p or p["id"] != gid: return jsonify(error="Start the game first"), 400
    s, v, done, pts = GAMES[gid].move(p["s"], request.get_json(silent=True) or {})
    p["s"] = s; session["play"] = p
    if done:
        secs = int(time.time() - p["t0"])
        v.update(done=True, points=pts)
        session.pop("play")
        if "uid" in session:
            before = total_points(session["uid"])
            v.update(level=level_of(before + pts), leveled_up=level_of(before + pts) > level_of(before))
            db().execute("INSERT INTO scores(player_id,game,points,seconds,played_at) VALUES(?,?,?,?,?)",
                         (session["uid"], gid, pts, secs, datetime.datetime.now().strftime("%Y-%m-%d %H:%M")))
            db().commit()
    return jsonify(v)

@app.get("/api/scoreboard")
def scoreboard():
    rows = db().execute("""SELECT p.display_name name, s.game, s.points, s.seconds, s.played_at
        FROM scores s JOIN players p ON p.id=s.player_id ORDER BY s.id DESC LIMIT 15""").fetchall()
    mine = None
    if "uid" in session:
        mine = db().execute("SELECT COALESCE(SUM(seconds),0) t, COUNT(*) n, COALESCE(SUM(points),0) pts FROM scores WHERE player_id=?",
                            (session["uid"],)).fetchone()
        mine = dict(mine)
    return jsonify(recent=[dict(r) for r in rows], mine=mine)

@app.get("/api/me")
def me():
    if "uid" not in session: return jsonify(user=None)
    r = db().execute("SELECT username, display_name, created FROM players WHERE id=?", (session["uid"],)).fetchone()
    if not r: return jsonify(user=None)
    t = total_points(session["uid"]); lv = level_of(t)
    return jsonify(user=dict(r), points=t, level=lv, base=50 * lv * (lv - 1), next=50 * lv * (lv + 1) if lv < 100 else None)

@app.post("/api/register")
def register_user():
    d = request.get_json(silent=True) or {}
    u, pw = str(d.get("username", "")).strip().lower(), str(d.get("password", ""))
    if len(u) < 3 or len(pw) < 4: return jsonify(error="Username 3+ chars, password 4+ chars"), 400
    try:
        cur = db().execute("INSERT INTO players(username,password,display_name,created) VALUES(?,?,?,?)",
                           (u, generate_password_hash(pw), d.get("display_name") or u, datetime.date.today().isoformat()))
        db().commit()
    except sqlite3.IntegrityError:
        return jsonify(error="Username already taken"), 400
    session["uid"] = cur.lastrowid
    return jsonify(ok=True)

@app.post("/api/login")
def login():
    d = request.get_json(silent=True) or {}
    r = db().execute("SELECT * FROM players WHERE username=?", (str(d.get("username", "")).strip().lower(),)).fetchone()
    if not r or not check_password_hash(r["password"], str(d.get("password", ""))):
        return jsonify(error="Wrong username or password"), 401
    session["uid"] = r["id"]
    return jsonify(ok=True)

@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(ok=True)

@app.post("/api/profile")
def profile():
    if "uid" not in session: return jsonify(error="Login first"), 401
    d = request.get_json(silent=True) or {}
    if d.get("display_name"):
        db().execute("UPDATE players SET display_name=? WHERE id=?", (d["display_name"], session["uid"]))
    if d.get("password"):
        db().execute("UPDATE players SET password=? WHERE id=?", (generate_password_hash(d["password"]), session["uid"]))
    db().commit()
    return jsonify(ok=True)

init_db()
if __name__ == "__main__":
    app.run(debug=True)
