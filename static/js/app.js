const $ = s => document.querySelector(s);
const api = async (u, m = "GET", b) => (await fetch(u, {method: m, headers: {"Content-Type": "application/json"}, body: b ? JSON.stringify(b) : undefined})).json();

// ---- sound effects (click + win) ----
const AC = new (window.AudioContext || window.webkitAudioContext)();
const beep = (f = 440, d = .08) => { try { const o = AC.createOscillator(), g = AC.createGain(); o.frequency.value = f; g.gain.value = .08; o.connect(g); g.connect(AC.destination); o.start(); o.stop(AC.currentTime + d); } catch (e) {} };
const winSound = () => [523, 659, 784, 1047].forEach((f, i) => setTimeout(() => beep(f, .15), i * 140));
document.addEventListener("click", e => { if (e.target.closest("button")) beep(); });

// ---- navigation ----
const loaders = {games: loadGames, profile: loadPlayer, score: loadScore, faq: () => {}};
function show(p) {
  document.querySelectorAll(".page").forEach(x => x.hidden = x.id !== p);
  if (loaders[p]) loaders[p]();
}
document.addEventListener("click", e => { const a = e.target.closest("[data-p]"); if (a) show(a.dataset.p); });

// ---- games list (from the backend registry) ----
async function loadGames() {
  const list = await api("/api/games");
  $("#games").innerHTML = "<h2>Choose a game</h2><div class=tiles>" +
    list.map(g => `<div class=tile data-play="${g.id}" data-t="${g.title}"><img src="${g.icon}" alt="${g.title}"><p>${g.title}</p></div>`).join("") + "</div>";
}
document.addEventListener("click", e => { const b = e.target.closest("[data-play]"); if (b) startGame(b.dataset.play, b.dataset.t); });
let cur;
$("#exit").onclick = () => show("games");
$("#restart").onclick = () => cur && startGame(cur.id, cur.title);

// ---- game UIs: add one entry here per new game ----
let faces = {}, lock = false;
const UI = {
  snake: (v, el, send) => {
    const ic = {snake: "🐍", water: "💧", gun: "🔫"};
    el.innerHTML = `<p class=scr>You ${v.you || 0} : ${v.cpu || 0} CPU</p>` + ["snake", "water", "gun"].map(c => `<button data-c=${c}>${ic[c]} ${c}</button>`).join("");
    el.querySelectorAll("[data-c]").forEach(b => b.onclick = () => send({choice: b.dataset.c}));
  },
  ttt: (v, el, send) => {
    el.innerHTML = "<div class=board3>" + v.b.map((c, i) => `<button data-i=${i} class="${(v.line || []).includes(i) ? "win" : ""}">${c}</button>`).join("") + "</div>";
    el.querySelectorAll("[data-i]").forEach(b => b.onclick = () => send({cell: +b.dataset.i}));
  },
  guess: (v, el, send) => {
    if (el.querySelector("input")) return;
    el.innerHTML = "<input id=gi type=number min=1 max=100><button id=gb>Guess</button>";
    $("#gb").onclick = () => { send({guess: $("#gi").value}); $("#gi").value = ""; };
  },
  memory: (v, el, send) => {
    if (v.n) faces = {};
    (v.show || []).forEach(([i, c]) => faces[i] = c);
    const draw = () => {
      el.innerHTML = "<div class=grid>" + Array.from({length: 12}, (_, i) => `<button class="card ${faces[i] ? "up" : ""}" data-i=${i}>${faces[i] || "?"}</button>`).join("") + "</div>";
      el.querySelectorAll(".card").forEach(b => b.onclick = () => { if (!lock && !faces[b.dataset.i]) send({i: +b.dataset.i}); });
    };
    draw();
    if (v.hide) { lock = true; setTimeout(() => { v.hide.forEach(i => delete faces[i]); lock = false; draw(); }, 800); }
  },
  word: (v, el, send) => {
    el.innerHTML = `<p class=scr>${v.scrambled}</p><input id=wi autocomplete=off><button id=wb>Submit</button>`;
    $("#wb").onclick = () => send({answer: $("#wi").value});
    $("#wi").focus();
  },
};

async function startGame(id, title) {
  cur = {id, title};
  $("#ptitle").textContent = title; $("#end").textContent = ""; lock = false;
  document.querySelectorAll(".page").forEach(x => x.hidden = x.id !== "play");
  const el = $("#board"); el.innerHTML = "";
  const render = v => { $("#status").textContent = v.msg || ""; UI[id](v, el, send); };
  const send = async d => {
    const v = await api(`/api/game/${id}/move`, "POST", d);
    if (v.error) { $("#status").textContent = v.error; return; }
    render(v);
    if (v.done) {
      $("#end").textContent = `Game over! You scored ${v.points} points.` + (v.level ? (v.leveled_up ? ` 🎉 LEVEL UP! You are now level ${v.level}.` : ` Level ${v.level}`) : " Login to save scores and level up.");
      refreshProf();
      if (v.points > 0) winSound();
      el.querySelectorAll("button").forEach(b => b.disabled = true);
    }
  };
  render(await api(`/api/game/${id}/start`, "POST"));
}

// ---- player info ----
async function loadPlayer() {
  const m = await api("/api/me"), user = m.user, el = $("#profile");
  $("#prof").textContent = user ? `👤 ${user.display_name} · Lv ${m.level}` : "👤 Profile";
  if (!user) {
    el.innerHTML = `<h2>Login</h2><input id=lu placeholder=Username><input id=lp type=password placeholder=Password><button id=lb>Login</button>
      <h2>Create account</h2><input id=ru placeholder=Username><input id=rn placeholder="Display name"><input id=rp type=password placeholder=Password><button id=rb>Register</button><p id=msg></p>`;
    const go = async (url, body) => { const r = await api(url, "POST", body); r.error ? $("#msg").textContent = r.error : loadPlayer(); };
    $("#lb").onclick = () => go("/api/login", {username: $("#lu").value, password: $("#lp").value});
    $("#rb").onclick = () => go("/api/register", {username: $("#ru").value, display_name: $("#rn").value, password: $("#rp").value});
  } else {
    el.innerHTML = `<h2>${user.display_name}</h2><p>Username: ${user.username} · Joined: ${user.created}</p>
      <p>Level <b>${m.level}</b> · ${m.points} points</p><progress value="${m.points - m.base}" max="${m.next ? m.next - m.base : 1}"></progress>
      <h3>Update info</h3><input id=dn placeholder="New display name"><input id=np type=password placeholder="New password"><button id=ub>Save</button>
      <button id=lo>Logout</button><p id=msg></p>`;
    $("#ub").onclick = async () => { await api("/api/profile", "POST", {display_name: $("#dn").value, password: $("#np").value}); loadPlayer(); };
    $("#lo").onclick = async () => { await api("/api/logout", "POST"); loadPlayer(); };
  }
}

// ---- scoreboard ----
async function loadScore() {
  const r = await api("/api/scoreboard"), fmt = s => `${Math.floor(s / 60)}m ${s % 60}s`;
  $("#score").innerHTML = "<h2>Scoreboard</h2>" +
    (r.mine ? `<p>Your play time: <b>${fmt(r.mine.t)}</b> · Games: <b>${r.mine.n}</b> · Total points: <b>${r.mine.pts}</b></p>` : "<p>Login to track your own play time.</p>") +
    "<h3>Recent scores</h3><table><tr><th>Player<th>Game<th>Points<th>Time<th>When</tr>" +
    r.recent.map(x => `<tr><td>${x.name}<td>${x.game}<td>${x.points}<td>${fmt(x.seconds)}<td>${x.played_at}</tr>`).join("") + "</table>";
}

show("games");
loadPlayer();

async function refreshProf() { const m = await api("/api/me"); $("#prof").textContent = m.user ? `👤 ${m.user.display_name} · Lv ${m.level}` : "👤 Profile"; }
