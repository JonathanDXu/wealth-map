// The controls on the map pages: search, comparison, map choice, slider and play.
// build_map.py copies this file into each page and supplies PAGE, which holds:
//   PAGE.specs     the charts, as made by Altair
//   PAGE.data      the zone shapes, the values by zone and year, and the typical range
//   PAGE.metrics   the name, scale and number format of each view
//
// The idea: "state" says what to show. Every control changes state and calls
// update(), which redraws everything. The small slide page has fewer controls,
// so code for a missing one is skipped.

const state = { year: 2020, metric: "rel", a: 32000, b: null };  // 32000 is Houston
const views = [];          // the charts, once they are drawn
let timer = null;          // running while "play" is on

const find = id => document.getElementById(id);
const rows = new Map(PAGE.data.values.map(row => [row.id, row]));           // "32000-2020" -> values
const names = new Map(PAGE.data.zones.map(z => [z.properties.czone, z.properties.name]));
const zones = [...names].map(([czone, name]) => ({ czone, name })).sort((x, y) => x.name.localeCompare(y.name));

// ---- Writing numbers

const minus = text => text.replace("-", "\u2212");
const formats = {
  rel: v => v.toFixed(0),
  change: v => (v > 0 ? "+" : "") + minus(v.toFixed(0)).replace(/^\u22120$/, "0"),
  gini: v => v.toFixed(2),
  top10: v => (v * 100).toFixed(0) + "%",
  med: v => "$" + Math.round(v).toLocaleString("en-US"),
  rank: v => "#" + v,
};
const show = (czone, field) => {
  const row = rows.get(`${czone}-${state.year}`);
  return row && row[field] != null ? formats[field](row[field]) : "No data";
};

// ---- Redrawing everything from state

function update() {
  const metric = PAGE.metrics[state.metric];

  // Change is measured from 1960, so that view starts in 1970.
  const first = state.metric === "change" ? 1970 : 1960;
  if (state.year < first) state.year = first;
  const slider = find("year");
  slider.min = first;
  slider.value = state.year;
  find("year-now").textContent = state.year;
  const ticks = [];
  for (let y = first; y <= 2020; y += 10) ticks.push(`<span>${y}</span>`);
  find("ticks").innerHTML = ticks.join("");

  // The charts read these values as "signals".
  const drawing = views.map(view =>
    view.signal("yr", state.year).signal("metric", state.metric)
        .signal("a", state.a).signal("b", state.b ?? -1)
        .signal("low", metric.low).signal("mid", metric.mid).signal("high", metric.high)
        .runAsync());

  // The color key. The middle value always sits halfway along it.
  find("key-title").textContent = metric.title;
  find("key-ticks").innerHTML = metric.ticks.map((v, i) => {
    const place = v < metric.mid ? (v - metric.low) / (metric.mid - metric.low) / 2
                                 : 0.5 + (v - metric.mid) / (metric.high - metric.mid) / 2;
    const end = i === 0 ? " or less" : i === metric.ticks.length - 1 ? " or more" : "";
    return `<span style="left:${place * 100}%">${formats[state.metric](v)}${end}</span>`;
  }).join("");
  find("no-data").hidden = !(state.year === 1960 || state.metric === "change");

  // The chosen areas and their figures.
  for (const spot of document.querySelectorAll("[data-name]")) {
    const czone = state[spot.dataset.name];
    spot.hidden = czone === null;
    if (czone !== null) spot.textContent = names.get(czone);
  }
  for (const spot of document.querySelectorAll("[data-field]")) {
    const czone = state[spot.dataset.area];
    spot.hidden = czone === null;
    if (czone !== null) spot.textContent = show(czone, spot.dataset.field);
  }
  for (const spot of document.querySelectorAll("[data-year]")) spot.textContent = state.year;
  if (find("trend-title")) {
    find("trend-title").textContent = metric.trend;
    find("trend-note").textContent = metric.note;
    find("search-a").value = names.get(state.a);
    find("search-b").value = state.b === null ? "" : names.get(state.b);
    find("clear-b").hidden = state.b === null;
  }
  return Promise.all(drawing);  // lets play() wait until the charts are drawn
}

// ---- Choosing areas

function choose(which, czone) {
  const other = which === "a" ? "b" : "a";
  if (czone === state[other]) state[other] = state[which];  // picking the other area swaps them
  state[which] = czone;
  if (state.a === null) state.a = czone;
  update();
}

function setUpSearch(box, which) {
  const message = find("search-message");
  const match = text => {
    const typed = text.trim().toLowerCase();
    if (!typed) return null;
    return zones.find(z => z.name.toLowerCase() === typed)
        || zones.find(z => z.name.toLowerCase().startsWith(typed))
        || zones.find(z => z.name.toLowerCase().includes(typed));
  };
  // Empty the box when it is clicked, so the list offers every area again.
  box.addEventListener("focus", () => { box.value = ""; message.textContent = ""; });
  // Choosing a full name from the list picks it at once.
  box.addEventListener("input", () => {
    const zone = zones.find(z => z.name.toLowerCase() === box.value.trim().toLowerCase());
    if (zone) { choose(which, zone.czone); box.blur(); }
  });
  // Pressing Enter picks the closest match.
  box.addEventListener("keydown", event => {
    if (event.key !== "Enter") return;
    const typed = box.value.trim(), zone = match(typed);
    if (zone) { choose(which, zone.czone); box.blur(); }
    else if (typed) message.textContent = `No area is named "${typed}". Try the largest city nearby, or click the map.`;
  });
  box.addEventListener("blur", update);  // put the current name back
}

// ---- Playing through the years

function stop() {
  clearTimeout(timer);
  timer = null;
  find("play").textContent = "\u25B6 Play";
}

// Move on ten years, wait until that year is drawn, then pause before the next.
async function step() {
  state.year += 10;
  await update();
  if (timer === null) return;  // someone pressed pause while it was drawing
  if (state.year >= 2020) stop();
  else timer = setTimeout(step, 900);
}

function play() {
  if (timer !== null) return stop();
  if (state.year === 2020) { state.year = 1960; update(); }  // start again from the beginning
  find("play").textContent = "\u275A\u275A Pause";
  timer = setTimeout(step, 900);
}

// ---- Starting up

find("play").addEventListener("click", play);
find("year").addEventListener("input", event => { stop(); state.year = +event.target.value; update(); });
if (find("search-a")) {
  find("area-names").innerHTML = zones.map(z => `<option value="${z.name}"></option>`).join("");
  setUpSearch(find("search-a"), "a");
  setUpSearch(find("search-b"), "b");
  find("clear-b").addEventListener("click", () => { state.b = null; update(); });
  find("metric").addEventListener("change", event => { stop(); state.metric = event.target.value; update(); });
}
update();

for (const [id, spec] of Object.entries(PAGE.specs)) {
  // Each chart gets its own copy of the data, because charts add columns to it.
  spec.datasets = { ...spec.datasets, ...structuredClone(PAGE.data) };
  vegaEmbed("#" + id, spec, { actions: false, renderer: "svg" }).then(({ view }) => {
    views.push(view);
    // Clicking an area or a dot picks it. Clicks on empty space do nothing.
    view.addEventListener("click", (event, item) => {
      const czone = item && item.datum && item.datum.czone;
      if (names.has(czone)) choose("a", czone);
    });
    update();
  }).catch(() => { find(id).textContent = "The chart could not load. It needs an internet connection."; });
}
