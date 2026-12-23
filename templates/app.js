(function () {
  "use strict";

  var payloadEl = document.getElementById("train-data");
  if (!payloadEl) {
    return;
  }

  var payload;
  try {
    payload = JSON.parse(payloadEl.textContent || "{}");
  } catch (error) {
    return;
  }

  var source = payload.source || {};
  var records = Array.isArray(payload.records) ? payload.records : [];
  var input = document.getElementById("q");
  var form = document.getElementById("search-form");
  var clearButton = document.getElementById("clear");
  var showAllInput = document.getElementById("show-all");
  var resultsEl = document.getElementById("results");
  var emptyEl = document.getElementById("no-results");
  var countEl = document.getElementById("result-count");

  var dateFormatter = new Intl.DateTimeFormat("de-DE", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    timeZone: "UTC"
  });

  var statusLabels = {
    current: "aktuell",
    former: "ehemalig",
    internal: "intern"
  };

  var categoryLabels = {
    gemeinde: "Gemeinde",
    region: "Region / besonderer Name",
    "ice-td": "ICE-TD (interner Vorname)",
    ehemalig: "Ehemaliger Name",
    unbenannt: "Noch ohne Namen"
  };

  var state = {
    rawQuery: "",
    query: "",
    showAll: true
  };

  function normalizeText(value) {
    return String(value == null ? "" : value)
      .toLocaleLowerCase("de-DE")
      .replace(/ß/g, "ss")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/[^a-z0-9]+/g, " ")
      .trim()
      .replace(/\s+/g, " ");
  }

  function foldGerman(value) {
    return String(value == null ? "" : value)
      .toLocaleLowerCase("de-DE")
      .replace(/ä/g, "ae")
      .replace(/ö/g, "oe")
      .replace(/ü/g, "ue")
      .replace(/ß/g, "ss");
  }

  function unique(values) {
    return values.filter(function (value, index) {
      return value && values.indexOf(value) === index;
    });
  }

  var seriesDetails = payload.series_details || {};

  function seriesDetail(record) {
    var base = seriesDetails[record.series] || seriesDetails[record.vehicle_type] || {};
    var specific = null;
    if (record.vehicle_type === "IC2") {
      var number = String(record.train_number || "");
      specific = /^41\d{2}$/.test(number)
        ? seriesDetails["IC2-KISS"]
        : seriesDetails["IC2-Twindexx"];
    } else if (record.subseries && seriesDetails[record.subseries]) {
      specific = seriesDetails[record.subseries];
    }
    if (!specific) {
      return base;
    }
    var merged = {};
    Object.keys(base).forEach(function (key) {
      merged[key] = base[key];
    });
    Object.keys(specific).forEach(function (key) {
      merged[key] = specific[key];
    });
    return merged;
  }

  var searchable = records.map(function (record, index) {
    var detail = seriesDetail(record);
    var bits = [
      record.name,
      record.name ? null : "Triebzug " + (record.train_number || ""),
      record.train_number,
      record.vehicle_type,
      record.series,
      record.subseries,
      detail.baureihe,
      detail.vmax,
      detail.hersteller,
      record.location,
      record.cars,
      record.remark,
      record.section
    ].concat(record.search_terms || []);
    var raw = bits.filter(Boolean).join(" ");
    return {
      record: record,
      index: index,
      names: unique([
        normalizeText(record.name),
        normalizeText(foldGerman(record.name)),
        normalizeText(record.train_number)
      ]),
      haystack: normalizeText(raw) + " " + normalizeText(foldGerman(raw))
    };
  });

  function formatDate(value) {
    if (!value) {
      return "";
    }
    var parsed = new Date(String(value) + (String(value).length === 10 ? "T00:00:00Z" : ""));
    if (Number.isNaN(parsed.getTime())) {
      return String(value);
    }
    return dateFormatter.format(parsed);
  }

  function formatRange(record) {
    var from = formatDate(record.valid_from);
    var to = formatDate(record.valid_to);
    if (from && to) {
      return from + " – " + to;
    }
    if (from) {
      return "seit " + from;
    }
    if (to) {
      return "bis " + to;
    }
    return "nicht angegeben";
  }

  var seriesLinks = payload.series_links || {};

  function seriesLink(record) {
    return seriesLinks[record.series] || seriesLinks[record.vehicle_type] || null;
  }

  var sourceByTitle = {};
  (Array.isArray(source.sources) ? source.sources : []).forEach(function (item) {
    if (item && item.title) {
      sourceByTitle[item.title] = item;
    }
  });

  function sourceLink(record) {
    var page = record.source_page || "";
    var pageSource = sourceByTitle[page] || source;
    var revision = record.source_revision || pageSource.revision;
    var anchor = record.source_anchor ? "#" + encodeURI(String(record.source_anchor)) : "";
    if (revision) {
      return "https://de.wikipedia.org/w/index.php?oldid=" + encodeURIComponent(revision) + anchor;
    }
    return (pageSource.url || pageSource.page_url || "https://de.wikipedia.org/wiki/Liste_benannter_IC/ICE-Fahrzeuge") + anchor;
  }

  function sourceLabel(record) {
    if (!record.source_page) {
      return "Quelle in Wikipedia ansehen";
    }
    if (record.source_page === source.page_title) {
      return "Quelle: Hauptartikel";
    }
    return "Quelle: " + record.source_page;
  }

  function addFact(list, label, value) {
    if (!value) {
      return;
    }
    var row = document.createElement("div");
    var term = document.createElement("dt");
    var description = document.createElement("dd");
    term.textContent = label;
    description.textContent = value;
    row.appendChild(term);
    row.appendChild(description);
    list.appendChild(row);
  }

  function renderCard(record) {
    var card = document.createElement("li");
    card.className = "card";
    card.dataset.status = record.status || "current";

    var head = document.createElement("div");
    head.className = "card-head";

    var title = document.createElement("h3");
    title.textContent = record.name || "Triebzug " + (record.train_number || "ohne Nummer");
    head.appendChild(title);

    var badge = document.createElement("span");
    var status = record.status || "current";
    badge.className = "badge badge-" + (status === "internal" ? "internal" : status);
    badge.textContent = statusLabels[status] || status;
    head.appendChild(badge);
    card.appendChild(head);

    var facts = document.createElement("dl");
    facts.className = "facts";
    var detail = seriesDetail(record);
    var baureihe = [
      record.vehicle_type,
      record.subseries || detail.baureihe || record.series,
      detail.vmax
    ].filter(Boolean).join(" · ");
    addFact(facts, "Baureihe", baureihe || "Typ nicht in der Quelle angegeben");
    addFact(facts, "Hersteller", detail.hersteller);
    addFact(facts, "Triebzug", record.train_number ? "Triebzug " + record.train_number : "nicht angegeben");
    addFact(facts, "Beschriftung", record.cars);
    addFact(facts, "Taufe", [record.location, formatDate(record.named_on)].filter(Boolean).join(" · "));
    addFact(facts, "Zeitraum", formatRange(record));
    if (status === "internal") {
      addFact(facts, "Einordnung", categoryLabels[record.category] || record.category);
    }
    card.appendChild(facts);

    if (record.remark) {
      var remark = document.createElement("p");
      remark.className = "remark";
      remark.textContent = record.remark;
      card.appendChild(remark);
    }

    var sourceLine = document.createElement("p");
    sourceLine.className = "source-link";
    var link = document.createElement("a");
    link.href = sourceLink(record);
    link.rel = "noopener noreferrer";
    link.textContent = sourceLabel(record);
    link.title = record.source_page || "Wikipedia";
    sourceLine.appendChild(link);

    var vehicleLink = seriesLink(record);
    if (vehicleLink) {
      sourceLine.appendChild(document.createTextNode(" · "));
      var vehicleAnchor = document.createElement("a");
      vehicleAnchor.href = vehicleLink.url;
      vehicleAnchor.rel = "noopener noreferrer";
      vehicleAnchor.textContent = "Fahrzeugseite: " + vehicleLink.label;
      vehicleAnchor.title = vehicleLink.label + " in Wikipedia";
      sourceLine.appendChild(vehicleAnchor);
    }
    card.appendChild(sourceLine);

    return card;
  }

  function rank(entry, query) {
    if (!query) {
      return 0;
    }
    if (entry.names.indexOf(query) !== -1) {
      return 0;
    }
    if (entry.names.some(function (name) { return name.indexOf(query) === 0; })) {
      return 1;
    }
    if (entry.names.some(function (name) { return name.indexOf(query) !== -1; })) {
      return 2;
    }
    return 3;
  }

  function visibleEntries() {
    var tokens = state.query ? state.query.split(" ").filter(Boolean) : [];
    return searchable
      .filter(function (entry) {
        if (!state.showAll && entry.record.status !== "current") {
          return false;
        }
        if (!tokens.length) {
          return true;
        }
        return tokens.every(function (token) {
          return entry.haystack.indexOf(token) !== -1;
        });
      })
      .sort(function (left, right) {
        var rankDiff = rank(left, state.query) - rank(right, state.query);
        return rankDiff !== 0 ? rankDiff : left.index - right.index;
      });
  }

  function updateUrl() {
    if (!window.history || !window.history.replaceState) {
      return;
    }
    var url = new URL(window.location.href);
    if (state.rawQuery) {
      url.searchParams.set("q", state.rawQuery);
    } else {
      url.searchParams.delete("q");
    }
    if (state.showAll) {
      url.searchParams.delete("alle");
    } else {
      url.searchParams.set("alle", "0");
    }
    window.history.replaceState(null, "", url);
  }

  function render() {
    var entries = visibleEntries();
    var fragment = document.createDocumentFragment();
    entries.forEach(function (entry) {
      fragment.appendChild(renderCard(entry.record));
    });
    resultsEl.replaceChildren(fragment);
    emptyEl.hidden = entries.length !== 0;

    if (state.rawQuery) {
      countEl.textContent = entries.length + " Treffer für „" + state.rawQuery + "“";
    } else if (state.showAll) {
      countEl.textContent = entries.length + " Einträge";
    } else {
      countEl.textContent = entries.length + " aktuelle Einträge";
    }
    updateUrl();
  }

  var timer = 0;
  function scheduleRender() {
    window.clearTimeout(timer);
    timer = window.setTimeout(render, 90);
  }

  function syncFromInput() {
    state.rawQuery = input.value.trim();
    state.query = normalizeText(state.rawQuery);
    scheduleRender();
  }

  input.addEventListener("input", syncFromInput);
  showAllInput.addEventListener("change", function () {
    state.showAll = showAllInput.checked;
    render();
  });

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    syncFromInput();
  });

  form.addEventListener("reset", function () {
    window.setTimeout(function () {
      state.rawQuery = "";
      state.query = "";
      state.showAll = showAllInput.checked;
      render();
      input.focus();
    }, 0);
  });

  clearButton.addEventListener("click", function (event) {
    event.preventDefault();
    input.value = "";
    state.rawQuery = "";
    state.query = "";
    render();
    input.focus();
  });

  document.addEventListener("keydown", function (event) {
    var target = event.target;
    var isTyping = target && (
      target.tagName === "INPUT" ||
      target.tagName === "TEXTAREA" ||
      target.tagName === "SELECT" ||
      target.isContentEditable
    );
    if (event.key === "/" && !isTyping) {
      event.preventDefault();
      input.focus();
      input.select();
      return;
    }
    if (event.key === "Escape" && target === input && input.value) {
      event.preventDefault();
      input.value = "";
      state.rawQuery = "";
      state.query = "";
      render();
    }
  });

  var params = new URLSearchParams(window.location.search);
  var initialQuery = params.get("q") || "";
  input.value = initialQuery;
  state.rawQuery = initialQuery.trim();
  state.query = normalizeText(state.rawQuery);
  state.showAll = params.get("alle") !== "0";
  showAllInput.checked = state.showAll;
  render();

  if ("serviceWorker" in navigator && window.location.protocol !== "file:") {
    window.addEventListener("load", function () {
      navigator.serviceWorker.register("sw.js").catch(function () {});
    });
  }
})();
