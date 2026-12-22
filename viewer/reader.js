"use strict";

(() => {
  const $ = id => document.getElementById(id);
  const element = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  };
  const titles = {seonbong: "Seonbong", lenin_kichi: "Lenin Kichi"};
  const statuses = {prepared: "Awaiting OCR", in_progress: "In progress", reviewed: "Reviewed"};
  const directions = {"vertical-rl":"Vertical, right to left", "vertical-lr":"Vertical, left to right", "horizontal-tb":"Horizontal"};
  const count = (n, noun) => n + " " + noun + (n === 1 ? "" : "s");
  const archive = window.ARCHIVE || {pages: []};
  const pages = archive.pages.map(page => ({...page, year:page.date.slice(0,4)}));
  const frameLabel = page => page.frame > 1 ? " · Frame " + page.frame : "";
  const locationLabel = page => page.date + " · p. " + page.page + frameLabel(page);
  const viewport = $("viewport"), sheet = $("sheet"), transcript = $("transcript");
  const browse = $("browse");
  const mobile = window.matchMedia("(max-width:940px)");
  const keys = ["paper","year","date","page"];
  let entries = [], current, active, zoom = 1, fit = "page";
  let rows = new Map();
  let doubts = [], reviewIndex = -1;
  let startSize;
  const reviewed = pages.filter(p => p.status === "reviewed");
  const scope = $("reviewedOnly");
  const visiblePages = () => scope.checked ? reviewed : pages;
  scope.disabled = !reviewed.length || reviewed.length === pages.length;
  $("coverage").textContent = archive.totalFiles == null ? "" :
    reviewed.length + " reviewed · " + pages.length + " of " + archive.totalFiles + " scans";

  function showCatalog(open) {
    document.body.classList.toggle("browsing", open && mobile.matches);
    browse.setAttribute("aria-expanded", String(open && mobile.matches));
    browse.lastChild.nodeValue = open && mobile.matches ? "Close search" : "Search & browse";
    $("issue").inert = open && mobile.matches;
  }
  browse.onclick = () => showCatalog(!document.body.classList.contains("browsing"));
  mobile.addEventListener("change", () => showCatalog(false));
  showCatalog(false);

  // Narrow dependent options to values that exist in the selected newspaper and year.
  function options(changed) {
    let pool = visiblePages();
    for (const key of keys) {
      const select = $(key);
      if (keys.indexOf(key) > changed) {
        const values = [...new Set(pool.map(p => p[key]))].sort((a,b) => String(a).localeCompare(String(b), "en", {numeric:true}));
        select.replaceChildren(new Option("All", ""));
        for (const value of values) select.add(new Option(key === "paper" ? titles[value] : value, value));
      }
      if (select.value) pool = pool.filter(p => String(p[key]) === select.value);
    }
  }
  function runSearch() {
    const filters = Object.fromEntries(keys.map(key => [key, $(key).value]));
    const query = $("query").value;
    entries = archiveSearch.search(visiblePages(), filters, query, document.querySelector('[value="exact"]').checked);
    const matching = entries.reduce((n, entry) => n + entry.hits.size, 0);
    $("matches").textContent = query.trim() ? count(matching, "passage") : count(entries.length, "page");
    $("matchPages").textContent = query.trim() ? count(entries.length, "page") : "";
    const nav = $("results");
    nav.replaceChildren();
    entries.forEach((entry, index) => {
      const {page, hits} = entry;
      const node = element("div", "entry");
      entry.button = element("button","summary",titles[page.paper]);
      const state = page.status === "reviewed" ? "" : " · " + statuses[page.status];
      entry.button.append(element("small","",locationLabel(page) + state));
      entry.button.onclick = () => openEntry(index);
      node.append(entry.button);
      entry.links = new Map();
      for (const [region, spans] of hits) {
        const [a,b] = spans[0], text = region.text;
        const link = element("button","hit");
        const left = Array.from(text.slice(0,a));
        const right = Array.from(text.slice(b));
        link.append((left.length > 12 ? "…" : "") + left.slice(-12).join(""),
          element("mark","",text.slice(a,b)), right.slice(0,18).join("") + (right.length > 18 ? "…" : ""));
        link.onclick = () => openEntry(index, region);
        node.append(link);
        entry.links.set(region, link);
      }
      nav.append(node);
    });
    nav.scrollTop = 0;
    $("issue").hidden = !entries.length;
    $("empty").hidden = Boolean(entries.length);
    if (!entries.length) {
      current = active = null;
      $("emptyTitle").textContent = !window.ARCHIVE ? "Index unavailable" : pages.length ? "No matches" : "Scans awaiting review";
      $("emptyText").textContent = !window.ARCHIVE ? "Open this viewer with its generated data.js file." :
        pages.length ? "Try a shorter phrase, ignore spacing or clear the filters. Only transcribed passages are searchable." :
        "Pages will appear here as reviewed scans become available. Search will include each reconciled transcription.";
      $("clear").hidden = !pages.length;
      nav.append(element("p", "notice", pages.length ? "No results for these filters." : "No pages available yet."));
      return;
    }
    openEntry(0, null, true);
  }

  function reset(includePending = false) {
    scope.checked = reviewed.length > 0 && !includePending;
    $("query").value = "";
    document.querySelector('[value="loose"]').checked = true;
    options(-1);
    runSearch();
  }
  keys.forEach((key, i) => {
    $(key).onchange = () => { options(i); runSearch(); };
  });
  scope.onchange = () => { options(-1); runSearch(); };
  $("reset").onclick = $("clear").onclick = () => reset();
  for (const input of document.querySelectorAll('[name="match"]')) input.onchange = runSearch;
  $("query").addEventListener("input", event => { if (!event.isComposing) runSearch(); });
  $("query").addEventListener("compositionend", runSearch);
  $("query").onkeydown = event => {
    if (event.key === "Enter" && !event.isComposing && entries.length) openEntry(0);
  };

  function openEntry(index, region, filtering = false) {
    const entry = entries[index];
    if (!entry) return;
    if (!filtering) showCatalog(false);
    const nextRegion = region || entry.hits.keys().next().value;
    if (entry !== current) {
      current?.button.removeAttribute("aria-current");
      current?.links.get(active)?.removeAttribute("aria-current");
      current = entry;
      active = null;
      entry.button.setAttribute("aria-current","page");
      $("previous").disabled = !index;
      $("next").disabled = index === entries.length - 1;
      displayPage(entry);
    }
    if (nextRegion) selectRegion(nextRegion);
    if (!filtering) reveal($("results"), entry.links.get(nextRegion) || entry.button);
  }
  function move(delta) { openEntry(entries.indexOf(current) + delta); }
  $("previous").onclick = () => move(-1);
  $("next").onclick = () => move(1);

  function displayPage({page, hits}) {
    $("title").replaceChildren(titles[page.paper], element("span", "", locationLabel(page)));
    $("filename").textContent = page.source;
    $("filename").title = page.source;
    $("pageNote").textContent = page.page_note || "";
    $("pageNote").hidden = !page.page_note;
    $("focusPassage").disabled = true;
    $("status").textContent = statuses[page.status] || "Awaiting OCR";
    $("status").dataset.state = page.status;
    const image = $("image");
    image.alt = titles[page.paper] + " " + locationLabel(page);
    function unavailable() { sheet.hidden = true; $("imageError").hidden = false; }
    image.onerror = unavailable;
    sheet.hidden = false;
    $("imageError").hidden = true;
    if (/^(?:\.\.\/)?(?:[a-zA-Z0-9_-][a-zA-Z0-9_.-]*\/)*[a-zA-Z0-9_-][a-zA-Z0-9_.-]*\.png$/i.test(page.image)) {
      image.src = page.image;
    } else {
      image.removeAttribute("src");
      unavailable();
    }
    rows = new Map();
    $("boxes").replaceChildren();
    transcript.replaceChildren();
    doubts = [];
    reviewIndex = -1;
    for (const region of page.regions) {
      const {text, id, kind, direction, bbox:[x,y,w,h]} = region;
      const label = [id, kind?.replaceAll("_"," "), directions[direction]].filter(Boolean).join(" · ");
      const box = element("button", hits.has(region) ? "box match" : "box");
      box.tabIndex = -1; // The corresponding transcript button is keyboard accessible.
      box.setAttribute("aria-label", label);
      box.title = label;
      Object.assign(box.style, {
        left: x / page.width * 100 + "%", top: y / page.height * 100 + "%",
        width: w / page.width * 100 + "%", height: h / page.height * 100 + "%"
      });
      box.onclick = () => selectRegion(region, "scan");
      $("boxes").append(box);

      const article = element("article", "passage" + (kind === "headline" ? " headline" : ""));
      const button = element("button","",label);
      button.title = "Locate on scan";
      button.setAttribute("aria-pressed","false");
      const paragraph = element("p");
      paragraph.lang = "ko";
      const annotations = archiveSearch.annotations(text);
      let offset = 0, annotation = 0;
      for (const part of archiveSearch.segments(text, hits.get(region) || [], annotations)) {
        const node = part.match ? element("mark","",part.value) : document.createTextNode(part.value);
        if (part.doubt) {
          const span = element("span", "uncertain");
          span.append(node);
          paragraph.append(span);
          if (offset === annotations[annotation]?.[0]) {
            doubts.push({region, span, offset});
            annotation++;
          }
        } else paragraph.append(node);
        offset += part.value.length;
      }
      article.append(button);
      if (region.damage) article.append(element("aside","damage",region.damage));
      article.append(paragraph);
      button.onclick = () => selectRegion(region, "text");
      paragraph.onclick = () => { if (window.getSelection().isCollapsed) selectRegion(region, "text"); };
      rows.set(region, {box, article, button});
      transcript.append(article);
    }
    $("marks").hidden = !doubts.length;
    $("marks").textContent = doubts.length + " uncertain ↓";
    if (!rows.size) transcript.append(element("p","notice","No passages have been reconciled for this page yet."));
    transcript.scrollTop = 0;
    setFit("page");
  }

  function reveal(parent, child) {
    const bounds = parent.getBoundingClientRect(), rect = child.getBoundingClientRect();
    if (rect.top < bounds.top || rect.bottom > bounds.bottom) {
      parent.scrollTop += rect.top - bounds.top - Math.max(8, (bounds.height - rect.height)/2);
    }
  }
  function selectRegion(region, from) {
    if (reviewIndex >= 0) {
      doubts[reviewIndex].span.classList.remove("inspecting");
      reviewIndex = -1;
      $("marks").textContent = doubts.length + " uncertain ↓";
    }
    if (active) {
      const previous = rows.get(active);
      previous.article.classList.remove("selected");
      previous.button.setAttribute("aria-pressed","false");
      previous.box.removeAttribute("aria-pressed");
      current.links.get(active)?.removeAttribute("aria-current");
    }
    active = region;
    $("focusPassage").disabled = false;
    const {article, button, box} = rows.get(region);
    article.classList.add("selected");
    button.setAttribute("aria-pressed","true");
    box.setAttribute("aria-pressed","true");
    const link = current.links.get(region);
    link?.setAttribute("aria-current","true");
    if (from !== "text") reveal(transcript, article.querySelector("mark") || article);
    if (fit === "passage") setFit(fit);
    else if (from !== "scan") centerRegion(region);
    if (link && from) reveal($("results"), link);
  }

  function centerRegion(region) {
    const {bbox:[x,y,w,h], direction, text} = region;
    const {width, height} = viewport.getBoundingClientRect();
    const view = viewport.getBoundingClientRect();
    const page = sheet.getBoundingClientRect();
    const left = w * zoom > width ? (direction === "vertical-rl" ? (x+w)*zoom-width+10 : x*zoom-10) : (x+w/2)*zoom-width/2;
    let top = h * zoom > height ? y*zoom-10 : (y+h/2)*zoom-height/2;
    const offset = doubts[reviewIndex]?.offset ?? current.hits.get(region)?.[0]?.[0];
    if (offset != null && direction === "horizontal-tb" && h * zoom > height) {
      // Pan roughly to the matching line while retaining the verified passage box.
      const line = text.slice(0,offset).split("\n").length - .5;
      const target = (y + h * line / text.split("\n").length) * zoom - height/2;
      top = Math.max(top, Math.min(target, (y+h)*zoom-height+10));
    }
    viewport.scrollBy(page.left-view.left+left, page.top-view.top+top);
  }
  function sizeTo(mode) {
    const {width, height} = current.page;
    const widthScale = Math.max(1, viewport.clientWidth - 28) / width;
    if (mode === "passage" && active) return widthScale * width / active.bbox[2];
    return mode === "width" ? widthScale : Math.min(widthScale, Math.max(1, viewport.clientHeight - 28) / height);
  }
  function resize(newScale) {
    const {width, height} = current.page;
    zoom = Math.max(sizeTo("page"), Math.min(newScale, Math.max(4, sizeTo("width")*2)));
    sheet.style.width = width * zoom + "px";
    sheet.style.height = height * zoom + "px";
    $("scale").textContent = Math.round(zoom * 100) + "%";
    $("out").disabled = zoom <= sizeTo("page");
    $("in").disabled = zoom >= Math.max(4, sizeTo("width")*2);
    $("fitPage").setAttribute("aria-pressed", String(fit === "page"));
    $("fitWidth").setAttribute("aria-pressed", String(fit === "width"));
  }
  function setFit(mode) {
    if (!current) return;
    fit = mode;
    resize(sizeTo(mode));
    viewport.scrollTo(0,0);
    if (active) centerRegion(active);
  }
  function step(factor) {
    const before = sheet.getBoundingClientRect(), view = viewport.getBoundingClientRect();
    const x = (view.left + view.width/2 - before.left) / zoom;
    const y = (view.top + view.height/2 - before.top) / zoom;
    fit = null;
    resize(zoom * factor);
    if (active) centerRegion(active);
    else {
      const after = sheet.getBoundingClientRect();
      viewport.scrollBy(after.left - view.left + x*zoom - view.width/2, after.top - view.top + y*zoom - view.height/2);
    }
  }
  $("fitPage").onclick = () => setFit("page");
  $("fitWidth").onclick = () => setFit("width");
  $("focusPassage").onclick = () => setFit("passage");
  function inspectDoubt(index) {
    const {region, span} = doubts[index];
    selectRegion(region, "text");
    reviewIndex = index;
    span.classList.add("inspecting");
    $("marks").textContent = (index + 1) + "/" + doubts.length + " uncertain ↓";
    reveal(transcript, span);
    setFit("passage");
  }
  $("marks").onclick = () => inspectDoubt((reviewIndex + 1) % doubts.length);
  $("in").onclick = () => step(1.4);
  $("out").onclick = () => step(1/1.4);
  new ResizeObserver(() => {
    if (fit) setFit(fit);
    if (current && active) {
      const row = rows.get(active).article;
      reveal(transcript, doubts[reviewIndex]?.span || row.querySelector("mark") || row);
    }
  }).observe(viewport);

  // Use native touch scrolling, and permit click-and-drag panning with a mouse.
  let drag, moved = false;
  viewport.onpointerdown = event => {
    moved = false;
    if (event.pointerType === "mouse" && event.button === 0) {
      drag = {x:event.clientX, y:event.clientY, left:viewport.scrollLeft, top:viewport.scrollTop};
    }
  };
  viewport.onpointermove = event => {
    if (!drag || !event.buttons) return;
    const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
    if (!moved && Math.hypot(dx,dy) < 5) return;
    if (!moved) viewport.setPointerCapture(event.pointerId);
    moved = true;
    viewport.classList.add("panning");
    viewport.scrollTo(drag.left-dx,drag.top-dy);
  };
  viewport.onpointerup = viewport.onpointercancel = () => {
    drag = null;
    viewport.classList.remove("panning");
  };
  viewport.addEventListener("click", event => { if (moved) event.stopPropagation(); }, true);

  function textSize(change) {
    startSize ??= parseFloat(getComputedStyle(transcript).fontSize);
    startSize = Math.min(36,Math.max(13,startSize+change));
    transcript.style.fontSize = startSize + "px";
    $("smaller").disabled = startSize <= 13;
    $("larger").disabled = startSize >= 36;
    if (active) reveal(transcript,rows.get(active).article);
  }
  $("smaller").onclick = () => textSize(-2);
  $("larger").onclick = () => textSize(2);
  $("help").onclick = () => $("guide").showModal();
  $("close").onclick = () => $("guide").close();
  document.addEventListener("keydown", event => {
    if (event.altKey || event.metaKey || event.ctrlKey || event.isComposing || $("guide").open) return;
    if (event.key === "Escape" && mobile.matches) { showCatalog(false); browse.focus(); return; }
    if (event.target.matches("input, select") || event.target === viewport) return;
    if (event.key === "/") {
      event.preventDefault();
      showCatalog(true);
      $("query").focus();
    } else if (current && event.key === "ArrowLeft") move(-1);
    else if (current && event.key === "ArrowRight") move(1);
  });
  function followReference() {
    const [key, rid, mark] = location.hash.slice(1).split("/");
    reset(pages.some(p => p.id === key && p.status !== "reviewed"));
    const i = entries.findIndex(entry => entry.page.id === key);
    if (i < 0) return;
    const region = entries[i].page.regions.find(item => item.id === rid);
    openEntry(i, region);
    if (!region) return;
    const targets = doubts.filter(d => d.region === region);
    const target = targets[Number(mark) - 1];
    if (target) inspectDoubt(doubts.indexOf(target));
  }
  window.addEventListener("hashchange", followReference);
  followReference();
})();
