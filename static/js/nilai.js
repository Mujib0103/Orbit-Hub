const { course, grades, csrf, url } = JSON.parse(document.querySelector("#editor-data").textContent);
const records = new Map(grades.map(r => [r.ref, r]));
const list = document.querySelector("#group-list");
const status = document.querySelector("#saved");
const result = document.querySelector("#result");
const resultValues = document.querySelector("#result-values");
const resultStatus = document.querySelector("#result-status");
let change = 0, saved = 0, timer, pending;
const closed = new Set(course.groups.map(g => g.id));
if (course.groups.length) closed.delete(course.groups[0].id);

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function field(label, control) {
  const wrap = el("label", label);
  wrap.append(control);
  return wrap;
}
function input(type, value, onChange, options = {}) {
  const n = el("input");
  n.type = type;
  n.value = value ?? "";
  Object.entries(options).forEach(([key, value]) => n.setAttribute(key, value));
  n.addEventListener("input", () => { onChange(n.value); dirty(); });
  return n;
}
function action(label, fn, cls = "small-link") {
  const b = el("button", label, cls);
  b.type = "button";
  b.addEventListener("click", fn);
  return b;
}
function option(value, text) {
  const n = el("option", text);
  n.value = value;
  return n;
}
function id() {
  return Array.from(crypto.getRandomValues(new Uint32Array(4)), x => x.toString(16).padStart(8,"0")).join("");
}
function newItem(name) {
  return {id:id(), name, manual:null, ref:""};
}
function showSaveStatus(state, text) {
  status.dataset.state = state;
  status.textContent = text;
  const current = state === "saved";
  resultValues.inert = !current;
  resultStatus.hidden = current;
  const message = state === "error" ? "Nilai terbaru belum dihitung. " + text : "Menghitung nilai terbaru…";
  if (!current && resultStatus.textContent !== message) resultStatus.textContent = message;
}
function dirty() {
  modes();
  change++;
  showSaveStatus("dirty", "Perubahan belum tersimpan");
  clearTimeout(timer);
  timer = setTimeout(flush, 650);
}
function redraw() {
  dirty();
  render();
}
function flush() {
  clearTimeout(timer);
  if (!pending && saved !== change) {
    pending = saveChanges().finally(() => { pending = null; });
  }
  return pending ?? true;
}
async function saveChanges() {
  while (saved !== change) {
    const version = change;
    showSaveStatus("saving", "Menyimpan…");
    try {
      const resp = await fetch(url, {method:"POST", headers:{"Content-Type":"application/json","X-CSRF-Token":csrf}, body:JSON.stringify(course)});
      if (!resp.headers.get("Content-Type")?.includes("application/json")) throw Error("Sesi berakhir atau server belum tersedia. Masuk kembali, lalu coba lagi.");
      const data = await resp.json();
      if (!resp.ok) throw Error(data.error || "Nilai belum tersimpan.");
      course.revision = data.revision;
      saved = version;
      if (version === change) {
        showSaveStatus("saved", "Tersimpan");
        updateResult(data.result);
        document.querySelector("#course-title").textContent = course.name.trim() || "Mata kuliah";
      }
    } catch (error) {
      if (version === change) {
        showSaveStatus("error", error.message === "Failed to fetch" ? "Koneksi terputus. Klik Simpan nilai untuk mencoba lagi." : error.message);
        return false;
      }
    }
  }
  return true;
}
function updateResult(html) {
  const openDetails = new Set([...resultValues.querySelectorAll("details[data-detail][open]")].map(d => d.dataset.detail));
  const guide = result.querySelector(".orbit-guide");
  const open = guide?.open;
  const active = document.activeElement;
  const hadFocus = guide?.contains(active);
  const wasAction = hadFocus && active.tagName === "BUTTON";
  const oldState = result.querySelector(".advice")?.dataset.state;
  resultValues.innerHTML = html;
  for (const d of resultValues.querySelectorAll("details[data-detail]")) d.open = openDetails.has(d.dataset.detail);
  const next = result.querySelector(".orbit-guide");
  if (next) {
    next.open = Boolean(open);
    if (hadFocus) {
      const target = (wasAction && next.querySelector("button")) || next.querySelector("summary");
      target.focus({preventScroll:true});
    }
    if (oldState !== result.querySelector(".advice").dataset.state) {
      next.classList.add("guide-react");
    }
  }
}

result.addEventListener("click", event => {
  const action = event.target.closest("[data-open-group], [data-open-components]");
  if (!action) return;
  const targetGroup = action.dataset.openGroup;
  const box = targetGroup ? document.getElementById("group-" + targetGroup) : list.querySelector(".group-box");
  if (box) {
    box.open = true;
    const blank = [...box.querySelectorAll(".item-row [data-score]")].find(n => n.value === "");
    (targetGroup && blank ? blank : box.querySelector("summary")).focus();
  } else {
    document.querySelector("#add-group").focus();
  }
});

function modes() {
  document.querySelector("#components").hidden = course.mode !== "components";
  document.querySelector("#letter-field").hidden = course.mode !== "letter";
  document.querySelector("#published-note").hidden = course.mode !== "published";
  document.querySelector(".weight-confirm").hidden = course.groups.reduce((sum,g) => sum + Number(g.weight || 0), 0) >= 100;
}
function render() {
  list.replaceChildren();
  for (const g of course.groups) {
    const box = el("details", null, "group-box");
    box.id = "group-" + g.id;
    box.open = !closed.has(g.id);
    const header = el("summary");
    const title = el("strong", g.name || "Jenis penilaian");
    const meta = el("small", (g.weight ?? "—") + "% · " + g.items.length + " nilai");
    header.append(title, meta);
    box.append(header);
    box.addEventListener("toggle", () => { if (box.open) closed.delete(g.id); else closed.add(g.id); });
    const body = el("div", null, "group-body stack");
    const settings = el("div", null, "group-settings");
    settings.append(
      field("Jenis penilaian", input("text",g.name,v => {g.name=v; title.textContent=v;}, {maxlength:400})),
      field("Bobot (%)",input("number",g.weight,v => {g.weight=v; meta.textContent=(v || "—")+"% · "+g.items.length+" nilai";},{min:0,step:"any"})),
      field("Ambil terbaik",input("number",g.best,v => g.best=v,{min:1,step:1,placeholder:"Semua"})));
    body.append(settings);
    for (const i of g.items) {
      const row = el("div", null, "item-row");
      const from = records.get(i.ref);
      const official = from?.score != null;
      const score = input("text", official && !i.override ? from.score : i.manual, value => {
        i.manual = value;
        if (i.ref) i.override = true;
        updateSource();
      }, {inputmode:"decimal","data-score":"",placeholder:"—"});
      score.addEventListener("blur", () => {
        const parts = /^(\d*)[.,](\d*)$/.exec(score.value.trim());
        if (!parts || !parts[1] && !parts[2]) return;
        const fraction = parts[2].slice(0, 2);
        const normalized = (parts[1] || "0") + (fraction ? "." + fraction : "");
        if (score.value === normalized) return;
        score.value = normalized;
        i.manual = normalized;
        dirty();
      });
      const scoreField = field("Nilai", score);
      row.append(field("Kegiatan", input("text",i.name,v => i.name=v,{maxlength:400})), scoreField);
      const tools = el("div", null, "item-tools");
      const restore = official ? action("Pakai nilai SCELE", () => {
        i.override = false;
        i.manual = null;
        score.value = from.score;
        updateSource();
        score.focus();
        dirty();
      }) : null;
      function updateSource() {
        scoreField.firstChild.textContent = official && !i.override ? "Nilai SCELE" : "Nilai";
        score.classList.toggle("from-scele", official && !i.override);
        if (restore) restore.hidden = !i.override;
      }
      if (restore) tools.append(restore);
      updateSource();
      if (course.groups.length > 1) {
        const move = el("select");
        move.setAttribute("aria-label","Pindahkan "+i.name+" ke jenis penilaian lain");
        move.append(option("", "Pindah…"));
        for (const other of course.groups.filter(x => x !== g)) move.append(option(other.id, other.name));
        move.addEventListener("change", () => {
          const dest = course.groups.find(x => x.id === move.value);
          if (dest) { g.items.splice(g.items.indexOf(i),1); dest.items.push(i); redraw(); }
        });
        tools.append(move);
      }
      const del = action("Hapus", () => {g.items.splice(g.items.indexOf(i),1); redraw();});
      del.setAttribute("aria-label","Hapus "+i.name);
      tools.append(del);
      row.append(tools); body.append(row);
    }
    const add = el("div", null, "group-actions");
    const many = el("input");
    Object.assign(many, {type:"number",min:1,max:500,value:1,step:1});
    many.setAttribute("aria-label","Jumlah baris baru");
    add.append(many,action("+ Baris nilai",() => {
      const count = Number(many.value);
      if (!many.reportValidity() || !Number.isInteger(count) || count < 1) return;
      for(let n=0; n<count; n++) g.items.push(newItem((g.name || "Penilaian")+" "+(g.items.length+1)));
      redraw();
    },"secondary"),action("Hapus jenis",() => {
      if (g.items.length && !window.confirm("Hapus jenis ini beserta semua baris nilainya?")) return;
      course.groups.splice(course.groups.indexOf(g),1); redraw();
    },"small-link danger"));
    body.append(add);
    box.append(body); list.append(box);
  }
  const missing = [...records.values()].filter(r => !course.groups.some(g => g.items.some(i => i.ref === r.ref)));
  if (missing.length && course.groups.length) {
    const restore = el("select");
    restore.append(option("","Pilih nilai SCELE yang belum dipakai"));
    for (const r of missing) restore.append(option(r.ref,r.name));
    restore.addEventListener("change", () => {
      if (!restore.value) return;
      const r=records.get(restore.value);
      course.groups[0].items.push({...newItem(r.name),ref:r.ref});
      closed.delete(course.groups[0].id); redraw();
    });
    list.append(field("Tambahkan kembali ke jenis pertama",restore));
  }
}
for (const field of document.querySelectorAll("[data-field]")) {
  function readField() {
    if (field.type === "radio" && !field.checked) return;
    const name = field.dataset.field;
    const value = field.type === "checkbox" ? field.checked : field.value;
    const previous = course[name] ?? (field.type === "checkbox" ? false : "");
    if (String(previous) === String(value)) return;
    course[name] = value;
    dirty();
  }
  field.addEventListener("input", readField);
  // Also pick up typing or a browser-restored value before this module loaded.
  readField();
}
document.querySelector("#add-group").addEventListener("click",() => {
  const g = {id:id(),name:"Jenis baru",weight:null,best:null,items:[]};
  course.groups.push(g); redraw();
  list.querySelectorAll(".group-box:last-of-type input")[0]?.select();
});
document.querySelector("#save").addEventListener("click",flush);
window.addEventListener("beforeunload", e => { if (change !== saved) {e.preventDefault(); e.returnValue="";} });
document.addEventListener("click", async e => {
  const a = e.target.closest("a[href]");
  if (a && a.origin===location.origin && a.target!=="_blank" && !e.ctrlKey && !e.metaKey && saved!==change) {
    e.preventDefault();
    if (await flush()) location.assign(a.href);
  }
});
document.addEventListener("submit",async e => {
  if (saved === change) return;
  e.preventDefault();
  if (await flush()) e.target.submit();
});
render();
modes();
