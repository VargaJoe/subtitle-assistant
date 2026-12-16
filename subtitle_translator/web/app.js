import {formatTimestamp, parseTimestamp, reviewed, fingerprint, newDraft, isDirty,
  changeField, mergeDraft, rebaseDraft, changesFor, matchesEntry, targetReadiness,
  pendingAfterError, restorePending, pendingWarningVisible, targetExportPlan, exportPlanCurrent,
  draftReviewDownloadUrl} from "./state.mjs";
import {createLibrary} from "./library.mjs";
import {createVideo} from "./video.mjs";

const $ = id => document.getElementById(id);
const app = {config:null, projectId:null, project:null, revision:null, entries:[], byId:new Map(),
  rows:new Map(), drafts:new Map(), selectedId:null, job:null, batch:null, projects:[],
  connected:false, busy:false, busyKind:null, pending:null, targetValidation:null,
  exportConfirmation:null, draftExports:new Map(),
  context:null, contextPanel:null, contextEdit:null, affected:new Set(), impactLabel:"",
  refreshing:false, refreshAgain:false, stopped:false};
const stateLabels = {pending:"Várakozik",running:"Dolgozik",pause_requested:"Szünet kérve",
  paused:"Szünetel",cancelled:"Beküldés leállítva",failed:"Hiba",completed:"Befejezte a munkát"};
const phaseLabels = {starting:"Előkészítés",analyzing:"Szöveg áttekintése",translating:"Fordítás",
  validating:"Ellenőrzés",waiting:"Várakozás",paused:"Szünet visszaigazolva",finished:"Az agent befejezte a munkafázist",failed:"Hibajelzés"};
const errorMessages = {
  video_unavailable:"A videó nem található vagy megváltozott. Ellenőrizd a fájlt és az útvonalat, majd rendeld hozzá újra.",
  video_tools_missing:"A videóhoz FFmpeg és FFprobe szükséges. A feliratot ezek nélkül is szerkesztheted.",
  invalid_video:"A videó nem olvasható. Ellenőrizd a fájlt és a formátumot.",
  invalid_path:"Adj meg érvényes helyi fájlútvonalat az engedélyezett mappán belül.",
  video_out_of_range:"Az időpont az eltolással együtt kívül esik a videón. Ellenőrizd az időpontot és az eltolást.",
  frame_unavailable:"A képkocka nem érhető el. Ellenőrizd a videó hozzárendelését.",
  frame_stale:"A képkocka már nem érvényes. Ellenőrizd az időzítést és kérj új képet.",
  path_outside_allowed_root:"A fájlnak az engedélyezett helyi mappán belül kell lennie.",
  unauthorized:"A helyi kapcsolat lejárt. Indítsd el újra a Feliratműhelyt az indítóval.",
  revision_conflict:"Közben módosult a projekt. A javításod megmaradt; töltsd be és hasonlítsd össze a friss állapotot.",
  translation_incomplete:"Még van hiányzó vagy ellenőrizendő fordítás. Ellenőrizd a javításokat, vagy tölts le jelölt munkaváltozatot.",
  invalid_timestamp:"Az időpont hibás. A befejezésnek a kezdés után kell lennie.",
  invalid_translation:"A szöveg nem lehet üres és nem tartalmazhat üres feliratblokkot.",
  invalid_subtitle:"A fájlban hibás SRT-bejegyzés van. A projekt nem jött létre; ellenőrizd a felirat szerkezetét.",
  source_encoding_error:"A fájl karakterkódolása nem megfelelő. Válassz másik kódolást a megnyitásnál.",
  source_formatting_requires_review:"A forrás formázását előbb javítani kell.",
  invalid_translation_formatting:"A fordítás formázási jelölése hiányos vagy nem támogatott.",
  formatting_scope_changed:"A fordítás formázása eltér a forrástól. Ellenőrizd a kiemelések hatókörét.",
  speaker_markers_changed:"A beszélőjelölések megváltoztak. Ellenőrizd a párbeszéd sorainak jelölését.",
  accessibility_markers_changed:"Hang- vagy zenejelölés hiányzik a fordításból.",
  timing_anchor_changed:"A fordítás formázása megváltoztatná az időzített bejegyzések határait. Ellenőrizd a szöveget és a sortöréseket.",
  workspace_busy:"A munkatér most foglalt. A javításod megmaradt; próbáld újra rövidesen.",
  workspace_migration_required:"A munkatér korábbi változatú; a szerkesztéshez frissíteni kell.",
  migration_backup_exists:"Már létezik korábbi migrációs mentés. Nem írjuk felül; a munkatér állapotát ellenőrizni kell.",
  request_id_conflict:"Ez a kérésazonosító már más tartalomhoz tartozik. A korábbi mentést nem módosítottuk.",
  file_too_large:"A felirat túl nagy ehhez a megnyitási módhoz.",
  request_too_large:"A felirat túl nagy ehhez a megnyitási módhoz.",
  job_not_running:"A munka szünetel vagy leállt. A folytatást külön kell kérni.",
  language_change_conflict:"Már van mentett fordítás, javaslat vagy helyi kontextus. Másik nyelvpárhoz nyisd meg a fájlt új feliratként.",
  invalid_language:"Adj meg forrás- és célnyelvet is, legfeljebb 32 karakterrel.",
  invalid_file_name:"A kiválasztott fájl neve .srt végződésű legyen.",
  plan_stale:"A besorolás vagy az egyik fájl megváltozott. Ellenőrizd újra az előnézetet.",
  delivery_stale:"Közben változott a kijelölés vagy a felirat. Frissítsd a letöltések állapotát.",
  preview_stale:"Az előnézet óta másik módosítás érkezett. Ellenőrizd az új állapotot mentés előtt.",
  correction_conflict:"A javítás alapja megváltozott, vagy már van javaslat erre a sorra. Nyisd meg az aktuális változatot.",
  finding_stale:"Az észrevétel már nem aktuális. Frissítsd az ellenőrzési listát.",
  quality_blocked:"Blokkoló hiba van a kijelölt feliratokban. Nyisd meg az ellenőrzési listát.",
  library_conflict:"A kiválasztott csoport vagy felirat nincs a könyvtárban. Ellenőrizd a Lomtárat is.",
  queue_conflict:"A felirat a fordítási sor része. Előbb állítsd le a sort.",
  queue_active:"Már van aktív fordítási sor. Előbb állítsd le a sort.",
  queue_inactive:"Nincs aktív fordítási sor. Jelöld ki újra a feliratokat.",
  queue_not_running:"A fordítási sor várakozik. Ellenőrizd az aktuális feliratot, majd folytasd a sort.",
  queue_not_current:"Még egy korábbi feliraton van a sor. A fordítási sorban ellenőrizheted a sorrendet.",
  invalid_context:"Ellenőrizd a kontextus típusát, forrását és hatókörét. A jelenetek nem fedhetik egymást és a határuk nem vághat ketté fordítási egységet.",
  selection_too_large:"A teljes egységek együtt több mint 50 000 karaktert tartalmaznak. Szűkítsd a kijelölést egy jelenetre vagy néhány sorra.",
  proposal_stale:"A javaslat alapja közben megváltozott. Ellenőrizd az aktuális szöveget.",
  proposal_not_found:"A javaslat már nem elérhető. Frissítsd a javaslatok listáját.",
  batch_already_prepared:"Már van függő fordítási csomag. Előbb zárd le a jelenlegi feladatot.",
  invalid_ticket:"A megnyitási hivatkozás lejárt vagy már felhasználták. Használd újra a helyi indítót.",
  source_integrity_error:"Az archivált eredeti sértetlensége nem igazolható. Az export leállt.",
  project_integrity_error:"A projekt exportellenőrzése hibát talált. A mentett adatokat nem írtuk felül."
};

class ToolError extends Error {
  constructor(error) { super(errorMessages[error.code] || error.message || "A művelet nem sikerült."); this.code=error.code; this.details=error.details; }
}

function notify(message, kind="info", action=null) {
  const box=$("global-message");
  box.className=`notice ${kind === "error" ? "error" : kind === "warning" ? "warning" : ""}`;
  box.replaceChildren(document.createTextNode(message)); box.hidden=false;
  if (action) {
    const button=document.createElement("button"); button.className="button compact";
    button.textContent=action.label; button.addEventListener("click",action.run);
    const wrapper=document.createElement("div"); wrapper.className="notice-actions"; wrapper.append(button); box.append(wrapper);
  }
  if (kind === "error" || action) {
    const bounds=box.getBoundingClientRect();
    if (bounds.top < 0 || bounds.bottom > innerHeight) box.scrollIntoView({block:"nearest"});
  }
}

function showError(error) { notify(error.message || String(error),"error"); }

function connection(online, label=null) {
  app.connected=online;
  const el=$("connection-status"); el.className=`connection${online ? "" : " offline"}`;
  el.replaceChildren(Object.assign(document.createElement("i"),{}), document.createTextNode(label || (online ? "Helyben kapcsolódva" : "Nincs kapcsolat")));
}

async function request(path, body, method=body === undefined ? "GET" : "POST") {
  const grouped=/^(collection|delivery|review|workflow|video)\./.test(body?.operation);
  const controller=new AbortController(), timer=setTimeout(()=>controller.abort(),grouped ? 120000 : 15000);
  try {
  let response;
  try {
    const headers={"Accept":"application/json"};
    if (body !== undefined) { headers["Content-Type"]="application/json"; headers["X-Subtitle-UI"]="1"; }
    response=await fetch(path,{method,credentials:"same-origin",headers,
      body:body === undefined ? undefined : JSON.stringify(body),signal:controller.signal,cache:"no-store"});
  } catch (error) {
    connection(false);
    const failure=new Error("A helyi kiszolgáló nem érhető el. Indítsd el a Start-SubtitleAssistant.cmd fájlt; a böngészőlap önmagában nem indítja el. A mentetlen javításaid megmaradtak, a függő kérés azonos kérésként újraküldhető.");
    failure.code="transport_unknown"; throw failure;
  }
  // A reached server with a malformed response is a different failure from a
  // stopped/unreachable server. Neither proves that a pending write failed.
  let envelope;
  try {
    envelope=await response.json();
    if (typeof envelope?.ok !== "boolean") throw new Error("Invalid envelope");
  } catch {
    const failure=new Error(`A helyi kiszolgáló hibás választ adott (HTTP ${response.status}). A függő mentés nyugtáját ellenőrizd; a kérésazonosítót megőriztük.`);
    failure.code="invalid_api_response"; throw failure;
  }
  connection(response.status !== 401,response.status === 401 ? "Kapcsolódás szükséges" : null);
  return envelope;
  } finally { clearTimeout(timer); }
}

async function operation(name, arguments_={}) {
  const result=await request("/api/v1/operations",{operation:name,arguments:arguments_});
  if (!result.ok) throw new ToolError(result.error);
  return result.data;
}

function pendingKey() { return `subtitle-assistant.pending:${app.config.workspace}`; }
// A season of base64 uploads can exceed sessionStorage. Store only this tab's
// pending request ID there and keep large request bodies in IndexedDB until
// the server returns a conclusive response or an exact receipt.
async function largeRequest(id, mode, value) {
  const db=await new Promise((resolve,reject)=>{
    const open=indexedDB.open("subtitle-assistant-requests",1);
    open.onupgradeneeded=()=>open.result.createObjectStore("uploads");
    open.onerror=()=>reject(open.error);
    open.onsuccess=()=>resolve(open.result);
  });
  try {
    return await new Promise((resolve,reject)=>{
      const tx=db.transaction("uploads",mode === "get" ? "readonly" : "readwrite");
      const store=tx.objectStore("uploads");
      const req=mode === "put" ? store.put(value,id) : store[mode](id);
      tx.oncomplete=()=>resolve(req.result);
      tx.onabort=()=>reject(tx.error);
    });
  } finally { db.close(); }
}

function persistPending(previous) {
  if (!app.pending && previous?.kind === "collection") largeRequest(previous.args.request_id,"delete").catch(()=>{});
  const pending=app.pending?.kind === "collection" ? {upload:app.pending.args.request_id} : app.pending;
  if (pending) sessionStorage.setItem(pendingKey(),JSON.stringify(pending));
  else sessionStorage.removeItem(pendingKey());
  $("pending-panel").hidden=!pendingWarningVisible(app.pending);
}

function setBusy(value, kind=null) {
  app.busy=value; app.busyKind=kind; document.body.classList.toggle("busy",value);
  renderEditor(); renderJob();
  for (const id of ["import-submit","export-source","export-target","pending-receipt","pending-retry","stop-server"]) $(id).disabled=value || (Boolean(app.pending) && !id.startsWith("pending-"));
  renderReadiness(); updateContextControls();
}

async function mutation(kind, path, operationName, arguments_, meta={}) {
  if (app.busy || app.pending) { notify("Előbb fejezd be vagy ellenőrizd a folyamatban lévő mentést.","warning"); return; }
  const args={...arguments_,request_id:crypto.randomUUID()};
  app.pending={kind,path,operation:operationName,args,meta,resultState:"in_flight"};
  try {
    if (kind === "collection") await largeRequest(args.request_id,"put",app.pending);
    persistPending();
  } catch {
    if (kind === "collection") largeRequest(args.request_id,"delete").catch(()=>{});
    app.pending=null;
    const error=new Error("A böngésző nem tudta eltárolni a kérést. Nem küldtünk módosítást. Ellenőrizd a böngésző helyi tárhelyét.");
    if (["import","library","collection","season"].includes(kind)) library.report(error);
    else showError(error);
    return;
  }
  return sendPending();
}

async function sendPending() {
  const pending=app.pending; if (!pending || app.busy) return;
  setBusy(true,pending.kind);
  try {
    const body=pending.operation ? {operation:pending.operation,arguments:pending.args} : pending.args;
    const response=await request(pending.path,body);
    if (response.ok && response.request_id !== pending.args.request_id) {
      const failure=new Error("Eltérő kérésazonosító érkezett. Ellenőrizd a mentés nyugtáját.");
      failure.code="invalid_api_response"; throw failure;
    }
    if (!response.ok) {
      app.pending=pendingAfterError(pending,response.error.code); persistPending(pending);
      throw new ToolError(response.error);
    }
    app.pending=null; persistPending(pending);
    await applyMutation(pending,response.data);
    return response.data;
  } catch (error) {
    if (app.pending) { app.pending=pendingAfterError(pending,error.code); persistPending(); }
    if (["library","import","collection","season"].includes(pending.kind) || pending.operation === "review.edit") library.report(error);
    else showError(error);
    if (error.code === "revision_conflict") await refreshProject(true).catch(showError);
  } finally { setBusy(false); }
}

async function checkReceipt(retry=false) {
  const pending=app.pending; if (!pending || app.busy) return;
  setBusy(true,pending.kind);
  try {
    const request_id=pending.args.request_id;
    const result=await request("/api/v1/operations",{operation:"request.receipt",arguments:{request_id}});
    if (!result.ok) {
      if (result.error.code !== "request_not_found") throw new ToolError(result.error);
      if (!retry) notify("Ehhez a kéréshez még nincs nyugta. Az azonos kérés újraküldése nem duplikálja a mentést.","warning");
    } else {
      const expected=pending.operation || (pending.kind === "import" ? "project.import" : "project.export");
      const receipt=result.data;
      if (result.request_id !== request_id || receipt.operation !== expected) {
        throw new Error("A nyugta eltérő művelethez tartozik. A függő kérést megőriztük.");
      }
      if (receipt.state === "completed") {
        app.pending=null; persistPending(pending);
        await applyMutation(pending,receipt.result);
        return;
      }
      if (!retry) notify("A mentés még folyamatban van. Szükség esetén ugyanazt a kérést küldd újra.","warning");
    }
  } catch(error) {
    showError(error); return;
  } finally { setBusy(false); }
  if (retry && app.pending === pending) return sendPending();
}

function download(url) {
  const link=document.createElement("a"); link.href=url; link.download=""; document.body.append(link); link.click(); link.remove();
}

function draftExportsKey() { return `subtitle-assistant.draft-exports:${app.config.workspace}`; }

function renderDraftExport() {
  const record=app.draftExports.get(app.projectId), url=draftReviewDownloadUrl(record?.requestId);
  $("draft-export-notice").hidden=!url;
  if (!url) return;
  $("draft-export-detail").textContent=`${record.revision}. mentett változat · ${record.pendingCount} ellenőrizendő bejegyzés, ebből ${record.missingCount} fordítás nélkül. A jelölt SRT további ellenőrzést igényel; a letöltés nem állítja átnézettre a bejegyzéseket.`;
  $("draft-review-download").href=url;
}

async function applyMutation(pending, data) {
  if (pending.kind === "season" || pending.kind === "collection") return library.seasonSaved(pending,data);
  if (pending.operation === "review.edit") {
    $("review-dialog").close();
    pending={...pending,args:pending.args.change};
    data=data.result;
  }
  if (pending.kind === "library" || pending.meta?.bulk) {
    await library.saved(pending,data);
  } else if (pending.kind === "import") {
    $("import-dialog").close(); await loadProjects(); await selectProject(data.project.project_id);
    const warnings=data.inspection?.warning_count || 0;
    notify(`A felirat megnyílt. ${data.project.entry_count} bejegyzés${warnings ? ` · ${warnings} figyelmeztetés` : ""}.`);
  } else if (pending.kind === "export") {
    download(data.download_url || `/ui/download/${pending.args.request_id}`);
    if (pending.args.variant === "draft") {
      const record={requestId:pending.args.request_id,revision:pending.args.expected_revision,
        pendingCount:data.draft?.pending_count ?? pending.meta?.pendingCount ?? 0,
        missingCount:data.draft?.missing_count ?? pending.meta?.missingCount ?? 0};
      app.draftExports.set(pending.args.project_id,record);
      try { sessionStorage.setItem(draftExportsKey(),JSON.stringify([...app.draftExports])); } catch {}
      renderDraftExport();
      notify("A DRAFT munkaváltozat letöltése elindult. Az ellenőrzési lista külön is letölthető a projekt állapotánál.","warning");
    } else notify("Az SRT elkészült, a letöltés elindult. A munkatér exports mappájában is megmarad.");
  } else {
    if (pending.args.project_id !== app.projectId) {
      notify("A másik projektben a művelet sikeresen befejeződött.");
      await loadProjects(); return;
    }
    if (["save","restore"].includes(pending.kind)) {
      app.drafts.delete(pending.meta.entry_id);
      if (pending.kind === "restore") $("history-dialog").close();
      notify(pending.kind === "save" ? "A javítás mentve. Az eredeti felirat változatlan." : "A korábbi változat visszaállítva, új előzményként mentve.");
    } else if (pending.kind === "video") {
      video.saved(pending);
    } else if (pending.kind === "context") {
      closeContextEdit();
      notify(`Kontextus mentve · ${data.affected.length} érintett bejegyzés.`);
      showImpact(data.affected);
    } else if (pending.kind === "prepare") {
      notify("A célzott csomag elkészült. A fordításhoz add át az azonosítót a külső agentnek.");
      openPanel("proposals");
    } else if (pending.kind === "decide") {
      notify(pending.args.decision === "accept" ? "A javaslat mentve. A védett sorok védelme megmaradt." : "A javaslatot elutasítottad. A fordítás változatlan.");
    } else notify({pause:"A szünetkérés elküldve. Várjuk az agent visszajelzését.",resume:"A munka folytatható.",cancel:"A folyamatban lévő csomag visszavonva. További eredménye nem írható be."}[pending.meta.action] || "A művelet mentve.");
    await refreshProject(true); await loadProjects();
  }
}

async function loadProjects() {
  await library.load();
  if (app.projectId && !app.projects.some(p=>p.project_id === app.projectId)) {
    app.projectId=null; app.project=null; app.revision=null; app.context=null; app.contextPanel=null;
    app.entries=[]; app.selectedId=null; app.byId.clear(); app.rows.clear(); app.job=null; app.batch=null;
    $("breadcrumb-project").textContent="Munkatér"; document.title="Feliratműhely · Subtitle Assistant";
  }
  if (!app.projectId) { video.reset(); $("welcome").hidden=false; $("project-content").hidden=true; }
}

async function selectProject(projectId) {
  if (app.projectId === projectId && app.entries.length) {
    document.body.classList.remove("sidebar-open"); $("sidebar-toggle").setAttribute("aria-expanded","false");
    return;
  }
  if (app.contextEdit || (app.projectId && (app.pending || app.busy && !["import","collection"].includes(app.busyKind)))) {
    notify("Projektváltás előtt fejezd be a kontextus szerkesztését vagy a folyamatban lévő mentést.","warning");
    return;
  }
  video.reset();
  app.context=null; app.contextPanel=null; app.affected.clear(); app.impactLabel="";
  $("context").hidden=true; $("context-list").replaceChildren(); $("impact-bar").hidden=true;
  $("search").value=""; $("filter").value="all"; $("context-filter").value=""; $("selection-tools").hidden=true;
  $("global-message").hidden=true;
  app.projectId=projectId; app.project=null; app.revision=null; app.entries=[]; app.byId.clear(); app.rows.clear(); app.selectedId=null; app.job=null; app.batch=null; app.targetValidation=null;
  $("cue-list").replaceChildren(); $("editor").hidden=true;
  $("welcome").hidden=true; $("project-content").hidden=false; $("project-title").textContent="Projekt betöltése…";
  $("export-source").disabled=true; $("export-target").disabled=true; $("export-target").textContent="Fordítás ellenőrzése…";
  $("readiness-card").className="readiness-card checking";
  $("readiness-title").textContent="A fordítás állapotának betöltése…";
  $("readiness-count").textContent=""; $("readiness-detail").textContent="";
  $("review-pending").hidden=true; $("retry-validation").hidden=true;
  $("draft-export-notice").hidden=true;
  document.body.classList.remove("sidebar-open"); $("sidebar-toggle").setAttribute("aria-expanded","false");
  try { sessionStorage.setItem(`subtitle-assistant.project:${app.config.workspace}`,projectId); } catch {}
  library.reveal(projectId);
  await refreshProject(true);
}

async function readEntries(projectId) {
  for (let attempt=0;attempt<3;attempt++) {
    let cursor=null, revision=null, consistent=true; const items=[];
    do {
      const page=await operation("entry.list",{project_id:projectId,limit:500,cursor});
      if (revision === null) revision=page.revision;
      if (page.revision !== revision) { consistent=false; break; }
      items.push(...page.items); cursor=page.next_cursor;
    } while(cursor);
    if (consistent) return {items,revision};
  }
  throw new Error("A projekt most gyorsan változik. A következő frissítésnél újra betöltjük; a saját javításod megmaradt.");
}

async function refreshProject(force=false) {
  if (!app.projectId || app.stopped) return;
  if (app.refreshing) { app.refreshAgain ||= force; return; }
  app.refreshing=true; const projectId=app.projectId;
  try {
    const [status,job]=await Promise.all([operation("project.status",{project_id:projectId}), operation("job.status",{project_id:projectId})]);
    if (app.projectId !== projectId) return;
    const changedJob=app.job?.batch_id !== job.batch_id || app.job?.state !== job.state;
    app.project=status.project; app.job=job;
    if (force || app.revision !== status.project.revision) {
      const [page,context]=await Promise.all([readEntries(projectId),operation("context.get",{project_id:projectId})]);
      if (app.projectId !== projectId || page.revision !== context.revision) return;
      if (app.context && !app.pending && !app.busy && !job.batch_id &&
          context.proposals.some(p=>p.state === "pending" && !app.context.proposals.some(old=>old.proposal_id === p.proposal_id))) {
        notify("Új fordítási javaslat érkezett. A Javaslatok lapon összevetheted a mentett szöveggel.");
      }
      if (!app.context || app.context.context_revision !== context.context_revision) {
        app.affected=new Set(context.last_affected); app.impactLabel="Érintett bejegyzések";
        if (!app.affected.size && $("filter").value === "affected") $("filter").value="all";
      }
      app.context=context;
      app.entries=page.items; app.byId=new Map(page.items.map(entry=>[entry.entry_id,entry])); app.revision=page.revision;
      app.project.revision=page.revision;
      for (const entry of app.entries) {
        if (app.drafts.has(entry.entry_id)) app.drafts.set(entry.entry_id,mergeDraft(app.drafts.get(entry.entry_id),entry,app.revision));
      }
      renderRows();
      if (!app.selectedId || !app.byId.has(app.selectedId)) selectEntry(app.entries[0]?.entry_id);
      else {
        if (!app.drafts.has(app.selectedId)) app.drafts.set(app.selectedId,newDraft(app.byId.get(app.selectedId),app.revision));
        renderEditor();
      }
      renderContext();
    } else if (changedJob) renderContext();
    renderProject(); renderJob(); renderReadiness();
    void ensureTargetValidation();
    const listed=app.projects.find(item=>item.project_id === projectId);
    if (!app.busy && !app.contextEdit && listed && (listed.revision !== app.revision || listed.job_state !== job.state)) {
      await loadProjects();
      if (app.projectId !== projectId) return;
    }
    const jobKey=JSON.stringify([job.state,job.freshness,job.batch_id]);
    if (app.lastJobKey !== jobKey) { app.lastJobKey=jobKey; renderRows(); }
    if (job.batch_id && app.batch?.batch_id !== job.batch_id) {
      const currentBatchId=job.batch_id;
      try {
        const {batch}=await operation("batch.get",{batch_id:currentBatchId});
        if (app.projectId === projectId && app.job?.batch_id === currentBatchId) { app.batch=batch; renderJob(); renderRows(); }
      } catch { /* A concurrently closed batch is represented by the next job update. */ }
    } else if (!job.batch_id) app.batch=null;
  } finally {
    app.refreshing=false;
    if (app.refreshAgain || app.projectId !== projectId) { app.refreshAgain=false; queueMicrotask(()=>refreshProject(true).catch(showError)); }
  }
}

function renderProject() {
  if (!app.project) return;
  const p=app.project, source=p.source_language.toUpperCase(), target=p.target_language.toUpperCase();
  $("project-title").textContent=p.name; $("breadcrumb-project").textContent=p.name;
  $("project-languages").textContent=`${source} → ${target} · FELIRATPROJEKT`;
  $("project-meta").textContent=`${p.entry_count} időzített bejegyzés · ${app.revision}. mentett változat · az eredeti megőrizve`;
  $("source-column").textContent=`FORRÁS · ${source}`; $("target-column").textContent=`FORDÍTÁS · ${target}`;
  $("source-language-label").textContent=source; $("target-language-label").textContent=target;
  $("target-editor").lang=p.target_language;
  document.title=`${p.name} · Feliratműhely`;
}

function readiness() {
  return targetReadiness(app.entries,app.job,app.revision,app.targetValidation);
}

function issueMessage(issue) {
  return errorMessages[issue?.code] || issue?.message || "Az export ellenőrzése nem sikerült. Ellenőrizd a fordítást.";
}

function renderReadiness() {
  if (!app.project) return;
  const view=readiness(), plan=targetExportPlan(view,app.projectId,app.revision), blocked=app.busy || Boolean(app.pending) || Boolean(app.exportConfirmation);
  // Polling must not repeatedly announce an unchanged live status card.
  const text=(id,value)=>{ if ($(id).textContent !== value) $(id).textContent=value; };
  const titles={review:`${view.pending.length} bejegyzés ellenőrzésre vár`,checking:"Az export ellenőrzése folyamatban",
    ready:"A fordítás letölthető",invalid:"A fordítás exportja javítást igényel",error:"Az export ellenőrzése nem sikerült"};
  text("readiness-title",`${view.agentFinished ? "Az agent végzett · " : ""}${titles[view.state]}`);
  text("issue-count",String(view.pending.length+Number(Boolean(view.issue))));
  $("readiness-card").className=`readiness-card ${view.state}`;
  text("readiness-count",`${view.reviewedCount} / ${view.total} átnézett bejegyzés`);
  let detail;
  if (view.state === "review") {
    const ordinals=view.pending.slice(0,12).map(entry=>`#${entry.ordinal}`).join(", ");
    detail=`Hiányzó vagy még nem átnézett fordítás: ${ordinals}${view.pending.length > 12 ? ` és további ${view.pending.length-12}` : ""}. Megerősítéssel jelölt munkaváltozat és ellenőrzési lista tölthető le.`;
  } else if (["invalid","error"].includes(view.state)) detail=`${issueMessage(view.issue)}${view.state === "invalid" ? " Megerősítéssel munkaváltozat kérhető; az SRT szerkezetét a kiszolgáló ellenőrzi." : ""}`;
  else if (view.state === "ready") detail="A mentett fordítás és az SRT szerkezete sikeresen ellenőrizve.";
  else detail="Az átnézettség után a mentett szöveg formázását és az SRT szerkezetét is ellenőrizzük.";
  text("readiness-detail",detail);
  $("review-pending").hidden=!["review","invalid"].includes(view.state);
  $("review-pending").textContent=view.state === "review" ? "Hiányzó és ellenőrizendő megmutatása" : "Bejegyzések megtekintése";
  $("review-pending").disabled=blocked;
  $("retry-validation").hidden=view.state !== "error";
  $("retry-validation").disabled=blocked;
  $("export-target").textContent=view.state === "ready" ? "Fordítás letöltése ↓"
    : plan?.variant === "draft" ? "Munkaváltozat letöltése ↓"
    : view.state === "checking" ? "Export ellenőrzése…" : "Export újraellenőrzése";
  $("export-target").disabled=blocked || view.state === "checking";
  $("export-source").disabled=blocked;
  renderDraftExport();
}

async function ensureTargetValidation(force=false) {
  if (!app.project || app.entries.length !== app.project.entry_count || readiness().pending.length) return;
  const projectId=app.projectId, revision=app.revision;
  if (app.targetValidation?.revision === revision && (!force || app.targetValidation.status === "checking")) return;
  const validation={projectId,revision,status:"checking"};
  app.targetValidation=validation; renderReadiness();
  try {
    const result=await operation("project.validate",{project_id:projectId});
    if (app.projectId !== projectId || app.revision !== revision || app.targetValidation !== validation) return;
    if (result.revision !== revision) {
      app.targetValidation=null;
      void refreshProject(true).catch(showError);
      return;
    }
    app.targetValidation={...validation,status:"complete",target_ready:result.target_ready,
      issue:result.target_issue || null};
  } catch (error) {
    if (app.projectId !== projectId || app.revision !== revision || app.targetValidation !== validation) return;
    app.targetValidation={...validation,status:"error",issue:{code:error.code,message:error.message}};
  } finally {
    if (app.projectId === projectId) {
      renderReadiness();
      if (app.contextPanel === "issues") renderContext();
    }
  }
}

function showReviewEntries() {
  const view=readiness();
  $("search").value="";
  $("filter").value=view.pending.length ? "pending" : "all";
  const issueIds=view.issue?.details?.entry_ids || [view.issue?.details?.entry_id];
  const first=view.pending[0] || app.entries.find(entry=>issueIds.includes(entry.entry_id)) || app.byId.get(app.selectedId) || app.entries[0];
  renderRows();
  if (first) selectEntry(first.entry_id,true);
}

function renderJob() {
  if (!app.job) return;
  const job=app.job, stale=job.freshness === "stale";
  const active=job.state === "running" && !stale;
  $("agent-name").textContent=job.agent_label || "Nincs aktív agent";
  $("job-state").textContent=stale && ["running","pause_requested"].includes(job.state) ? "Elavult munkajelzés" : stateLabels[job.state] || job.state;
  $("job-state").className=`badge ${stale && ["running","pause_requested"].includes(job.state) ? "warning" : ["paused","pause_requested"].includes(job.state) ? "warning" : job.state === "failed" ? "danger" : ""}`;
  const detail=[];
  if (stale && ["running","pause_requested"].includes(job.state)) detail.push("Az agent nem adott friss életjelet; nem tudjuk, dolgozik-e még.");
  else if (job.state === "pause_requested") detail.push("A szünetet kértük, az agent még nem igazolta vissza.");
  else if (job.batch_id && job.state === "pending") detail.push("Az előkészített csomag külső agentre vár.");
  else if (!job.agent_label) detail.push("Az agent munkája itt követhető. Kézzel is szerkeszthetsz.");
  else detail.push(phaseLabels[job.phase] || job.phase);
  if (job.batch_id && app.batch?.batch_id === job.batch_id && app.batch.state === "prepared") {
    const ordinals=app.batch.units.flatMap(unit=>unit.source_entries.map(entry=>entry.ordinal));
    const numbers=ordinals.length <= 6 ? ordinals.map(n=>`#${n}`).join(", ") : `${ordinals.length} bejegyzés`;
    detail.push(`Csomag · ${numbers}`);
  }
  $("job-detail").textContent=detail.join(" · ");
  $("activity-icon").className=`activity-icon${active ? " working" : ""}${stale && job.state === "running" ? " stale" : ""}`;
  const percent=job.total_entries ? Math.round(100*job.completed_entries/job.total_entries) : 0;
  $("progress-fill").style.width=`${percent}%`; $("job-progress").setAttribute("aria-valuenow",String(percent));
  $("progress-count").textContent=`${job.completed_entries} / ${job.total_entries}`;
  if (job.last_seen === null) $("heartbeat").textContent="Még nincs életjel";
  else {
    const seconds=Math.max(0,Math.floor(Date.now()/1000-job.last_seen));
    $("heartbeat").textContent=`Életjel: ${seconds < 60 ? `${seconds} mp` : seconds < 3600 ? `${Math.floor(seconds/60)} perce` : `${Math.floor(seconds/3600)} órája`}`;
    $("heartbeat").title=new Date(job.last_seen*1000).toLocaleString("hu-HU");
  }
  $("job-pause").hidden=["paused","cancelled","completed","failed"].includes(job.state);
  $("job-pause").disabled=app.busy || Boolean(app.pending) || job.state === "pause_requested";
  $("job-resume").hidden=!["paused","pause_requested","cancelled","failed"].includes(job.state);
  $("job-resume").disabled=app.busy || Boolean(app.pending);
  $("job-cancel").disabled=app.busy || Boolean(app.pending) || job.state === "cancelled" || (!job.agent_label && !job.batch_id);
}

function matches(entry) {
  if ($("filter").value === "affected" && !app.affected.has(entry.ordinal)) return false;
  if ($("filter").value === "stale" && !entry.stale_reasons?.length) return false;
  return matchesEntry(entry,$("filter").value,$("search").value);
}

function staleLabel(entry) {
  const labels={source:"forrás",timing:"időzítés",context:"kontextus"};
  return (entry.stale_reasons || []).map(reason=>labels[reason] || reason).join(", ");
}

function focusEditor(field) {
  $(field).focus({preventScroll:true});
  $("editor").scrollIntoView({block:"nearest"});
}

function rowNodes(entry) {
  const row=document.createElement("div"); row.className="cue-row"; row.role="option"; row.id=`row-${entry.ordinal}`; row.tabIndex=-1;
  const anchor=document.createElement("span"), number=document.createElement("span"), time=document.createElement("span");
  number.className="cue-number"; time.className="cue-time"; anchor.append(number,time);
  const source=document.createElement("span"), target=document.createElement("span"), state=document.createElement("span");
  source.className="cue-text source"; target.className="cue-text"; state.className="cue-state";
  const badge=document.createElement("span"), protection=document.createElement("span"), dirty=document.createElement("span");
  badge.className="badge"; protection.className="protected-label"; dirty.className="dirty-label"; state.append(badge,protection,dirty);
  source.title="Forrás szerkesztése"; target.title="Fordítás szerkesztése";
  row.append(anchor,source,target,state);
  row.addEventListener("click",event=>{
    selectEntry(entry.entry_id);
    if (event.target === source || event.target === target) focusEditor(event.target === source ? "source-editor" : "target-editor");
  });
  row.addEventListener("keydown",event=>{
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault(); selectEntry(entry.entry_id);
      if (event.key === "Enter") focusEditor(event.shiftKey ? "source-editor" : "target-editor");
    }
  });
  return {row,number,time,source,target,badge,protection,dirty,lastFingerprint:null};
}

function renderRows() {
  if (!app.projectId) return;
  let visible=0; const fragment=document.createDocumentFragment();
  const activeOrdinals=app.job?.state === "running" && app.job.freshness === "fresh" && app.batch && app.batch.batch_id === app.job.batch_id
    ? new Set(app.batch.units.flatMap(unit=>unit.source_entries.map(entry=>entry.ordinal))) : new Set();
  for (const entry of app.entries) {
    let nodes=app.rows.get(entry.entry_id);
    if (!nodes) { nodes=rowNodes(entry); app.rows.set(entry.entry_id,nodes); fragment.append(nodes.row); }
    const key=fingerprint(entry);
    if (key !== nodes.lastFingerprint) {
      nodes.number.textContent=`#${String(entry.ordinal).padStart(3,"0")}`;
      nodes.time.textContent=`${formatTimestamp(entry.start_ms)} →\n${formatTimestamp(entry.end_ms)}`;
      nodes.source.textContent=entry.source_text; nodes.target.textContent=entry.target?.text || "Még nincs fordítás";
      nodes.target.className=`cue-text${entry.target ? "" : " missing"}`;
      nodes.badge.textContent=staleLabel(entry) ? `Elavult · ${staleLabel(entry)}` : reviewed(entry) ? "Átnézve" : entry.target ? "Ellenőrizendő" : "Nincs fordítás";
      nodes.badge.className=`badge${reviewed(entry) ? "" : entry.target ? " warning" : " muted"}`;
      nodes.protection.textContent=entry.target?.protected ? "Kézi védelem" : "";
      nodes.protection.hidden=!entry.target?.protected;
      nodes.lastFingerprint=key;
    }
    const selected=entry.entry_id === app.selectedId;
    nodes.row.classList.toggle("selected",selected); nodes.row.classList.toggle("active-batch",activeOrdinals.has(entry.ordinal));
    nodes.row.setAttribute("aria-selected",String(selected)); nodes.row.tabIndex=selected ? 0 : -1;
    nodes.row.hidden=!matches(entry); if (!nodes.row.hidden) visible++;
    const draft=app.drafts.get(entry.entry_id); nodes.dirty.hidden=!draft || !isDirty(draft); nodes.dirty.textContent="Mentetlen javítás";
  }
  $("cue-list").append(fragment); $("visible-count").textContent=`${visible} / ${app.entries.length}`;
  $("no-matches").hidden=visible !== 0;
  const dirtyCount=[...app.drafts.values()].filter(isDirty).length;
  $("draft-count").textContent=`${dirtyCount} mentetlen javítás`; $("draft-count").hidden=dirtyCount === 0;
  $("selection-tools").hidden=!app.selectedId || app.rows.get(app.selectedId)?.row.hidden;
  updateContextControls();
}

function selectedDraft() { return app.drafts.get(app.selectedId); }

function selectEntry(entryId, focus=false) {
  if (!entryId || !app.byId.has(entryId)) return;
  app.selectedId=entryId;
  if (!app.drafts.has(entryId)) app.drafts.set(entryId,newDraft(app.byId.get(entryId),app.revision));
  else app.drafts.set(entryId,mergeDraft(app.drafts.get(entryId),app.byId.get(entryId),app.revision));
  $("editor").hidden=false; renderRows(); renderEditor();
  if (focus) { app.rows.get(entryId).row.focus({preventScroll:true}); app.rows.get(entryId).row.scrollIntoView({block:"nearest"}); }
}

function moveEntry(direction, focus=false) {
  const entries=app.entries.filter(matches), index=entries.findIndex(e=>e.entry_id === app.selectedId);
  const next=entries[Math.max(0,Math.min(entries.length-1,index+direction))];
  if (next) selectEntry(next.entry_id,focus);
}

function renderEditor() {
  video.sync();
  const draft=selectedDraft(); if (!draft) return;
  const entry=app.byId.get(draft.entryId); if (!entry) return;
  $("editor-title").textContent=`Bejegyzés #${String(entry.ordinal).padStart(3,"0")}`;
  $("selected-number").textContent=`Kijelölve · #${entry.ordinal}`;
  const stale=staleLabel(entry);
  $("translation-status").textContent=[entry.target?.protected && "Kézi védelem",
    entry.target && `Fordítás kontextusa · ${entry.target.context_revision ?? "—"}`,
    stale && `Elavult fordítás · módosult adat — ${stale}`].filter(Boolean).join("   ·   ");
  $("translation-status").classList.toggle("stale",Boolean(stale));
  const dirty=isDirty(draft), blocked=Boolean(draft.conflict), saving=app.busyKind === "save" || app.pending?.kind === "save" && app.pending?.meta.entry_id === draft.entryId;
  $("save-status").textContent=saving ? "Mentés ellenőrzése…" : blocked ? "Párhuzamos változás" : dirty ? "Mentetlen javítás" : "Mentve";
  $("save-status").className=`save-status${blocked ? " conflict" : dirty ? " dirty" : ""}`;
  for (const [id,key] of [["source-editor","source_text"],["target-editor","target_text"],["start-time","start"],["end-time","end"]]) {
    if ($(id).value !== draft.values[key]) $(id).value=draft.values[key];
    $(id).disabled=saving;
  }
  $("protect-target").checked=draft.values.protected; $("review-target").checked=draft.values.reviewed;
  $("protect-target").disabled=saving || !draft.values.target_text.trim(); $("review-target").disabled=saving || !draft.values.target_text.trim();
  $("save-edit").disabled=!dirty || blocked || app.busy || Boolean(app.pending);
  $("discard-edit").disabled=!dirty || saving; $("history-open").disabled=app.busy;
  $("conflict-panel").hidden=!blocked;
  if (blocked) {
    const current=draft.conflict.entry;
    $("remote-summary").textContent=`${current.target?.text || "nincs fordítás"} · ${formatTimestamp(current.start_ms)}–${formatTimestamp(current.end_ms)}`;
  }
  try {
    const duration=(parseTimestamp(draft.values.end)-parseTimestamp(draft.values.start))/1000;
    $("duration").textContent=duration > 0 ? `${duration.toLocaleString("hu-HU",{maximumFractionDigits:3})} s` : "Hibás időtartam";
    const plain=draft.values.target_text.replace(/<[^>]*>/g,"").replace(/\s+/g," ").trim();
    const cps=duration > 0 ? plain.length/duration : 0;
    $("reading-speed").textContent=plain ? `${cps > 20 ? "Gyors felirat · " : ""}${cps.toLocaleString("hu-HU",{maximumFractionDigits:1})} karakter/s` : "";
    $("reading-speed").className=`reading-speed${cps > 20 ? " fast" : ""}`;
  } catch { $("duration").textContent="Ellenőrizd az időpontot"; $("reading-speed").textContent=""; }
}

function editField(key, value) {
  const draft=selectedDraft(); if (!draft) return;
  app.drafts.set(draft.entryId,changeField(draft,key,value)); renderEditor(); renderRows();
}

async function saveEdit() {
  const draft=selectedDraft(); if (!draft || app.busy || app.pending) return;
  try {
    const changes=changesFor(draft);
    await mutation("save","/api/v1/operations","entry.edit",{project_id:app.projectId,entry_id:draft.entryId,
      expected_project_revision:draft.baseRevision,actor:"Kézi javítás · GUI",changes},{entry_id:draft.entryId});
  } catch(error) { showError(error); }
}

function hasProjectDrafts() {
  return app.contextEdit?.dirty || [...app.drafts.values()].some(d=>app.byId.has(d.entryId) && isDirty(d));
}

async function confirmDraftExport(plan) {
  const dialog=$("draft-export-dialog");
  $("draft-confirm-count").textContent=`${plan.pendingCount} bejegyzés még nincs átnézve; ebből ${plan.missingCount} fordítás nélkül maradt. A hiányzó fordítás helyére a mentett forrásszöveg kerül.`;
  $("draft-confirm-issue").hidden=!plan.validationIssue;
  $("draft-confirm-issue").textContent=plan.validationIssue ? `A végleges export ellenőrzése további hibát jelzett: ${issueMessage(plan.validationIssue)} A munkaváltozatot külön is ellenőrizd.` : "";
  app.exportConfirmation=plan; renderReadiness(); dialog.returnValue="";
  try {
    const closed=new Promise(resolve=>dialog.addEventListener("close",()=>resolve(dialog.returnValue === "download"),{once:true}));
    dialog.showModal();
    return await closed;
  } finally { app.exportConfirmation=null; renderReadiness(); }
}

async function exportProject(variant) {
  if (!app.project || app.busy || app.pending || app.exportConfirmation) return;
  if (hasProjectDrafts()) {
    notify("Előbb mentsd vagy vesd el a projekt mentetlen javításait. A letöltés a mentett változatot tartalmazná.","warning"); return;
  }
  const plan=variant === "target" ? targetExportPlan(readiness(),app.projectId,app.revision)
    : {projectId:app.projectId,revision:app.revision,variant};
  if (!plan) {
    if (readiness().state === "error") await ensureTargetValidation(true);
    return;
  }
  if (plan.requiresConfirmation && !await confirmDraftExport(plan)) return;
  if (!exportPlanCurrent(plan,app.projectId,app.revision)) {
    notify("A megerősítés közben módosult a projekt. Ellenőrizd a friss állapotot, majd kérd újra a letöltést.","warning"); return;
  }
  if (hasProjectDrafts()) {
    notify("Előbb mentsd vagy vesd el a projekt mentetlen javításait.","warning"); return;
  }
  await mutation("export","/ui/export",null,{project_id:plan.projectId,variant:plan.variant,expected_revision:plan.revision},
    {pendingCount:plan.pendingCount,missingCount:plan.missingCount});
}

async function openHistory() {
  const entry=app.byId.get(app.selectedId); if (!entry) return;
  const projectId=app.projectId, entryId=entry.entry_id;
  $("history-title").textContent=`#${String(entry.ordinal).padStart(3,"0")} · Előzmények`;
  $("history-list").textContent="Mentett változatok betöltése…"; $("history-dialog").showModal();
  try {
    const history=await operation("entry.history",{project_id:projectId,entry_id:entryId});
    $("history-list").replaceChildren();
    if (!history.items.length) { $("history-list").textContent="Ehhez a bejegyzéshez még nem történt mentett módosítás."; return; }
    for (const change of [...history.items].reverse()) {
      const item=document.createElement("article"); item.className="history-item";
      const heading=document.createElement("header"), actor=document.createElement("strong"), time=document.createElement("small");
      actor.textContent=change.actor; time.textContent=new Date(change.created_at).toLocaleString("hu-HU"); heading.append(actor,time); item.append(heading);
      const columns=document.createElement("div"); columns.className="history-columns";
      for (const [title,snapshot] of [["Előtte",change.before],["Utána",change.after]]) {
        const section=document.createElement("div"), h=document.createElement("h3"), source=document.createElement("pre"), target=document.createElement("pre"), timing=document.createElement("span");
        h.textContent=title; source.textContent=snapshot.source_text; target.textContent=snapshot.target_text ?? "Nincs fordítás";
        timing.className="history-timing"; timing.textContent=`${formatTimestamp(snapshot.start_ms)} → ${formatTimestamp(snapshot.end_ms)}`;
        section.append(h,timing,source,target); columns.append(section);
      }
      const restore=document.createElement("button"); restore.className="button compact"; restore.textContent="Az előtte álló változat visszaállítása";
      const draft=app.drafts.get(entryId); restore.disabled=app.busy || Boolean(app.pending) || Boolean(draft && isDirty(draft));
      if (restore.disabled) restore.title="Előbb mentsd vagy vesd el a saját javításodat.";
      restore.addEventListener("click",()=>mutation("restore","/api/v1/operations","entry.restore",{
        project_id:projectId,change_id:change.change_id,expected_project_revision:app.revision,actor:"Kézi visszaállítás · GUI"},{entry_id:entryId}));
      item.append(columns,restore); $("history-list").append(item);
    }
  } catch(error) { $("history-list").textContent=error.message; }
}

const kinds={address:"Megszólítás",name:"Névhasználat",nickname:"Becenév",term:"Kifejezés",rank:"Rang",phrase:"Visszatérő mondat",
  identity:"Film vagy epizód azonosítása",story:"Történet",genre:"Műfaj",tone:"Hangnem",
  character:"Szereplő",relationship:"Kapcsolat",scene:"Jelenet",speaker:"Beszélő",question:"Nyitott kérdés"};
const scopes={series:"Sorozat",film:"Film",episode:"Epizód",scene:"Jelenet"};
const origins={human:"Emberi döntés",observation:"Megfigyelés",inference:"Következtetés",metadata:"Metaadat"};
const library=createLibrary({app,operation,mutation,notify,showError,selectProject,refreshProject,
  loadProjects,action,node,kinds,origins,stateLabels,isDirty,inspectEntry,download,formatTimestamp});
const video=createVideo({app,operation,mutation,notify,action,node,currentScene});
const reasons={gap:"időrés",topic:"témaváltás",marker:"szöveges jel",start:"kezdés"};
const panelNames={records:"Kontextus és glosszárium",questions:"Nyitott kérdések és bizonytalan adatok",
  scenes:"Jelenetek",issues:"Javítandó bejegyzések",proposals:"Fordítási javaslatok"};
for (const [id,options] of [["record-kind",kinds],["context-filter",kinds],["record-scope",scopes],["record-origin",origins]]) {
  for (const [key,label] of Object.entries(options)) $(id).add(new Option(label,key));
}

function node(tag,text,className="") {
  const el=document.createElement(tag); el.textContent=text; el.className=className; return el;
}

function action(label,run,primary=false) {
  const button=node("button",label,`button compact${primary ? " primary" : ""}`);
  button.type="button"; button.addEventListener("click",run); return button;
}

function rangeOf(scene) {
  return app.entries.filter(e=>e.ordinal >= scene.start && e.ordinal <= scene.end).map(e=>e.ordinal);
}

function openPanel(panel) {
  if (app.contextEdit || !app.context) return;
  app.contextPanel=panel; renderContext(); $("context-list").scrollTop=0;
  if (panel) $("context").scrollIntoView({block:"nearest"});
}

function showImpact(ordinals,label="Érintett bejegyzések",focusOrdinal=ordinals[0]) {
  app.affected=new Set(ordinals); app.impactLabel=label;
  $("search").value=""; $("filter").value=ordinals.length ? "affected" : "all";
  openPanel(null);
  const entry=app.entries.find(e=>e.ordinal === focusOrdinal);
  if (entry) {
    selectEntry(entry.entry_id,true);
    $("impact-bar").scrollIntoView({block:"nearest"});
  } else renderRows();
}

function inspectEntry(entry) {
  if (!entry) return;
  $("filter").value="all"; $("search").value="";
  openPanel(null); selectEntry(entry.entry_id,true); focusEditor("target-editor");
}

function renderRecord(record) {
  const item=node("article","","record-item"), info=node("div","");
  const bounds=record.scope === "scene" ? ` · #${record.start}–${record.end}` : "";
  const source=record.shared_from;
  const scope=source ? `Közös · ${source.name} · csak olvasható` : scopes[record.scope];
  const title=record.frame ? `Képi megfigyelés · ${formatTimestamp(record.frame.video_ms)}` : record.key;
  info.append(node("small",`${kinds[record.kind]} · ${scope}${bounds} · ${origins[record.origin]}`),
    node("strong",title),node("p",record.value));
  const person=value=>value === "unknown" ? "ismeretlen" : value;
  const details=[record.speaker && `Beszélő · ${person(record.speaker)}`,record.addressee && `Címzett · ${person(record.addressee)}`,
    record.aliases?.length && `Más nevek · ${record.aliases.join(", ")}`,record.forms?.length && `Alakok · ${record.forms.join(", ")}`];
  if (details.some(Boolean)) info.append(node("p",details.filter(Boolean).join(" / ")));
  if (record.citation) {
    const citation=record.citation;
    const origin=app.projects.find(p=>p.project_id === citation.project_id);
    info.append(node("p",`${origin?.name || citation.project_id} · #${citation.ordinal} · ${citation.reason}`));
    if (record.effective_from) info.append(node("small","A döntés ettől a jelzéstől érvényes."));
  }
  info.append(node("small",`${record.source} · ${record.actor} · v${record.version}${record.inherited_from ? " · átvett adat" : ""}`));
  if (record.needs_review || record.origin === "inference") info.append(node("span","Ellenőrizendő","badge warning"));
  const tools=node("div","","context-tools");
  if (record.evidence_ids?.length) {
    const evidence=record.evidence_ids.map(id=>app.byId.get(id)?.ordinal).filter(Boolean);
    tools.append(action(`Bizonyíték (${evidence.length})`,()=>showImpact(evidence,"Bizonyíték")));
  }
  if (record.affected?.length) tools.append(action(`Érintettek (${record.affected.length})`,()=>showImpact(record.affected,record.key)));
  if (record.scope === "scene") tools.append(action(`#${record.start}–${record.end} megnyitása`,()=>showImpact(rangeOf(record),record.key)));
  if (record.frame) {
    tools.append(action("Képkocka",()=>video.open({frame_id:record.frame.frame_id})));
    if (!source) tools.append(action("Eltávolítás a kontextusból",()=>{
      if (app.busy || app.pending || app.contextEdit) return;
      if (confirm("Kiveszed ezt a megfigyelést a kontextusból? Az érintett fordításokat újra ellenőrizni kell.")) {
        projectMutation("context","context.edit",{delete_id:record.id});
      }
    }));
  } else if (source) {
    tools.append(action("Helyi kivétel",()=>editContext({...record,id:undefined,shared_from:undefined,
      origin:"human",scope:"scene",start:null,end:null,evidence_ids:[]})));
  } else {
    if (record.kind === "scene" && !record.needs_review) tools.append(action("Képkocka",()=>video.open({scene_id:record.id})));
    tools.append(action("Szerkesztés",()=>editContext(record)));
    if (record.kind !== "scene" && library.canShare()) tools.append(action("Közössé tétel",()=>library.promote(record)));
  }
  item.append(info,tools); return item;
}

function renderSuggestion(scene,index) {
  const item=node("article","","record-item"), info=node("div","");
  info.append(node("strong",`#${scene.start}–${scene.end} · ${formatTimestamp(scene.start_ms)} → ${formatTimestamp(scene.end_ms)}`),
    node("small",`Javasolt határ · ${scene.reasons.map(reason=>reasons[reason] || reason).join(", ")}`));
  const tools=node("div","","context-tools");
  tools.append(action("Megnyitás",()=>showImpact(rangeOf(scene),`Jelenetjavaslat · #${scene.start}–${scene.end}`)),
    action("Határok szerkesztése",()=>editContext({kind:"scene",scope:"scene",key:`Jelenet ${index+1}`,
      start:scene.start,end:scene.end,origin:"inference",source:`Jelenetjavaslat · #${scene.start}–${scene.end}`})));
  item.append(info,tools); return item;
}

function renderIssue(entry) {
  const item=node("article","","record-item"), info=node("div","");
  const status=staleLabel(entry) ? `Elavult · ${staleLabel(entry)}` : entry.target ? "Ellenőrizendő" : "Hiányzó fordítás";
  info.append(node("strong",`#${entry.ordinal} · ${status}${entry.target?.protected ? " · Kézi védelem" : ""}`),
    node("p",entry.target?.text || entry.source_text));
  const tools=node("div","","context-tools");
  tools.append(action("Javítás",()=>inspectEntry(entry)),action("Újrafordítás",()=>showImpact([entry.ordinal])));
  item.append(info,tools); return item;
}

function renderProposal(proposal) {
  const item=node("article","","proposal"), stale=proposal.state === "stale";
  item.append(node("strong",`${proposal.actor} · ${proposal.entries.length} bejegyzés · ${proposal.context_revision}. kontextusváltozat`));
  if (stale) item.append(node("p","Elavult javaslat. Az alapjául szolgáló adatok megváltoztak, ezért csak elutasíthatod.","form-error"));
  for (const change of proposal.entries) {
    const entry=app.byId.get(change.entry_id), pair=node("div","","comparison");
    const anchor=node("div","");
    const label=action(`#${change.ordinal}${entry?.target?.protected ? " · Kézi védelem" : ""}`,()=>inspectEntry(entry));
    anchor.append(label,node("p",entry?.source_text || ""));
    const current=node("div",""), proposed=node("div","");
    current.append(node("small","Jelenlegi fordítás"),node("p",entry?.target?.text ?? "Még nincs fordítás"));
    proposed.append(node("small","Javaslat"),node("p",change.text));
    pair.append(anchor,current,proposed); item.append(pair);
  }
  const tools=node("div","","context-tools");
  const reject=action("Elutasítás",()=>decideProposal(proposal,"reject"));
  reject.dataset.decision="reject"; tools.append(reject);
  if (!stale) {
    const accept=action("Javaslat elfogadása",()=>decideProposal(proposal,"accept"),true);
    accept.dataset.decision="accept"; tools.append(accept);
  }
  item.append(tools); return item;
}

function renderContext() {
  const c=app.context, panel=app.contextPanel;
  if (!c) return;
  $("context").hidden=false;
  const questions=c.records.filter(record=>record.kind === "question" || record.needs_review || record.origin === "inference");
  const glossaryReviews=c.glossary_reviews || [];
  $("proposal-count").classList.toggle("active",Boolean(c.proposals.length));
  for (const [id,count] of [["record",c.records.length],["question",questions.length+glossaryReviews.length],["proposal",c.proposals.length]]) {
    $(`${id}-count`).textContent=count;
  }
  for (const button of document.querySelectorAll("[data-panel]")) {
    button.setAttribute("aria-expanded",String(button.dataset.panel === panel));
    button.setAttribute("aria-controls","context-panel");
  }
  $("context-panel").hidden=!panel || Boolean(app.contextEdit);
  if (panel && !app.contextEdit) {
    const list=$("context-list"), content=document.createDocumentFragment();
    $("context-title").textContent=panelNames[panel];
    $("context-filter").hidden=panel !== "records";
    $("context-inherit").hidden=panel !== "records" || !inheritanceSources().length;
    $("context-new").hidden=["issues","proposals"].includes(panel);
    $("context-new").textContent=panel === "questions" ? "＋ Új kérdés" : panel === "scenes" ? "＋ Új jelenet" : "＋ Új adat";
    if (panel === "records") {
      const candidate=c.candidate || {};
      const title=[candidate.title,candidate.year,candidate.season != null && `${candidate.season}. évad`,
        candidate.episode != null && `${candidate.episode}. rész`].filter(Boolean).join(" · ");
      const summary=node("div","","context-tools");
      summary.append(node("small",`${c.context_revision}. változat · Fájlnév alapján, ellenőrizendő · ${title || "Nincs találat"}`));
      if (!c.records.some(record=>record.kind === "identity")) summary.append(action("Azonosítás",()=>editContext({
        kind:"identity",scope:candidate.episode != null ? "episode" : "film",key:title,source:candidate.source || "Fájlnév",origin:"inference"})));
      if (c.last_affected.length) summary.append(action(`Legutóbb érintett (${c.last_affected.length})`,()=>showImpact(c.last_affected)));
      content.append(summary);
      const records=c.records.filter(record=>!$("context-filter").value || record.kind === $("context-filter").value);
      if (!records.length) content.append(node("p","Nincs ilyen adat. Az Új adat gombbal rögzíthetsz megszólítást, nevet vagy történeti részletet."));
      for (const record of records) content.append(renderRecord(record));
    } else if (panel === "scenes") {
      for (const record of c.records.filter(record=>record.kind === "scene")) content.append(renderRecord(record));
      content.append(node("p","A javasolt határokat ellenőrizd a párbeszéd alapján. Szerkesztésük megőrzi az időzítést."));
      c.suggestions.forEach((scene,index)=>content.append(renderSuggestion(scene,index)));
    } else if (panel === "questions") {
      for (const review of glossaryReviews) {
        const record=c.records.find(r=>r.id === review.record_id);
        const item=node("article","","record-item");
        item.append(node("p",`Ellenőrizd a név vagy kifejezés alakját · ${record.key} → ${record.value}. Lehet helyes ragozás is.`),
          action(`#${review.ordinals.join(", #")} megnyitása`,()=>showImpact(review.ordinals,record.key)));
        content.append(item);
      }
      for (const record of questions) content.append(renderRecord(record));
      if (!questions.length && !glossaryReviews.length) content.append(node("p","Nincs rögzített bizonytalanság. Ha például nem ismert a beszélő, itt feljegyezheted a kérdést."));
    } else if (panel === "issues") {
      const {pending:issues,issue}=readiness();
      if (issue) {
        const detail=node("article","","record-item");
        detail.append(node("p",issueMessage(issue),"form-error"),action("Ellenőrzés megnyitása",showReviewEntries));
        content.append(detail);
      } else if (!issues.length) content.append(node("p","Minden fordítás átnézett. A szerkezeti ellenőrzés eredményét az export állapota mutatja."));
      for (const entry of issues) content.append(renderIssue(entry));
    } else if (panel === "proposals") {
      if (app.job?.batch_id) {
        content.append(node("p","Az előkészített csomagot külső agent dolgozza fel. Add át neki a csomagazonosítót, ha még nem kapta meg."));
        content.append(node("code",app.job.batch_id));
      } else if (!c.proposals.length) content.append(node("p","Nincs elbírálásra váró javaslat. Jelölj ki egy bejegyzést, majd válaszd a Célzott újrafordítást."));
      for (const proposal of c.proposals) content.append(renderProposal(proposal));
    }
    list.replaceChildren(content);
  }
  updateContextControls();
}

function updateContextControls() {
  const c=app.context, edit=app.contextEdit, locked=app.busy || Boolean(app.pending);
  video.sync();
  library.updateControls();
  if (!c) return;
  for (const button of document.querySelectorAll("[data-panel], #target-one, #show-scene, #context-new, #context-inherit")) {
    button.disabled=Boolean(edit) || locked;
  }
  $("context-fields").disabled=locked;
  if (edit) {
    const changed=edit.revision !== c.context_revision || edit.source !== sourceVersion();
    const current=edit.id && c.records.find(record=>record.id === edit.id);
    $("context-conflict").hidden=!changed;
    $("context-conflict").textContent=changed ? `Közben változott a forrás, az időzítés vagy a kontextus. ${current ? `Mentett adat · ${current.key} — ${current.value}. ` : ""}A friss változat betöltése elveti a mezők mentetlen tartalmát.` : "";
    $("context-save").disabled=changed; $("context-delete").disabled=changed;
    $("context-reload").hidden=!changed;
  }
  for (const button of $("context-list").querySelectorAll("[data-decision]")) button.disabled=locked;
  $("affected-option").disabled=!app.affected.size;
  const active=$("filter").value === "affected" && app.affected.size;
  $("impact-bar").hidden=!active;
  if (active) {
    const visible=app.entries.filter(matches), count=visible.length;
    $("impact-title").textContent=`${app.impactLabel} · ${count} / ${app.affected.size} bejegyzés`;
    const links=$("impact-links"), first=visible.slice(0,8), key=first.map(e=>e.entry_id).join(",")+":"+count;
    if (links.dataset.key !== key) {
      links.dataset.key=key;
      links.replaceChildren(...first.map(entry=>action(`#${entry.ordinal}`,()=>selectEntry(entry.entry_id,true))));
      if (count > first.length) links.append(node("small",`+ ${count-first.length} a listában`));
    }
    const unavailable=["paused","pause_requested","cancelled","failed"].includes(app.job?.state);
    const reason=app.job?.batch_id ? "Már van függő csomag. Az azonosítót a Javaslatok alatt találod."
      : unavailable ? "Folytasd az agent munkáját az előkészítéshez."
      : edit || hasProjectDrafts() ? "Előbb fejezd be a szerkesztést és mentsd a javításokat."
      : "A látható sorok teljes fordítási egységeit külső agent dolgozza fel. A javaslatot te fogadod el.";
    $("impact-hint").textContent=reason;
    $("impact-prepare").disabled=!count || locked || unavailable || Boolean(app.job?.batch_id) || Boolean(edit) || hasProjectDrafts();
  }
}

function syncContextFields() {
  const kind=$("record-kind").value, scope=$("record-scope");
  if (kind === "scene") scope.value="scene";
  scope.disabled=kind === "scene";
  const range=scope.value === "scene";
  $("record-first").hidden=$("record-last").hidden=!range;
  $("record-start").disabled=$("record-end").disabled=!range;
  $("record-start").max=$("record-end").max=app.entries.length;
  const glossary=["name","nickname","term","phrase","rank"].includes(kind);
  $("key-label").textContent=glossary ? "Forrásalak" : kind === "identity" ? "Cím, év, évad és rész" : kind === "address" ? "Név vagy megszólítás a forrásban" : "Téma vagy név";
  $("value-label").textContent=glossary ? "Kötött célnyelvi alak" : kind === "address" ? "Megszólítás és tegezés vagy magázás" : kind === "question" ? "Kérdés" : "Leírás";
  $("record-hint").textContent=kind === "scene" ? "A határokat teljes fordítási egységekre állítsd. Az időzítés változatlan marad."
    : range ? "A döntés csak a megadott sorszámok között érvényes."
    : "A forrás megadásával később is visszakereshető, mire épül a döntés. A bizonytalan adatot jelöld következtetésként.";
}

function currentScene() {
  const entry=app.byId.get(app.selectedId);
  if (!entry || !app.context) return null;
  const contains=scene=>scene.start <= entry.ordinal && scene.end >= entry.ordinal;
  return app.context.records.find(record=>record.kind === "scene" && contains(record))
    || app.context.suggestions.find(contains);
}

function inheritanceSources() {
  return app.projects.filter(project=>project.project_id !== app.projectId &&
    project.source_language === app.project?.source_language && project.target_language === app.project?.target_language);
}

function editContext(record={},inherit=false) {
  if (app.pending || app.busy || !app.context || record.shared_from || record.frame) return;
  app.contextEdit={id:record.id,revision:app.context.context_revision,source:sourceVersion(),inherit,dirty:false};
  $("context-panel").hidden=true; $("context-form").hidden=false;
  $("context-heading").textContent=inherit ? "Sorozatszótár átvétele" : record.id ? "Kontextus szerkesztése" : "Új kontextusadat";
  $("context-save").textContent=inherit ? "Szótár átvétele" : "Kontextus mentése";
  $("context-delete").hidden=!record.id;
  $("context-record").hidden=inherit; $("inherit-fields").hidden=!inherit;
  for (const input of $("context-record").querySelectorAll("input,textarea,select")) input.disabled=inherit;
  $("inherit-project").disabled=!inherit;
  if (inherit) {
    const projects=inheritanceSources();
    $("inherit-project").replaceChildren(new Option("Válassz projektet",""),
      ...projects.map(project=>new Option(`${project.name} · ${project.source_language} → ${project.target_language}`,project.project_id)));
  } else {
    const scene=currentScene(), ordinal=app.byId.get(app.selectedId)?.ordinal || 1;
    $("record-kind").value=record.kind || "address"; $("record-origin").value=record.origin || "human";
    $("record-scope").value=record.scope || (["scene","address","speaker","question","relationship"].includes($("record-kind").value) ? "scene" : "episode");
    $("record-start").value=record.start ?? scene?.start ?? ordinal;
    $("record-end").value=record.end ?? scene?.end ?? ordinal;
    for (const key of ["key","value","source"]) $(`record-${key}`).value=record[key] || "";
    for (const key of ["speaker","addressee"]) $(`record-${key}`).value=record[key] === "unknown" ? "" : record[key] || "";
    for (const key of ["aliases","forms"]) $(`record-${key}`).value=(record[key] || []).join("\n");
    $("record-evidence").value=(record.evidence_ids || []).map(id=>app.byId.get(id)?.ordinal).join(", ");
    syncContextFields();
  }
  updateContextControls();
  $(inherit ? "inherit-project" : record.id ? "record-value" : "record-kind").focus({preventScroll:true});
  $("context-form").scrollIntoView({block:"nearest"});
}

function sourceVersion() {
  return app.entries.map(e=>`${e.source_revision}.${e.timing_revision}`).join(",");
}

function closeContextEdit() {
  app.contextEdit=null; $("context-form").hidden=true; $("context-form").reset();
  renderContext();
}

function projectMutation(kind,operationName,payload) {
  if (!app.context || app.context.revision !== app.revision) return;
  const change={project_id:app.projectId,actor:"GUI",expected_project_revision:app.revision,...payload};
  if (kind === "context") return library.preview({action:"context",change},kind);
  return mutation(kind,"/api/v1/operations",operationName,change);
}

async function saveContext(event) {
  event.preventDefault();
  const edit=app.contextEdit;
  if (!edit || edit.revision !== app.context.context_revision || edit.source !== sourceVersion()) return;
  if (edit.inherit) return projectMutation("context","context.edit",{inherit_from:$("inherit-project").value});
  const record=edit.id ? {id:edit.id} : {};
  for (const key of ["kind","scope","origin","key","value","source","speaker","addressee"]) {
    const value=$(`record-${key}`).value.trim();
    if (value) record[key]=value;
  }
  for (const key of ["aliases","forms"]) {
    const values=$(`record-${key}`).value.split("\n").map(value=>value.trim()).filter(Boolean);
    if (values.length) record[key]=values;
  }
  const evidence=$("record-evidence").value.trim();
  if (evidence) {
    const numbers=new Set(evidence.split(/[,\s]+/).map(Number));
    record.evidence_ids=app.entries.filter(entry=>numbers.has(entry.ordinal)).map(entry=>entry.entry_id);
    if (numbers.size !== record.evidence_ids.length || numbers.size > 64) {
      notify("Bizonyítékként legfeljebb 64 létező sorszámot adj meg.","error"); return;
    }
  }
  if (record.scope === "scene") {
    record.start=$("record-start").valueAsNumber; record.end=$("record-end").valueAsNumber;
    if (record.start > record.end) { notify("A záró sorszám nem lehet kisebb a kezdőnél.","error"); return; }
  }
  return projectMutation("context","context.edit",{record});
}

function decideProposal(proposal,decision) {
  if (!app.context.proposals.includes(proposal)) return;
  const args={proposal_id:proposal.proposal_id,decision};
  if (decision === "accept") {
    if (proposal.state !== "pending") return;
    if (proposal.entries.some(change=>{const draft=app.drafts.get(change.entry_id); return draft && isDirty(draft);})) {
      notify("Az érintett sorokhoz mentetlen javítás tartozik. Elfogadás előtt mentsd vagy vesd el.","error"); return;
    }
    const protectedEntries=proposal.entries.filter(change=>change.protected);
    if (protectedEntries.length) {
      const numbers=protectedEntries.map(change=>`#${change.ordinal}`).join(", ");
      if (!confirm(`Védett kézi fordítás cseréje (${numbers}). A védelem megmarad. Biztosan elfogadod a teljes javaslatot?`)) return;
      args.confirm_protected=true;
    }
  }
  return projectMutation("decide","proposal.decide",args);
}

async function controlJob(action) {
  await mutation("control","/api/v1/operations","job.control",{project_id:app.projectId,action},{action});
}

async function migrateWorkspace(version) {
  if (app.busy) return; setBusy(true);
  try {
    await operation("workspace.migrate",{expected_version:version});
    $("global-message").hidden=true; await loadProjects();
    if (app.projects.length) await selectProject(app.projects[0].project_id);
    notify("A munkatér frissítve. A korábbi adatbázis mentése a munkatérben megmaradt.");
  } catch(error) { showError(error); }
  finally { setBusy(false); }
}

async function start() {
  try {
    const ticket=new URLSearchParams(location.hash.slice(1)).get("ticket");
    if (location.hash) history.replaceState(null,"",location.pathname);
    if (ticket) { const session=await request("/ui/session",{ticket}); if(!session.ok) throw new ToolError(session.error); }
    const config=await request("/ui/config"); if(!config.ok) throw new ToolError(config.error); app.config=config.data;
    $("workspace-name").textContent=app.config.workspace.split(/[\\/]/).filter(Boolean).at(-1);
    $("workspace-path").textContent=app.config.workspace; $("workspace-path").title=app.config.workspace;
    $("upload-limit").textContent=`SRT-fájl · legfeljebb ${Math.floor(app.config.max_upload_bytes/1024)} KiB`;
    const saved=JSON.parse(sessionStorage.getItem(pendingKey()) || "null");
    app.pending=restorePending(saved?.upload ? await largeRequest(saved.upload,"get") : saved);
    if (saved?.upload && !app.pending) throw new Error(`A felvétel kérése nem tölthető be. Ellenőrizd a nyugtát ezzel az azonosítóval · ${saved.upload}`);
    try { app.draftExports=new Map(JSON.parse(sessionStorage.getItem(draftExportsKey()) || "[]")); } catch { app.draftExports=new Map(); }
    persistPending();
    setBusy(false);
    const doctor=await operation("doctor");
    if (doctor.latest_schema_version < 5) {
      notify("A régebbi helyi kiszolgáló fut. A mentések befejezése után állítsd le, majd indítsd újra a Feliratműhelyt.","warning");
      return;
    }
    if (doctor.migration_required) {
      notify(`Munkatér frissítése szükséges (${doctor.schema_version} → ${doctor.latest_schema_version}). Előtte automatikusan adatbázismentés készül.`,"warning",{label:"Munkatér frissítése",run:()=>migrateWorkspace(doctor.schema_version)});
      return;
    }
    await loadProjects();
    let savedProject=null; try { savedProject=sessionStorage.getItem(`subtitle-assistant.project:${app.config.workspace}`); } catch {}
    const project=app.projects.find(p=>p.project_id === savedProject) || app.projects[0];
    if (project) await selectProject(project.project_id);
  } catch(error) {
    showError(error); connection(false,"Kapcsolódás szükséges");
    $("workspace-name").textContent="Nincs megnyitott munkatér";
    $("workspace-path").textContent="Indítsd el újra a Start-SubtitleAssistant indítóval.";
  }
}

for (const button of document.querySelectorAll("[data-panel]")) button.addEventListener("click",()=>{
  openPanel(app.contextPanel === button.dataset.panel ? null : button.dataset.panel);
});
$("context-close").addEventListener("click",()=>openPanel(null));
$("context-filter").addEventListener("change",()=>openPanel("records"));
$("context-new").addEventListener("click",()=>editContext({kind:app.contextPanel === "scenes" ? "scene"
  : app.contextPanel === "questions" ? "question" : $("context-filter").value || "address"}));
$("context-inherit").addEventListener("click",()=>editContext({},true));
$("context-form").addEventListener("submit",saveContext);
$("context-form").addEventListener("input",()=>{ if (app.contextEdit) app.contextEdit.dirty=true; });
$("context-cancel").addEventListener("click",closeContextEdit);
$("context-reload").addEventListener("click",()=>{
  const current=app.context.records.find(record=>record.id === app.contextEdit.id);
  if (current) editContext(current); else closeContextEdit();
});
$("context-delete").addEventListener("click",()=>{
  const edit=app.contextEdit;
  if (edit?.id && edit.revision === app.context.context_revision && confirm("Törlöd ezt az adatot a kontextusból? Az érintett fordításokat újra ellenőrizni kell.")) {
    projectMutation("context","context.edit",{delete_id:edit.id});
  }
});
for (const key of ["kind","scope"]) $(`record-${key}`).addEventListener("change",syncContextFields);
$("edit-source").addEventListener("click",()=>focusEditor("source-editor"));
$("edit-target").addEventListener("click",()=>focusEditor("target-editor"));
$("show-scene").addEventListener("click",()=>{
  const scene=currentScene();
  if (scene) showImpact(rangeOf(scene),scene.key || `Jelenetjavaslat · #${scene.start}–${scene.end}`,app.byId.get(app.selectedId).ordinal);
  else openPanel("scenes");
});
$("target-one").addEventListener("click",()=>showImpact([app.byId.get(app.selectedId).ordinal],"Kijelölt sor"));
$("impact-clear").addEventListener("click",()=>{
  $("filter").value="all"; $("search").value=""; selectEntry(app.selectedId,true);
});
$("impact-prepare").addEventListener("click",()=>{
  const ids=app.entries.filter(matches).map(entry=>entry.entry_id);
  if ($("filter").value === "affected" && ids.length && !$("impact-prepare").disabled) {
    projectMutation("prepare","batch.prepare",{entry_ids:ids,max_chars:50000});
  }
});
$("help-open").addEventListener("click",()=>$("help-dialog").showModal());
for (const button of document.querySelectorAll("[data-close]")) button.addEventListener("click",()=>$(button.dataset.close).close());
$("sidebar-toggle").addEventListener("click",()=>{const open=document.body.classList.toggle("sidebar-open"); $("sidebar-toggle").setAttribute("aria-expanded",String(open));});
$("sidebar-close").addEventListener("click",()=>$("sidebar-toggle").click());
$("refresh-projects").addEventListener("click",()=>loadProjects().catch(showError));
$("export-source").addEventListener("click",()=>exportProject("source"));
$("export-target").addEventListener("click",()=>exportProject("target"));
$("review-pending").addEventListener("click",showReviewEntries);
$("retry-validation").addEventListener("click",()=>ensureTargetValidation(true));
function filterRows() {
  const current=app.byId.get(app.selectedId);
  if (current && !matches(current)) {
    const first=app.entries.find(matches);
    if (first) { selectEntry(first.entry_id); $("cue-list").scrollTop=0; return; }
  }
  renderRows();
}
$("search").addEventListener("input",filterRows); $("filter").addEventListener("change",filterRows);
$("previous-entry").addEventListener("click",()=>moveEntry(-1,true)); $("next-entry").addEventListener("click",()=>moveEntry(1,true));
for (const [id,key] of [["source-editor","source_text"],["target-editor","target_text"],["start-time","start"],["end-time","end"]]) $(id).addEventListener("input",event=>editField(key,event.target.value));
$("protect-target").addEventListener("change",event=>editField("protected",event.target.checked));
$("review-target").addEventListener("change",event=>editField("reviewed",event.target.checked));
$("save-edit").addEventListener("click",saveEdit);
$("discard-edit").addEventListener("click",()=>{const entry=app.byId.get(app.selectedId); if(entry) {app.drafts.set(entry.entry_id,newDraft(entry,app.revision));renderEditor();renderRows();}});
$("conflict-load").addEventListener("click",()=>{const draft=selectedDraft(); if(draft?.conflict) {app.drafts.set(draft.entryId,newDraft(draft.conflict.entry,draft.conflict.revision));renderEditor();renderRows();}});
$("conflict-keep").addEventListener("click",()=>{const draft=selectedDraft();if(draft) {app.drafts.set(draft.entryId,rebaseDraft(draft));renderEditor();renderRows();}});
$("history-open").addEventListener("click",openHistory);
$("job-pause").addEventListener("click",()=>controlJob("pause")); $("job-resume").addEventListener("click",()=>controlJob("resume")); $("job-cancel").addEventListener("click",()=>controlJob("cancel"));
$("pending-receipt").addEventListener("click",()=>checkReceipt());
$("pending-retry").addEventListener("click",()=>checkReceipt(true));
$("stop-server").addEventListener("click",async()=>{
  if (video.dirty() || library.hasCorrections() || app.contextEdit?.dirty || [...app.drafts.values()].some(isDirty)) { notify("Előbb mentsd vagy vesd el a mentetlen javításokat.","warning");return; }
  if (app.pending || app.busy) { notify("Előbb ellenőrizd a folyamatban lévő mentést.","warning");return; }
  try { const result=await request("/api/v1/shutdown",{}); if(!result.ok) throw new ToolError(result.error); app.stopped=true;connection(false,"Bezárva");notify("A helyi szolgáltatás leállt. A projekt megmaradt; az indítóval újra megnyitható."); }
  catch(error) {showError(error);}
});
$("cue-list").addEventListener("keydown",event=>{if(["ArrowDown","ArrowUp"].includes(event.key)) {event.preventDefault();moveEntry(event.key === "ArrowDown" ? 1 : -1,true);}});
document.addEventListener("keydown",event=>{
  if (document.querySelector("dialog[open]")) return;
  if ($("video-panel").contains(event.target)) return;
  if ($("context-form").contains(event.target)) {
    if (event.ctrlKey && event.key === "Enter") { event.preventDefault(); $("context-form").requestSubmit(); }
    return;
  }
  if (event.ctrlKey && event.key === "Enter") {event.preventDefault();saveEdit();}
  if (event.ctrlKey && event.key.toLowerCase() === "k") {event.preventDefault();$("search").focus();}
  if (event.altKey && ["ArrowUp","ArrowDown"].includes(event.key)) {event.preventDefault();moveEntry(event.key === "ArrowDown" ? 1 : -1,true);}
});
window.addEventListener("beforeunload",event=>{if(app.pending || video.dirty() || library.hasCorrections() || app.contextEdit?.dirty || [...app.drafts.values()].some(isDirty)) {event.preventDefault();event.returnValue="";}});
setInterval(()=>{if(app.projectId && !app.stopped) refreshProject().catch(error=>{if(error.code !== "transport_unknown") showError(error);});},1500);
await start();
