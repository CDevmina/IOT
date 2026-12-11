const $ = (id) => document.getElementById(id);

async function loadSamples() {
  const names = await (await fetch("/api/samples")).json();
  const box = $("samples");
  for (const name of names) {
    const btn = document.createElement("button");
    btn.title = name;
    btn.innerHTML = `<img src="/samples/${encodeURIComponent(name)}" alt="${name}" loading="lazy">`;
    btn.onclick = () => {
      document.querySelectorAll(".samples button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      run(`/api/analyze?sample=${encodeURIComponent(name)}`, null, `/samples/${encodeURIComponent(name)}`);
    };
    box.appendChild(btn);
  }
  if (box.firstChild) box.firstChild.click();
}

async function run(url, body, preview) {
  $("output").hidden = false;
  $("error").hidden = true;
  $("busy").hidden = false;
  if (preview) $("result-image").src = preview;
  try {
    const res = await fetch(url, { method: "POST", body });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || res.statusText);
    $("result-image").src = data.image;
    renderGate(data);
    const { image, ...rest } = data;
    $("json").textContent = JSON.stringify(rest, null, 2);
  } catch (err) {
    $("error").textContent = err.message;
    $("error").hidden = false;
  } finally {
    $("busy").hidden = true;
  }
}

function renderGate(data) {
  const list = $("gate");
  list.innerHTML = "";
  const rows = [
    ...data.vehicles.map((v) => ({ kind: v.type, plate: v.plate?.text, allowed: v.allowed, note: v.reason })),
    ...data.loose_plates.map((p) => ({ kind: "Plate only", plate: p.text, allowed: true, note: "No vehicle in frame" })),
  ];
  if (!rows.length) {
    list.innerHTML = "<li>No vehicles found</li>";
    return;
  }
  for (const r of rows) {
    const li = document.createElement("li");
    if (!r.allowed) li.classList.add("stop");
    const note = r.note || (r.plate ? "Gate opens" : "Plate not readable");
    li.innerHTML = `
      <div><div class="kind"></div><div class="note"></div></div>
      <span class="plate ${r.plate ? "" : "none"}"></span>`;
    li.querySelector(".kind").textContent = r.kind;
    li.querySelector(".note").textContent = note;
    li.querySelector(".plate").textContent = r.plate || "no plate";
    list.appendChild(li);
  }
}

function upload(file) {
  if (!file) return;
  document.querySelectorAll(".samples button").forEach((b) => b.classList.remove("active"));
  const form = new FormData();
  form.append("file", file);
  run("/api/analyze", form, URL.createObjectURL(file));
}

$("file").onchange = (e) => upload(e.target.files[0]);
const drop = $("drop");
drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
drop.ondragleave = () => drop.classList.remove("over");
drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); upload(e.dataTransfer.files[0]); };

loadSamples();
