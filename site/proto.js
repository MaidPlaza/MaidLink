(function () {
  "use strict";

  var CHARS = window.SITE_NEXT.chars;
  var GROUPS = window.SITE_NEXT.groups || {};
  var SIZES = window.SITE_NEXT.groupSize || {};
  var V = "?v=" + (document.documentElement.dataset.v || "0");
  var RELEASE = document.documentElement.dataset.release || "";
  var ORDER = window.SITE_NEXT.order.slice().sort(function (a, b) { return Number(CHARS[a].num) - Number(CHARS[b].num); });
  var WORDS = {
    maids: { wrote: "написала", picked: "уже выбрана", kind: "Горничная" },
    butlers: { wrote: "написал", picked: "уже выбран", kind: "Дворецкий" }
  };

  var root = document.documentElement;
  var state = { side: "none", char: null };
  var $ = function (s) { return document.querySelector(s); };
  var all = function (s) { return Array.prototype.slice.call(document.querySelectorAll(s)); };
  var ofSide = function (side) { return ORDER.filter(function (id) { return CHARS[id].side === side; }); };
  var shown = function () { return state.side === "none" ? ORDER : ofSide(state.side); };
  var demoChar = function () { return state.char || shown()[0]; };

  function fileOf(id) { return id + (CHARS[id].side === "butlers" ? ".butler" : ".maid"); }
  function remember() {
    var mark = state.char || (state.side === "none" ? "" : state.side);
    try { history.replaceState(null, "", mark ? "#" + mark : location.pathname); } catch (e) {}
  }

  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function list(items) { return items.map(function (t) { return "<li>" + esc(t) + "</li>"; }).join(""); }

  function swapTexts() {
    var key = state.side === "maids" ? "m" : state.side === "butlers" ? "b" : "n";
    all("[data-n]").forEach(function (el) { var v = el.dataset[key]; el.textContent = v === undefined ? el.dataset.n : v; });
  }

  function renderGate() {
    ["maids", "butlers"].forEach(function (side) {
      var ids = ofSide(side);
      if (GROUPS[side]) {
        $("#art-" + side).innerHTML = GROUPS[side].map(function (name, k) {
          var ar = SIZES[name] ? (SIZES[name][0] / SIZES[name][1]).toFixed(4) : "1.25";
          return '<img class="grp grp-' + (k + 1) + '" style="--ar:' + ar + '" src="assets/g/' + name + ".webp" + V + '" alt="" draggable="false">';
        }).join("");
        return;
      }
      $("#art-" + side).innerHTML = ids.map(function (id, k) {
        var back = side === "maids" && k % 2 === 1;
        return '<img class="fig ' + (back ? "fig-back" : "fig-front") + '" style="--k:' + k + ";z-index:" + (back ? 0 : 1) +
          '" src="assets/c/' + id + '.webp' + V + '" alt="" draggable="false">';
      }).join("");
    });
  }

  function renderCast() {
    $("#cast-row").innerHTML = shown().map(function (id) {
      var c = CHARS[id];
      return '<button type="button" class="cast-card" data-char="' + id + '" aria-pressed="' + (id === state.char) +
        '" style="--c:' + c.pal[0] + ";--t:" + c.pal[2] + '">' +
        '<img src="assets/f/' + id + '.webp' + V + '" alt="" loading="lazy" width="320" height="320">' +
        "<small>№ " + c.num + "</small><b>" + esc(c.name) + "</b></button>";
    }).join("");
    $("#cast-other").innerHTML = state.side === "maids" ? 'А ещё у нас есть <button type="button" data-pick="butlers">дворецкие →</button>'
      : state.side === "butlers" ? 'А ещё у нас есть <button type="button" data-pick="maids">горничные →</button>' : "";
  }

  function dossierHtml(id) {
    var c = CHARS[id], w = WORDS[c.side];
    return '<article class="dossier" data-for="' + id + '" style="--c-main:' + c.pal[0] + ";--c-tint:" + c.pal[2] + '">' +
      '<div class="dossier-photo"><img src="assets/c/' + id + '.webp' + V + '" alt="' + esc(c.name) + '" loading="lazy">' +
      '<span class="dossier-plate">№ ' + c.num + '<span class="barcode"></span></span></div>' +
      '<div class="dossier-body"><p class="dossier-num">' + w.kind + " · " + esc(c.subtitle) + "</p><h3>" + esc(c.name) + "</h3>" +
      '<p class="dossier-title">' + esc(c.title) + "</p>" +
      '<p class="dossier-quote">«' + esc(c.quote) + "»</p>" +
      '<p class="dossier-text">' + esc(c.text) + "</p>" +
      '<dl class="dossier-facts">' + c.facts.map(function (f) { return "<div><dt>" + esc(f[0]) + "</dt><dd>" + esc(f[1]) + "</dd></div>"; }).join("") + "</dl>" +
      '<div class="dossier-cols"><div><h4>Любит</h4><ul>' + list(c.likes) + '</ul></div><div class="no"><h4>Не любит</h4><ul>' + list(c.dislikes) + "</ul></div></div>" +
      (c.warnings.length ? '<p class="dossier-warn"><b>Имей в виду</b>' + esc(c.warnings.join(" · ")) + "</p>" : "") +
      '<div class="dossier-actions"><a class="btn" href="#start">Забрать к себе</a>' +
      '<ul class="dossier-tags">' + list(c.tags) + "</ul></div></div></article>";
  }

  function renderDossier() {
    $("#dossier").innerHTML = shown().map(dossierHtml).join("");
    showChar();
  }

  function showChar() {
    $("#dossier").hidden = !state.char;
    all("#dossier > .dossier").forEach(function (el) { el.classList.toggle("is-on", el.dataset.for === state.char); });
    all(".cast-card").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.char === state.char)); });
    var c = CHARS[demoChar()], w = WORDS[c.side];
    $("#take-cta").textContent = "Забрать " + nameAcc(c);
    $("#take-cta").href = RELEASE + "/" + fileOf(demoChar());
    var who = $("#step-who"), link = document.createElement("a");
    link.href = "#cast";
    link.textContent = "из каталога";
    who.textContent = "";
    if (state.char) who.append(c.name + " " + w.picked + ". Приедет одним\u00a0файлом.");
    else who.append(c.name + " или кого захочешь ", link, ". Приедет одним\u00a0файлом.");
  }

  function renderMosaic() {
    var id = demoChar(), c = CHARS[id], w = WORDS[c.side];
    $("#tile-figure").src = "assets/c/" + id + ".webp" + V;
    $("#tile-push").textContent = c.name + " " + w.wrote + " вам";
    $("#tile-fan").innerHTML = [1, 2, 3].map(function (k) {
      var f = "assets/o/" + id + "-" + k;
      return '<img src="' + f + ".webp" + V + '" srcset="' + f + ".webp" + V + " 1x, " + f + "-2x.webp" + V + " 2x, " +
        f + "-3x.webp" + V + ' 3x" alt="" loading="lazy" width="99" height="132">';
    }).join("");
  }

  function nameAcc(c) {
    var n = c.name;
    if (/а$/.test(n)) return n.slice(0, -1) + "у";
    if (/я$/.test(n)) return n.slice(0, -1) + "ю";
    if (c.side === "butlers" && /[бвгджзклмнпрстфхцчшщ]$/.test(n)) return n + "а";
    return n;
  }

  function renderKeep() {
    var id = demoChar(), f = "assets/f/" + id;
    var file = fileOf(id);
    ["#keep-face", "#step-face", "#drop-face"].forEach(function (sel) {
      var img = $(sel);
      img.srcset = f + "-s.webp" + V + " 1x, " + f + "-s-2x.webp" + V + " 2x";
      img.src = f + "-s.webp" + V;
    });
    $("#keep-name").textContent = file;
    $("#step-name").textContent = file;
  }

  function renderClub() {
    $("#club-faces").innerHTML = shown().map(function (id) {
      var f = "assets/f/" + id;
      return '<img src="' + f + "-xs.webp" + V + '" srcset="' + f + "-xs.webp" + V + " 1x, " + f + "-xs-2x.webp" + V +
        ' 2x" alt="" width="32" height="32" loading="lazy">';
    }).join("");
  }

  var SHOT_ALT = {
    chat: "Окно MaidLink, разговор: {name} отвечает в своей манере",
    photo: "Окно MaidLink: {name} присылает в чат свой снимок",
    card: "Окно MaidLink, карточка персонажа: {name}",
    wardrobe: "Окно MaidLink, гардероб с костюмами: {name}",
    theme: "Окно MaidLink в теме персонажа: {name}"
  };
  var shotName = "chat";
  function shotChar() {
    var id = demoChar(), has = function (x) { return CHARS[x].shots.length > 0; };
    if (has(id)) return id;
    return ofSide(CHARS[id].side).filter(has)[0] || ORDER.filter(has)[0];
  }
  function showShot(name) {
    var id = shotChar(), img = $("#shot");
    if (!id) return;
    var have = CHARS[id].shots;
    if (have.indexOf(name) < 0) name = have[0];
    shotName = name;
    var f = "assets/s/" + id + "-" + name;
    img.srcset = f + ".webp" + V + " 1x, " + f + "-2x.webp" + V + " 2x";
    img.src = f + ".webp" + V;
    img.alt = SHOT_ALT[name].replace("{name}", CHARS[id].name);
    all("[data-shot]").forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.dataset.shot === name));
      b.hidden = have.indexOf(b.dataset.shot) < 0;
    });
  }
  function renderShot() { showShot(shotName); }

  function renderAll() { swapTexts(); renderCast(); renderDossier(); renderMosaic(); renderKeep(); renderClub(); renderShot(); }

  function markDoors() {
    root.dataset.side = state.side;
    all(".door").forEach(function (d) { d.classList.toggle("is-open", d.dataset.pick === state.side); });
  }

  function setSide(side, scroll) {
    if (state.side === side) { if (scroll) $("#cast").scrollIntoView(); return; }
    state.side = side;
    state.char = null;
    markDoors();
    renderAll();
    remember();
    if (scroll) setTimeout(function () { $("#cast").scrollIntoView(); }, 760);
  }

  document.addEventListener("click", function (ev) {
    var pick = ev.target.closest("[data-pick]");
    if (pick) {
      var fromOpenGate = pick.classList.contains("door") && state.side === "none";
      setSide(pick.dataset.pick, fromOpenGate || pick.classList.contains("is-open"));
      return;
    }
    var send = ev.target.closest("#send-link");
    if (send) {
      var url = location.origin + location.pathname;
      if (navigator.share) navigator.share({ title: document.title, url: url }).catch(function () {});
      else if (navigator.clipboard) navigator.clipboard.writeText(url).then(function () { send.textContent = "ссылка скопирована"; });
      else location.href = "mailto:?body=" + encodeURIComponent(url);
      return;
    }
    var shot = ev.target.closest("[data-shot]");
    if (shot) { showShot(shot.dataset.shot); return; }
    var card = ev.target.closest("[data-char]");
    if (card) {
      state.char = state.char === card.dataset.char ? null : card.dataset.char;
      if (state.char && state.side === "none") { state.side = CHARS[state.char].side; markDoors(); renderAll(); remember(); return; }
      remember();
      showChar();
      renderMosaic();
      renderKeep();
      renderShot();
    }
  });

  var OLD = { top: "gate", game: "together", helper: "together", trust: "run", install: "start", community: "club" };
  function route(first) {
    var hash = "";
    try { hash = decodeURIComponent(location.hash.slice(1)); } catch (e) {}
    if (hash === "maids" || hash === "butlers") { setSide(hash, false); return; }
    if (Object.prototype.hasOwnProperty.call(CHARS, hash)) {
      state.side = CHARS[hash].side;
      state.char = hash;
      markDoors();
      renderAll();
      $("#cast").scrollIntoView();
      return;
    }
    if (first) renderAll();
    var moved = OLD[hash] && document.getElementById(OLD[hash]);
    if (moved) moved.scrollIntoView();
  }
  renderGate();
  showShot("chat");
  route(true);
  window.addEventListener("hashchange", function () { route(false); });
})();
