// A stand-in for what a live app draws over a stream on a phone, to see what stays visible. It is only for looking, and viewers never get it.
const make = (tag, css, text) => { const e = document.createElement(tag); e.style.cssText = css; if (text !== undefined) e.textContent = text; return e; };
const LINES = ["yo this is crazy", "send the push", "how is bro still alive", "W stream", "first time here", "do it again", "nah he's cooked", "what level is this", "LMAO", "somebody stop this guy", "goat", "how do I play", "that was so close", "hi from Texas", "bro talks so much"];
const NAMES = ["mia.plays", "nolan_gg", "jayden_07", "dre.wav", "xoxo_ren", "tay", "kittycannon", "moth_king", "ghostfry"];

export function phone() {
  const box = make("div", "position:fixed;inset:0;z-index:90;pointer-events:none;color:#fff;font:600 3.3vw/1.3 system-ui,'Segoe UI',sans-serif;text-shadow:0 0 .8vw #0009"); box.id = "phone";
  const pill = "background:#0007;border-radius:99px;display:flex;align-items:center;";
  const top = make("div", "position:absolute;left:3vw;right:3vw;top:5.2vh;display:flex;gap:2vw;align-items:center"), host = make("div", `${pill}padding:.8vw 1vw .8vw .8vw;gap:2vw`);
  host.append(make("i", "width:8.4vw;height:8.4vw;border-radius:50%;background:linear-gradient(135deg,#ffe14d,#ff5a6e)"), make("span", "", "you"), make("b", "background:#fe2c55;border-radius:99px;padding:1.1vw 3vw", "+ Follow"));
  top.append(host, make("span", `${pill}margin-left:auto;padding:1.3vw 3vw`, "214"), make("span", "font-size:5.5vw;padding:0 1vw", "\u2715"));
  const chat = make("div", "position:absolute;left:3vw;width:72vw;bottom:8.6vh;height:26vh;overflow:hidden;display:flex;flex-direction:column;justify-content:flex-end;gap:1vh");
  const bar = make("div", "position:absolute;left:3vw;right:3vw;bottom:2.2vh;display:flex;gap:2.4vw;align-items:center"); bar.append(make("span", `${pill}flex:1;padding:2.4vw 4vw;color:#fffb`, "Type..."), ...["\u{1F339}", "\u{1F381}", "\u21AA"].map((c) => make("span", "font-size:6.6vw", c)));
  box.append(top, chat, bar); document.body.append(box);
  const say = (who, text) => { const l = make("div", "background:#0005;border-radius:2.4vw;padding:1vw 2.4vw;align-self:flex-start;max-width:100%"); l.append(make("b", "color:#ffffffb0;margin-right:1.6vw", who), make("span", "", text)); chat.append(l); while (chat.children.length > 9) chat.firstChild.remove(); };
  const any = (a) => a[Math.floor(Math.random() * a.length)], hearts = [];
  let next = 0;
  for (let i = 0; i < 5; i++) say(any(NAMES), any(LINES));
  return {
    gift(m) { say(m.user, `sent ${m.gift}${m.count > 1 ? ` x${m.count}` : ""}`); },
    frame(dt) {
      if ((next -= dt) < 0) { next = 0.6 + Math.random() * 1.8; say(any(NAMES), any(LINES)); const h = make("span", "position:absolute;right:5vw;bottom:9vh;font-size:6vw", any(["\u2764\uFE0F", "\u{1F49B}", "\u{1F49C}"])); box.append(h); hearts.push({ h, t: 0, x: Math.random() * 6 - 3 }); }
      for (const o of [...hearts]) { o.t += dt; o.h.style.transform = `translate(${o.x * Math.sin(o.t * 4)}vw,${-o.t * 11}vh)`; o.h.style.opacity = String(Math.max(0, 1 - o.t / 2.6)); if (o.t > 2.6) { o.h.remove(); hearts.splice(hearts.indexOf(o), 1); } }
    },
  };
}
