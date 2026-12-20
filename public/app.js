const TALLY_FLAG_URL = "https://tally.so/r/YOUR_FLAG_FORM_ID";
const TALLY_NOMINATE_URL = "https://tally.so/r/YOUR_NOMINATE_FORM_ID";
const MAX_RESULTS = 15;
const MAX_PER_OUTLET = 3;

let zipCoords = {};
let allStories = [];

function haversineMiles(lat1, lon1, lat2, lon2) {
  const R = 3958.8;
  const toRad = (d) => (d * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

// Rough bounding box covering your 8 SoCal counties (Kern/SB down to San Diego/Riverside)
function isInsideSoCal(lat, lng) {
  return lat >= 32.5 && lat <= 35.85 && lng >= -120.7 && lng <= -114.1;
}

function capPerOutlet(stories, maxResults = MAX_RESULTS) {
  const counts = {};
  const picked = [];
  for (const s of stories) {
    const c = counts[s.outlet] || 0;
    if (c < MAX_PER_OUTLET) {
      picked.push(s);
      counts[s.outlet] = c + 1;
      if (picked.length >= maxResults) break;
    }
  }
  return picked;
}

function sortStories(stories) {
  return [...stories].sort((a, b) => {
    if (a.is_copyable_action !== b.is_copyable_action) {
      return a.is_copyable_action ? -1 : 1; // Copyable actions first
    }
    if (typeof a.distance === "number" && typeof b.distance === "number") {
      if (Math.abs(a.distance - b.distance) > 2) return a.distance - b.distance;
    }
    return b.published_at.localeCompare(a.published_at);
  });
}

function buildFlagUrl(story) {
  const params = new URLSearchParams({
    story_title: story.title,
    story_url: story.url,
    outlet: story.outlet,
  });
  return `${TALLY_FLAG_URL}?${params.toString()}`;
}

function renderStories(stories, label) {
  const resultsEl = document.getElementById("results");
  const statusEl = document.getElementById("status");
  resultsEl.innerHTML = "";
  statusEl.textContent = label;

  if (stories.length === 0) {
    const msg = document.createElement("p");
    msg.className = "empty-note";
    msg.textContent = "No matching stories in that exact window yet—try expanding to 30 miles or tapping one of the SoCal regions above.";
    resultsEl.appendChild(msg);
    return;
  }

  stories.forEach((story) => {
    const card = document.createElement("article");
    card.className = "story-card";

    const badges = document.createElement("div");
    badges.className = "badges";

    if (story.is_copyable_action) {
      const actionBadge = document.createElement("span");
      actionBadge.className = "badge badge-action";
      actionBadge.textContent = "Extra Mile Move";
      badges.appendChild(actionBadge);
    }

    const cat = document.createElement("span");
    cat.className = `badge badge-${story.category}`;
    cat.textContent = story.category;
    badges.appendChild(cat);

    const access = document.createElement("span");
    access.className = "badge badge-access";
    access.textContent = story.access === "free" ? "Free" : "Paywalled";
    badges.appendChild(access);

    const h2 = document.createElement("h2");
    const titleLink = document.createElement("a");
    titleLink.href = story.url;
    titleLink.target = "_blank";
    titleLink.rel = "noopener noreferrer";
    titleLink.textContent = story.title;
    h2.appendChild(titleLink);

    const meta = document.createElement("p");
    meta.className = "meta";
    let locText = `${story.city} · ${story.subregion}`;
    if (story.pin_type === "countywide" && typeof story.distance === "number") {
      locText += " · Regional coverage";
    } else if (typeof story.distance === "number") {
      locText += ` · ~${Math.max(1, Math.round(story.distance))} mi away`;
    }
    meta.textContent = `${story.outlet} · ${locText}`;

    const actions = document.createElement("div");
    actions.className = "card-actions";

    const read = document.createElement("a");
    read.href = story.url;
    read.target = "_blank";
    read.rel = "noopener noreferrer";
    read.textContent = `Read at ${story.outlet} ↗`;

    const flag = document.createElement("a");
    flag.href = buildFlagUrl(story);
    flag.target = "_blank";
    flag.rel = "noopener noreferrer";
    flag.className = "flag-link";
    flag.textContent = "Not Good News / Paywalled";

    actions.append(read, flag);
    card.append(badges, h2, meta, actions);
    resultsEl.appendChild(card);
  });
}

function showFallback(message) {
  document.getElementById("results").innerHTML = "";
  document.getElementById("status").textContent = "";
  document.getElementById("fallback-message").textContent = message;
  document.getElementById("fallback-box").hidden = false;
}

function searchByZip(zip, radiusMiles) {
  document.getElementById("fallback-box").hidden = true;

  if (!/^\d{5}$/.test(zip)) {
    showFallback("Please enter a 5-digit U.S. ZIP code, or pick a Southern California region below:");
    return;
  }

  const coords = zipCoords[zip];
  if (!coords) {
    showFallback(
      `We couldn’t match ZIP ${zip} to a California neighborhood area (this often happens with PO Boxes, military/business-only ZIPs, newer ZIPs, or out-of-state ZIPs). Browse Southern California good news directly:`
    );
    return;
  }

  const [lat, lng] = coords;
  if (!isInsideSoCal(lat, lng)) {
    showFallback(
      `ZIP ${zip} looks like it’s north of our current Southern California coverage (Santa Barbara & Kern south to San Diego). Want to explore local Extra Mile stories across SoCal?`
    );
    return;
  }

  const withinRadius = allStories
    .map((s) => ({ ...s, distance: haversineMiles(lat, lng, s.lat, s.lng) }))
    .filter((s) => s.distance <= radiusMiles);

  const finalList = capPerOutlet(sortStories(withinRadius), MAX_RESULTS);
  renderStories(finalList, `Showing ${finalList.length} stories within ${radiusMiles} miles of ${zip} (copyable moves first)`);
}

function browseSubregion(subregion) {
  document.getElementById("fallback-box").hidden = true;
  const filtered = allStories.filter((s) => s.subregion === subregion);
  const finalList = capPerOutlet(sortStories(filtered), MAX_RESULTS);
  renderStories(finalList, `Showing ${finalList.length} recent stories in ${subregion}`);
}

async function init() {
  const [zipsRes, storiesRes] = await Promise.all([
    fetch("/data/ca-zips.json"),
    fetch("/data/stories.json"),
  ]);
  zipCoords = await zipsRes.json();
  const data = await storiesRes.json();
  allStories = data.stories || [];

  document.getElementById("nominate-link").href = TALLY_NOMINATE_URL;

  // Show 8 recent highlights on initial page load
  const highlights = capPerOutlet(sortStories(allStories), 8);
  renderStories(highlights, "Latest Extra Mile highlights across Southern California");

  document.getElementById("search-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const zip = document.getElementById("zip-input").value.trim();
    const radius = Number(document.querySelector('input[name="radius"]:checked').value);
    searchByZip(zip, radius);
  });

  document.querySelectorAll("[data-subregion]").forEach((btn) => {
    btn.addEventListener("click", () => browseSubregion(btn.dataset.subregion));
  });
}

init();