/* Internship Radar - dashboard */
(function () {
  "use strict";

  var LS = "radar-status-v1";
  var STATUS_LABEL = {
    none: "Not applied", applied: "Applied", interview: "Interview",
    offer: "Offer", rejected: "Rejected", skipped: "Skipped"
  };

  var state = { track: "all", loc: "all", minScore: 0, status: "all", q: "", sort: "score", newOnly: false };
  var data = { postings: [], runs: [], meta: null };
  var localStatus = readLS();

  function readLS() {
    try { return JSON.parse(localStorage.getItem(LS) || "{}"); } catch (e) { return {}; }
  }
  function writeLS(v) {
    try { localStorage.setItem(LS, JSON.stringify(v)); } catch (e) { /* ignore */ }
  }
  function statusOf(id) {
    return localStatus[id] || "none";
  }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function daysAgo(iso) {
    if (!iso) return null;
    var then = new Date(iso).getTime();
    if (isNaN(then)) return null;
    return Math.max(0, Math.round((Date.now() - then) / 86400000));
  }
  function stamp(iso) {
    var d = new Date(iso);
    if (isNaN(d.getTime())) return "-";
    return d.toLocaleDateString("en-IN", { day: "numeric", month: "short" }) + ", " +
      d.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" }) + " IST";
  }
  function getJSON(path) {
    return fetch(path + "?v=" + Date.now(), { cache: "no-store" }).then(function (r) {
      if (!r.ok) throw new Error(path + " " + r.status);
      return r.json();
    });
  }

  function fmt(n) {
    return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  }

  function savedCount() {
    return Object.keys(localStatus).length;
  }

  function appliedCount() {
    var n = 0;
    data.postings.forEach(function (p) {
      var st = statusOf(p.id);
      if (st === "applied" || st === "interview" || st === "offer") n += 1;
    });
    return n;
  }

  function renderStats() {
    var t = (data.meta && data.meta.totals) || {};
    var items = [
      [t.active || 0, "In the radar"],
      [t.new_today || 0, "New today"],
      [t.strong || 0, "Strong fits"],
      [t.bengaluru || 0, "Bengaluru"],
      [t.remote || 0, "Remote"],
      [appliedCount(), "In tracker"]
    ];
    document.getElementById("stats").innerHTML = items.map(function (it) {
      return '<div class="stat"><div class="n">' + it[0] + '</div><div class="l">' + it[1] + "</div></div>";
    }).join("");
    var m = data.meta || {};
    document.getElementById("scanline").innerHTML = m.updated_at
      ? "Last scan <b>" + esc(stamp(m.updated_at)) + "</b> &nbsp;·&nbsp; " +
        (t.active || 0) + " open postings &nbsp;·&nbsp; " + (t.sources || 0) + " live sources &nbsp;·&nbsp; next scan 08:00 IST"
      : "No scan data yet";
  }

  function filtered() {
    var q = state.q.trim().toLowerCase();
    return data.postings.filter(function (p) {
      if (!p.active) return false;
      if (state.track !== "all" && p.track !== state.track) return false;
      if (state.loc !== "all" && p.location_bucket !== state.loc) return false;
      if (Number(p.score) < state.minScore) return false;
      if (state.status !== "all" && statusOf(p.id) !== state.status) return false;
      if (state.newOnly && daysAgo(p.first_seen) !== 0) return false;
      if (q) {
        var hay = [p.company, p.title, (p.locations || []).join(" "), (p.skills || []).join(" "),
          (p.matched_skills || []).join(" ")].join(" ").toLowerCase();
        if (hay.indexOf(q) === -1) return false;
      }
      return true;
    }).sort(function (a, b) {
      if (state.sort === "new") return String(b.posted_at || "").localeCompare(String(a.posted_at || ""));
      if (state.sort === "company") return String(a.company).localeCompare(String(b.company));
      return Number(b.score) - Number(a.score);
    });
  }

  function rowHTML(p) {
    var band = String(p.band || "").toLowerCase().split(" ")[0];
    var locTag = p.location_bucket === "Bengaluru" ? '<span class="tag blr">Bengaluru</span>'
      : p.location_bucket === "Remote" ? '<span class="tag rem">Remote</span>'
      : '<span class="tag">' + esc(p.location_bucket) + "</span>";
    var isNew = daysAgo(p.first_seen) === 0;
    var posted = daysAgo(p.posted_at);
    var skills = (p.matched_skills || []).slice(0, 6).map(function (s) {
      return '<span class="s">' + esc(s) + "</span>";
    }).join("");
    var gaps = (p.gaps || []).slice(0, 3).map(function (s) {
      return '<span class="tag gap">needs ' + esc(s) + "</span>";
    }).join(" ");
    var parts = p.parts || {};
    var why = (p.reasons || []).map(function (r) { return "<li>" + esc(r) + "</li>"; }).join("");
    var cur = statusOf(p.id);
    var opts = Object.keys(STATUS_LABEL).map(function (k) {
      return '<option value="' + k + '"' + (k === cur ? " selected" : "") + ">" + STATUS_LABEL[k] + "</option>";
    }).join("");
    var seen = p.seen_count > 1 ? "seen in " + p.seen_count + " scans" : "first scan";
    return '<article class="row">' +
      '<div class="score ' + band + '"><div class="v">' + Math.round(p.score) + '</div><div class="b">' +
      esc(String(p.band || "").replace(" fit", "")) + "</div></div>" +
      "<div>" +
        '<h2 class="title"><a href="' + esc(p.url) + '" target="_blank" rel="noopener">' + esc(p.title) + "</a></h2>" +
        '<div class="sub"><span>' + esc(p.company) + '</span><span class="dot">·</span>' + locTag +
          (p.stipend ? '<span class="dot">·</span><span>' + esc(p.stipend) + "</span>" : "") +
          '<span class="dot">·</span><span>' + (posted === null ? "date unknown" : posted === 0 ? "posted today" : "posted " + posted + "d ago") + "</span>" +
          (isNew ? '<span class="tag new">new</span>' : "") +
          '<span class="dot">·</span><span>' + esc(seen) + "</span>" +
          '<span class="dot">·</span><span>' + esc((p.sources || []).join(" + ")) + "</span>" +
        "</div>" +
        (skills ? '<div class="skills">' + skills + "</div>" : "") +
        (gaps ? '<div class="skills">' + gaps + "</div>" : "") +
        '<details class="why"><summary>why this score</summary><div class="why-body"><ul>' + why + "</ul>" +
          '<div class="parts">' +
            '<span class="part">skills <b>' + (parts.skills || 0) + "</b></span>" +
            '<span class="part">role <b>' + (parts.role || 0) + "</b></span>" +
            '<span class="part">location <b>' + (parts.location || 0) + "</b></span>" +
            '<span class="part">freshness <b>' + (parts.freshness || 0) + "</b></span>" +
            '<span class="part">stipend <b>' + (parts.pay || 0) + "</b></span>" +
            '<span class="part">gap penalty <b>' + (parts.gap_penalty || 0) + "</b></span>" +
          "</div></div></details>" +
      "</div>" +
      '<div class="right">' +
        '<select data-id="' + esc(p.id) + '"' + (localStatus[p.id] ? ' data-set="true"' : "") + ">" + opts + "</select>" +
        '<a class="open" href="' + esc(p.url) + '" target="_blank" rel="noopener">open posting &#8599;</a>' +
      "</div></article>";
  }

  function renderFeed() {
    var rows = filtered();
    var feed = document.getElementById("feed");
    if (!rows.length) {
      feed.innerHTML = '<div class="empty">Nothing matches these filters. Loosen the score, location or track filter. The radar only lists postings it actually fetched, so an empty filter can be a true zero.</div>';
      return;
    }
    feed.innerHTML = rows.map(rowHTML).join("");
  }

  function renderGaps() {
    var counts = {};
    data.postings.forEach(function (p) {
      if (!p.active) return;
      (p.gaps || []).forEach(function (g) {
        var k = g.replace(/\s+/g, " ").trim();
        if (!k) return;
        counts[k] = (counts[k] || 0) + 1;
      });
    });
    var top = Object.keys(counts).map(function (k) { return [k, counts[k]]; })
      .sort(function (a, b) { return b[1] - a[1]; }).slice(0, 8);
    document.getElementById("gaps").innerHTML = top.length
      ? top.map(function (t) {
          return "<li><span>" + esc(t[0]) + '</span><span class="c">' + t[1] + " postings</span></li>";
        }).join("")
      : '<li><span style="color:var(--ink-faint)">No repeated gaps in the current set</span></li>';
  }

  function renderChart() {
    var runs = (data.runs || []).slice(0, 10).reverse();
    var max = Math.max.apply(null, runs.map(function (r) { return r.new || 0; }).concat([1]));
    document.getElementById("chart").innerHTML = runs.map(function (r) {
      var h = Math.max(2, Math.round(((r.new || 0) / max) * 52));
      return '<div class="bar" style="height:' + h + 'px" title="' + esc(stamp(r.at)) + ": " + (r.new || 0) + ' new"></div>';
    }).join("");
    var left = document.getElementById("chartL");
    var right = document.getElementById("chartR");
    if (runs.length > 1) {
      left.textContent = stamp(runs[0].at);
      right.textContent = stamp(runs[runs.length - 1].at);
    } else if (runs.length === 1) {
      left.textContent = "first scan " + stamp(runs[0].at);
      right.textContent = "";
    }
  }

  function renderLog() {
    var runs = (data.runs || []).slice(0, 6);
    document.getElementById("log").innerHTML = runs.map(function (r) {
      var errs = (r.errors || []).length;
      return '<li><span>' + esc(stamp(r.at)) + '</span><span class="num">' + fmt(r.fetched || 0) + " read &middot; " +
        (r.candidates || 0) + " kept" + (errs ? ' <span class="err">&middot; ' + errs + " err</span>" : "") + "</span></li>";
    }).join("") || "<li>No runs recorded yet</li>";
  }

  function renderSources() {
    var srcs = (data.meta && data.meta.sources) || {};
    var html = Object.keys(srcs).map(function (k) {
      return '<a href="' + esc(srcs[k].home) + '" target="_blank" rel="noopener">' + esc(srcs[k].label) + "</a>";
    }).join(" &nbsp; ");
    document.getElementById("srcs").innerHTML = "Sources read by the scheduled scan: " + html +
      '. Each source is a public endpoint; nothing is scraped from a site that disallows it. Postings link straight to the original.';
  }

  function renderSyncBar(message) {
    var n = savedCount();
    var bar = document.getElementById("syncbar");
    if (!n && !message) { bar.classList.remove("on"); return; }
    document.getElementById("syncmsg").textContent = message ||
      (n + " status" + (n > 1 ? "es" : "") + " saved in this browser. Nothing is published; export a file to move them to another device.");
    bar.classList.add("on");
  }

  function exportStatuses() {
    var payload = {
      project: "internship-radar",
      version: 1,
      exported_at: new Date().toISOString(),
      statuses: localStatus
    };
    var blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = "internship-radar-status-" + new Date().toISOString().slice(0, 10) + ".json";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
    renderSyncBar("Exported " + savedCount() + " status" + (savedCount() === 1 ? "" : "es") + " to a file. Keep it private; import it on another device to restore the tracker.");
  }

  function importStatuses(file) {
    var reader = new FileReader();
    reader.onload = function () {
      var parsed;
      try { parsed = JSON.parse(String(reader.result)); } catch (e) {
        renderSyncBar("That file is not valid JSON, so nothing was imported.");
        return;
      }
      var incoming = (parsed && parsed.statuses) || parsed || {};
      var valid = ["none", "applied", "interview", "offer", "rejected", "skipped"];
      var added = 0;
      Object.keys(incoming).forEach(function (id) {
        var v = incoming[id];
        if (typeof id !== "string" || valid.indexOf(v) === -1) return;
        if (v === "none") delete localStatus[id];
        else localStatus[id] = v;
        added++;
      });
      writeLS(localStatus);
      renderFeed(); renderStats();
      renderSyncBar(added ? ("Imported " + added + " status" + (added === 1 ? "" : "es") + " from the file into this browser.") : "No usable statuses in that file.");
    };
    reader.onerror = function () { renderSyncBar("Could not read that file."); };
    reader.readAsText(file);
  }

  function bind() {
    document.querySelectorAll("#trackseg button").forEach(function (b) {
      b.addEventListener("click", function () {
        state.track = b.getAttribute("data-track");
        document.querySelectorAll("#trackseg button").forEach(function (o) {
          o.setAttribute("aria-pressed", o === b ? "true" : "false");
        });
        renderFeed();
      });
    });
    ["loc", "status", "sort"].forEach(function (id) {
      document.getElementById(id).addEventListener("change", function (e) {
        state[id] = e.target.value; renderFeed();
      });
    });
    document.getElementById("minScore").addEventListener("change", function (e) {
      state.minScore = Number(e.target.value); renderFeed();
    });
    document.getElementById("q").addEventListener("input", function (e) {
      state.q = e.target.value; renderFeed();
    });
    document.getElementById("newOnly").addEventListener("change", function (e) {
      state.newOnly = e.target.checked; renderFeed();
    });
    document.getElementById("feed").addEventListener("change", function (e) {
      var sel = e.target.closest("select[data-id]");
      if (!sel) return;
      var id = sel.getAttribute("data-id");
      if (sel.value === "none") delete localStatus[id];
      else localStatus[id] = sel.value;
      writeLS(localStatus);
      sel.setAttribute("data-set", localStatus[id] ? "true" : "false");
      renderSyncBar();
      renderStats();
    });
    document.getElementById("exportbtn").addEventListener("click", function () {
      if (!savedCount()) { renderSyncBar("No statuses saved yet, so there is nothing to export."); return; }
      exportStatuses();
    });
    document.getElementById("importfile").addEventListener("change", function (e) {
      var f = e.target.files && e.target.files[0];
      if (f) importStatuses(f);
      e.target.value = "";
    });
    document.getElementById("syncclear").addEventListener("click", function () {
      localStatus = {}; writeLS(localStatus); renderSyncBar("Cleared the statuses saved in this browser."); renderFeed(); renderStats();
    });
  }

  function load() {
    Promise.all([
      getJSON("data/postings.json"),
      getJSON("data/runs.json"),
      getJSON("data/meta.json")
    ]).then(function (res) {
      data.postings = (res[0] && res[0].postings) || [];
      data.runs = (res[1] && res[1].runs) || [];
      data.meta = res[2] || null;
      renderStats(); renderFeed(); renderGaps(); renderChart(); renderLog(); renderSources(); renderSyncBar();
    }).catch(function (err) {
      document.getElementById("feed").innerHTML = '<div class="empty">Could not load the scan data (' +
        esc(err.message) + "). The dashboard reads JSON files produced by the scheduled scan.</div>";
    });
  }

  bind();
  load();
})();
