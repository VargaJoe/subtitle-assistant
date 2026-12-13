// The server owns review scope, impact previews, readiness and file integrity.
// Keep correction drafts and view state separate from the single-cue editor.
const $=id=>document.getElementById(id);
const phases={idle:"Várakozás",context:"Kontextuselemzés",translation:"Fordítás",validation:"Ellenőrzés",proofreading:"Független lektorálás",
  export:"Célfájlok",package:"Csomagolás",finished:"Elkészült",blocked:"Beavatkozás szükséges"};
const levels={blocking:"Blokkoló hiba",advisory:"Észrevétel",video:"Videós minta"};
const reasons={translation_incomplete:"Hiányos fordítás",missing_translation:"Hiányzó fordítás",
  proofread_required:"Független lektorálásra vár",independent_reviewer_required:"Másik lektor szükséges",
  stale_translation:"Elavult fordítás",review_required:"Ellenőrzés szükséges",formatting_review:"Ellenőrizd a formázást",
  source_integrity_error:"Sérült eredeti",file_missing:"Hiányzó célfájl",file_stale:"Elavult célfájl",
  file_changed:"A célfájl megváltozott",receipt_mismatch:"Eltérő nyugta",quality_blocked:"Blokkoló hiba",
  project_integrity_error:"Eltérő projektadatok",invalid_translation:"Érvénytelen fordítás",
  output_changed:"Megváltozott a célfájl",export_output_changed:"A fájl eltér a korábbi exporttól",
  blocking:"Blokkoló hibákat kell javítani",queue_paused:"A fordítási sor szünetel",queue_blocked:"A sor beavatkozásra vár",
  selection_changed:"A kijelölés megváltozott. Ellenőrizd a sort új futás indítása előtt.",
  job_pause_requested:"A felirat munkájának szüneteltetését kértük. Az agent még nem igazolta vissza.",
  job_paused:"A felirat munkája szünetel. A szerkesztőben folytathatod.",job_failed:"A felirat feldolgozása sikertelen.",
  job_cancelled:"A beküldést leállították.",proposal_pending:"A feliratnál függő javaslatot kell ellenőrizni.",
  batch_required:"Az agent a mentett kontextus alapján új csomagot kérhet."};
const reviews={unchecked:"Ellenőrizetlen",human_reviewed:"Kézzel átnézve",agent_reviewed:"Agent által átnézve",
  needs_review:"Ellenőrizendő",missing:"Hiányzó fordítás"};
const ruleKinds={name:"Névhasználat",nickname:"Becenév",rank:"Rang",term:"Kifejezés",phrase:"Visszatérő mondat",address:"Megszólítás"};
const noteTypes={speaker:"Beszélő",unknown_speaker:"Ismeretlen beszélő",relationship:"Kapcsolat",
  misheard:"Bizonytalan hallás",scene_claim:"Jelenetleírás",other:"Egyéb"};
const reason=code=>reasons[code] || code || "";
const ids=items=>items.map(item=>item.project_id);
const lines=value=>value.split("\n").map(line=>line.trim()).filter(Boolean);

export function deliveryUrl(requestId,kind) {
  if (!["zip","report","manifest","file"].includes(kind) || typeof requestId !== "string" ||
      !/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(requestId)) return null;
  return `/ui/delivery/${requestId}/${kind}`;
}

export function correctionRequest(drafts,actor) {
  const first=drafts[0]?.item;
  if (!first || !actor.trim()) throw new Error("Adj meg szerzőt és legalább egy javítást.");
  if (drafts.some(({item})=>item.project_id !== first.project_id || item.revision !== first.revision)) {
    throw new Error("A javítások nem ugyanahhoz a feliratváltozathoz tartoznak. Ellenőrizd őket újra.");
  }
  return {action:"corrections",project_id:first.project_id,expected_project_revision:first.revision,actor:actor.trim(),
    corrections:drafts.map(({item,correction_id,after,reason})=>{
      if (!item.target_text || !after.trim() || after === item.target_text || !reason.trim()) {
        throw new Error(`#${item.ordinal} · Adj meg eltérő fordítást és indoklást.`);
      }
      return {entry_id:item.entry_id,correction_id,before:item.target_text,after,reason:reason.trim(),review_state:"unchecked"};
    })};
}

export function createSeason({app,operation,mutation,notify,showError,selectProject,refreshProject,
  loadProjects,action,node,stateLabels,isDirty,inspectEntry,download,formatTimestamp,field,columns,
  ancestors,path,related,project,openQueue,queueLabels,report,current,locked}) {
  const dialog=$("season-dialog"), body=$("season-body"), scope=$("season-scope");
  const confirm=$("review-dialog"), drafts=new Map();
  let view="delivery", selection=[], ticket=0, countsTicket=0, previewTicket=0, lastProject, author="GUI";
  let query="", searchField="both", code="", severity="", resolved=false;
  const thresholds={cps:20,high_cps:30,line_length:42,lines:2};
  const note=value=>node("p",value,"library-note");
  const card=()=>node("article","","review-card");
  const bar=(...buttons)=>{const tools=node("div","","context-tools");tools.append(...buttons);return tools;};
  const message=value=>{$("season-message").textContent=value;};
  const option=(label,id,initial,choices)=>field(label,id,initial,{choices,required:false});
  const valid=token=>dialog.open && token === ticket;
  const write=payload=>mutation("season","/api/v1/operations","review.edit",payload);
  const hasCorrections=()=>drafts.size > 0;
  const isEditing=id=>drafts.has(id) || app.drafts.has(id) && isDirty(app.drafts.get(id));
  const pendingFor=projectIds=>[...app.drafts.values()].some(d=>isDirty(d) && projectIds.some(id=>d.entryId.startsWith(id+":")))
    || [...drafts.values()].some(({item})=>projectIds.includes(item.project_id));

  let readyFiles;
  function showCounts() {
    if (!readyFiles) return;
    for (const element of document.querySelectorAll("[data-files]")) {
      const items=related({id:element.dataset.files});
      element.textContent=`${items.filter(p=>readyFiles.has(p.project_id)).length} / ${items.length} fájl`;
    }
  }
  async function counts() {
    // One cheap read for all visible branches, independent of the depth of the tree.
    const {ordered}=current(), token=++countsTicket;
    if (!ordered.length) {
      readyFiles=null; $("season-summary").textContent="Futás és letöltések"; return;
    }
    try {
      const status=await operation("delivery.status",{project_ids:ids(ordered),progress_only:true});
      if (token !== countsTicket) return;
      readyFiles=new Set(ids(status.items.filter(item=>item.file_ready)));
      showCounts();
      $("season-summary").textContent=`Futás és letöltések · ${readyFiles.size} / ${ordered.length} fájl`;
    } catch {
      if (token === countsTicket) $("season-summary").textContent="Letöltési állapot nem érhető el";
    }
  }

  function remember(projectIds) {
    selection=projectIds;
    scope.replaceChildren();
    view="delivery";
  }
  function scopeInfo() {
    const {groups,data}=current(), group=groups.find(g=>g.id === scope.value);
    const chosen=group ? ids(related(group)) : scope.value === "selection" ? selection :
      scope.value === "queue" ? data.queue.project_ids : [scope.value];
    return {project_ids:chosen,filter:group ? {node_id:group.id} : {project_id:scope.value}};
  }
  function populateScope(preferred) {
    const {groups,ordered,data}=current();
    const options=[];
    if (selection.length && selection.every(id=>ordered.some(p=>p.project_id === id))) {
      options.push(["selection",`Legutóbbi felvétel · ${selection.length} felirat`]);
    }
    if (data.queue.project_ids.length) options.push(["queue",`Fordítási sor · ${data.queue.project_ids.length} felirat`]);
    for (const group of groups) if (related(group).length) options.push([group.id,path(group.id)]);
    for (const p of ordered) options.push([p.project_id,[path(p.node_id),p.name,p.source_language+" → "+p.target_language].filter(Boolean).join(" / ")]);
    scope.replaceChildren(...options.map(([id,label])=>new Option(label,id)));
    if (options.some(([id])=>id === preferred)) scope.value=preferred;
  }
  function open(id) {
    if (locked()) return;
    const preferred=id || (lastProject === app.projectId && scope.value) || (selection.includes(app.projectId) ? "selection" : app.projectId);
    populateScope(preferred);
    if (id) view="delivery";
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop=0;
    show(view);
  }
  async function jump(id,entryId) {
    dialog.close();
    try {
      await selectProject(id);
      lastProject=app.projectId;
      if (entryId && app.projectId === id) {
        if (!app.byId.has(entryId)) await refreshProject(true);
        const entry=app.byId.get(entryId);
        if (entry) inspectEntry(entry);
        else notify("A jelzés közben megváltozott. Frissítsd az ellenőrzési listát.","warning");
      }
    } catch (error) { showError(error); }
  }
  function show(next) {
    view=next;
    const token=++ticket;
    $("season-error").hidden=true;
    message("");
    $("correction-count").textContent=drafts.size || "";
    body.replaceChildren();
    for (const button of dialog.querySelectorAll("[data-view]")) button.setAttribute("aria-expanded",String(button.dataset.view === view));
    if (next === "corrections") return corrections();
    if (!scope.value) return message("Nincs aktív felirat.");
    if (next === "delivery") return delivery(token);
    if (["selection","queue"].includes(scope.value)) {
      // Search and findings must always be scoped by an actual active node or project.
      const projects=scopeInfo().project_ids.map(project), chain=ancestors(projects[0].node_id);
      const common=chain.reverse().find(group=>projects.every(p=>ancestors(p.node_id).includes(group)));
      scope.value=common?.id || projects[0].project_id;
      message("A kereséshez és az ellenőrzéshez a fenti csoportot vagy feliratot használjuk.");
    }
    listing();
  }

  function workflow(run) {
    const section=node("section","","queue-progress");
    section.dataset.run=JSON.stringify([run.run_id,run.state,run.phase,run.ticket,run.batch_id,run.export_project_id,
      run.proofread,run.proofread_completed,run.proofread_index]);
    const {queue,job}=run;
    const currentProject=project(run.proofread_project_id || run.current_project_id || queue?.current_project_id);
    const waiting=!job?.agent_label || job.freshness === "unknown";
    const activity=job?.freshness === "stale" ? "Elavult életjel" : waiting ? "Külső agentre vár" : job.agent_label;
    section.append(node("strong",run.run_id
      ? `Teljes futás · ${run.state === "stopped" ? "Leállítva" : queueLabels[run.state] || run.state} · ${phases[run.phase] || run.phase}`
      : "Nincs aktív teljes futás"));
    if (currentProject) section.append(note("Aktuális felirat · "+currentProject.name));
    if (run.run_id) section.append(note(`${run.completed} / ${run.project_ids.length} fordítás kész · ${run.run_id}`));
    if (run.proofread && run.proofread_completed != null)
      section.append(note(`Független lektorálás · ${run.proofread_completed} / ${run.project_ids.length} felirat kész`));
    if (job) {
      const last=job.last_seen ? new Date(job.last_seen*1000).toLocaleString("hu-HU") : "Még nincs életjel";
      section.append(note(`${activity} · ${stateLabels[job.state] || job.state} · ${last}`),
        note(`${job.completed_entries} / ${job.total_entries} jelzés kész · ${job.total_entries-job.completed_entries} ellenőrizendő`));
    }
    if (run.reason) section.append(note(reason(run.reason)));
    if (run.export_project_id) section.append(note("Exportálásra vár · "+(project(run.export_project_id)?.name || run.export_project_id)));
    return section;
  }

  async function publish(state,kind,id) {
    if (locked()) return;
    const project_ids=id ? [id] : state.project_ids;
    if (pendingFor(project_ids)) return report(new Error("Letöltés előtt mentsd vagy vesd el a kijelölt feliratok mentetlen javításait."));
    const token=ticket;
    try {
      // A file has a different snapshot from a multi-file package.
      const target=id ? await operation("delivery.status",{project_ids}) : state;
      if (!valid(token) || locked()) return;
      if (id && target.items[0].revision !== state.items.find(p=>p.project_id === id).revision) {
        throw new Error("A felirat közben megváltozott. Frissítsd a kijelölést.");
      }
      await mutation("season","/api/v1/operations","delivery.publish",{project_ids,snapshot:target.snapshot,kind});
    } catch (error) { report(error); }
  }

  function fileLink(label,id,kind) {
    const link=node("a",label,"button compact");
    const url=deliveryUrl(id,kind);
    if (url) { link.href=url; link.download=""; }
    return link;
  }

  async function delivery(token) {
    const {project_ids}=scopeInfo();
    message("A kijelölt feliratok és fájlok ellenőrzése…");
    try {
      const [run,state]=await Promise.all([operation("workflow.status"),operation("delivery.status",{project_ids})]);
      if (!valid(token)) return;
      message("");
      const progress=workflow(run);
      progress.id="season-activity";
      const queue=run.queue || current().data.queue;
      const tools=bar(action("Fordítási sor kezelése",()=>{dialog.close();openQueue();}),action("Frissítés",()=>show("delivery")));
      if (!run.run_id || ["completed","stopped","idle"].includes(run.state)) {
        const adopt=!["completed","idle"].includes(queue.state);
        const label=node("label","","queue-choice"), check=node("input","");
        check.type="checkbox"; check.id="require-proofread";
        label.append(check," Független lektorálás a letöltés előtt");
        tools.prepend(label);
        tools.prepend(action(adopt ? "Futás indítása a meglévő sorral" : "Futás indítása a kijelöléssel",()=>{
          const args=adopt ? {} : {project_ids};
          if (check.checked) args.proofread=true;
          if (!locked()) mutation("season","/api/v1/operations","workflow.start",args);
        },true));
      }
      if (run.run_id && !run.proofread && run.state !== "stopped" &&
          JSON.stringify(run.project_ids) === JSON.stringify(project_ids)) {
        const start=action("Független lektorálás kérése",()=>{
          if (!locked()) mutation("season","/api/v1/operations","proofread.start",{run_id:run.run_id});
        });
        start.id="start-proofread";
        tools.append(start,note("A kijelölt futás letöltései a lektorálás befejezéséig szünetelnek. Külön külső agent szükséges."));
      }
      const item=project(run.current_project_id);
      if (item) tools.append(action("Aktuális felirat",()=>jump(item.project_id)));
      if (run.state === "running" && (run.phase === "context" || run.batch_id)) {
        tools.append(action("Munkaszakaszok",()=>packet(run,1)));
      }
      if (run.export_project_id) tools.append(action("Exportálásra váró felirat",()=>{
        scope.value=run.export_project_id; show("delivery");
      }));
      body.append(progress,note("A futást külső agent végzi. Az egyedi munka szünetét a felirat szerkesztőjében kérheted."),tools);
      renderDownloads(state);
    } catch (error) { if (valid(token)) { message("");report(error); } }
  }

  async function packet(run,part) {
    const token=++ticket;
    message("A munkaszakasz betöltése…");
    try {
      const request={run_id:run.run_id,ticket:run.ticket,part};
      if (run.batch_id) request.batch_id=run.batch_id;
      const page=await operation("workflow.packet",request);
      if (!valid(token)) return;
      message("");
      const buttons=bar(action("Vissza a futáshoz",()=>show("delivery")));
      if (part > 1) buttons.append(action("Előző szakasz",()=>packet(run,part-1)));
      if (part < page.parts) buttons.append(action("Következő szakasz",()=>packet(run,part+1)));
      body.replaceChildren(buttons,node("h2",`${page.name} · ${part}. szakasz / ${page.parts}`),
        note(page.batch_id ? "Csomag · "+page.batch_id : "Kontextuselemzés · a fordítási csomag még nem készült el."));
      const rules=node("details","");
      rules.append(node("summary",`${page.records.length} kontextusadat`));
      for (const r of page.records) rules.append(node("strong",r.key),paragraph(r.value));
      body.append(rules);
      for (const group of ["before","units","after"]) {
        for (const unit of page[group]) {
          const row=card(), draft=unit.draft;
          row.append(node("strong",group === "units" ? "Fordítási egység" : "Szomszédos párbeszéd · csak olvasható"),
            note(unit.unit_id));
          if (draft) row.append(node("strong",{new:"Nincs mentett vázlat",reusable:"A vázlat átvehető",
            changed:"A vázlat alapja megváltozott · újra ellenőrizendő"}[draft.state]));
          for (const entry of unit.source_entries) {
            const access=entry.protected ? "Védett kézi fordítás" : unit.writable_entry_ids.includes(entry.entry_id) ? "Írható" : "Csak olvasható";
            row.append(note(`${access} · ${formatTimestamp(entry.start_ms)} · ${entry.entry_id}`),
              comparison(entry.source_text,entry.target_text),action("Ugrás · #"+entry.ordinal,()=>jump(page.project_id,entry.entry_id)));
          }
          for (const target of draft?.targets || []) row.append(note("Vázlat · "+target.entry_id),paragraph(target.text));
          if (draft?.previous) {
            const previous=node("details","");
            previous.append(node("summary","Korábbi egység, kontextus és írási jogosultság"),
              node("pre",JSON.stringify(draft.previous,null,2)));
            row.append(previous);
          }
          body.append(row);
        }
      }
      dialog.scrollTop=0;
    } catch (error) { if (valid(token)) {message("");report(error);} }
  }

  async function proofChanges(p,cursor=null) {
    const token=++ticket;
    message("A lektori javítások betöltése…");
    try {
      const request={project_id:p.project_id,limit:30};
      if (cursor) request.cursor=cursor;
      const result=await operation("proofread.changes",request);
      if (!valid(token)) return;
      const tools=bar(action("Vissza a futáshoz",()=>show("delivery")));
      if (cursor) tools.append(action("Előző oldal",()=>proofChanges(p,String(Math.max(0,Number(cursor)-30)))));
      if (result.next_cursor) tools.append(action("Következő oldal",()=>proofChanges(p,result.next_cursor)));
      body.replaceChildren(tools,node("h2",`${p.name} · ${result.total} lektori javítás`));
      for (const edit of result.items) {
        const row=card();
        row.append(node("strong",`${edit.ordinal}. jelzés · ${formatTimestamp(edit.start_ms)} · ${edit.actor}`),
          note(`${edit.reason} · ${edit.reviewed_revision}. változat`),paragraph(edit.source_text),
          comparison(edit.before_text,edit.after_text,"Lektorálás előtt","Lektorálás után"),
          action("Ugrás a jelzésre",()=>jump(edit.project_id,edit.entry_id)));
        body.append(row);
      }
      message(result.total ? "" : "A változat megváltozott. Frissítsd a futást.");
      dialog.scrollTop=0;
    } catch (error) { if (valid(token)) { message("");report(error); } }
  }

  function renderDownloads(state) {
    const section=node("section","","library-section");
    section.id="season-downloads";
    section.dataset.snapshot=snapshotKey(state);
    section.append(node("h2","Ellenőrzött letöltések"),
      note(`${state.translated} / ${state.total} fordítás kész · ${state.ready} exportálható · ${state.files} aktuális célfájl · ${state.zip_ready ? "A ZIP aktuális" : "Nincs aktuális ZIP"}`));
    const zip=action(state.zip_ready ? "ZIP letöltése" : "ZIP készítése és letöltése",()=>publish(state,"zip"),true);
    zip.id="deliver-zip"; zip.disabled=state.ready !== state.total;
    const tools=bar(zip);
    if (state.zip_ready) tools.append(fileLink("Összefoglaló",state.zip_request_id,"report"),fileLink("Jegyzék (JSON)",state.zip_request_id,"manifest"));
    section.append(tools);
    for (const [index,p] of state.items.entries()) {
      const record=node("div","","library-record"), info=node("div",""), button=action("SRT letöltése",()=>publish(state,"file",p.project_id));
      button.disabled=!p.target_ready;
      info.append(node("strong",`${index+1}. ${p.name} · ${p.revision}. változat`),
        note([p.translated ? "Fordítás kész" : "Fordítás folyamatban",p.file_ready ? "Aktuális célfájl" : p.target_ready ? "Exportálható" : "Ellenőrizendő",
          reason(p.reason)].filter(Boolean).join(" · ")));
      const proof=p.proofreading;
      if (proof) info.append(note(proof.complete
        ? `Lektorálva · ${proof.entries} jelzés · ${proof.changes} javítás · 30 karakter/mp felett ${proof.before.high_cps} → ${proof.after.high_cps}`
        : `Lektorált szakaszok száma · ${proof.reviewed_parts.length}`));
      for (const key of ["variant","sha256"]) if (p[key]) info.append(node("small",p[key]));
      const actions=bar(button,action("Megnyitás",()=>jump(p.project_id)));
      if (proof?.changes) actions.prepend(action("Lektori javítások",()=>proofChanges(p)));
      record.append(info,actions);
      section.append(record);
    }
    body.append(section);
  }

  function listing() {
    const search=view === "search", form=node("form",""), results=node("div","");
    if (search) {
      form.append(columns(field("Név, alias vagy kifejezés","review-query",query,{type:"search",maxLength:200}),
        option("Keresés helye","review-field",searchField,[["both","Forrás és fordítás"],["source","Forrás"],["target","Fordítás"]])));
    } else {
      form.append(columns(option("Súlyosság","review-severity",severity,[["","Összes"],...Object.entries(levels)]),
        field("Jelzéskód","review-code",code,{required:false,placeholder:"Pl. glossary_review"})));
      const settings=node("details","");
      const threshold=(label,key)=>field(label,"review-"+key,thresholds[key],{type:"number",min:1});
      settings.append(node("summary","Olvashatósági határok"),
        columns(threshold("Karakter/mp","cps"),threshold("Magas karakter/mp","high_cps")),
        columns(threshold("Karakter/sor","line_length"),threshold("Sorok száma","lines")),
        note("A sortörés új sort nyit. A látható karakterekhez a szóköz és a hangjelzés is hozzátartozik."));
      const check=node("input",""), label=node("label","","queue-choice");
      check.type="checkbox"; check.checked=resolved; check.id="review-resolved";
      label.append(check,"Rendezett észrevételek is");
      form.append(settings,label);
    }
    const submit=node("button",search ? "Keresés" : "Szűrés","button primary");
    submit.type="submit";
    form.append(submit); body.append(form,results);
    async function read(cursor=null) {
      const token=++ticket;
      $("season-error").hidden=true;
      const args={...scopeInfo().filter,limit:20};
      if (cursor) args.cursor=cursor;
      if (search) Object.assign(args,{query,field:searchField});
      else {
        Object.assign(args,{include_resolved:resolved,thresholds});
        if (code) args.code=code;
        if (severity) args.severity=severity;
      }
      results.replaceChildren(note("Betöltés…"));
      try {
        const data=await operation(search ? "review.search" : "review.report",args);
        if (!valid(token)) return;
        const summary=data.summary, heading=search ? `${data.total} találat` :
          `${data.total} találat · Összesen ${summary.blocking} blokkoló hiba, ${summary.advisory} észrevétel, ${summary.video} videós minta és ${summary.resolved} rendezett tétel`;
        results.replaceChildren(node("p",heading,"queue-progress"));
        if (!data.items.length) results.append(note("A megadott feltételekkel nincs találat."));
        for (const item of data.items) results.append(hit(item));
        const paging=bar();
        if (cursor) paging.append(action("Első oldal",()=>read()));
        if (data.next_cursor) paging.append(action("Következő oldal",()=>read(data.next_cursor)));
        results.append(paging);
        if (cursor) results.scrollIntoView({block:"start"});
      } catch (error) {
        if (valid(token)) { results.replaceChildren();report(error); }
      }
    }
    form.onsubmit=event=>{
      event.preventDefault();
      if (search) {
        query=$("review-query").value.trim();
        searchField=$("review-field").value;
      } else {
        code=$("review-code").value.trim(); severity=$("review-severity").value; resolved=$("review-resolved").checked;
        for (const key of Object.keys(thresholds)) thresholds[key]=$("review-"+key).valueAsNumber;
      }
      read();
    };
    if (!search || query) read();
    else $("review-query").focus();
  }

  function paragraph(value,highlight=false) {
    // All subtitle markup is untrusted text. Emphasise visible tag boundaries
    // without parsing HTML or creating links from subtitle data.
    const element=node("p","","review-text");
    for (const chunk of (value || "—").split(/(<[^>]*>|\[[^\]]+\]|\([^)]*\)|[♪♫*])/g)) {
      if (highlight && /^[<[(♪♫*]/.test(chunk)) element.append(node("mark",chunk));
      else element.append(chunk);
    }
    return element;
  }
  function comparison(left,right,sourceLabel="Forrás",targetLabel="Fordítás") {
    const group=(label,value)=>{
      const el=node("div","");
      el.append(node("small",label),paragraph(value,true));
      return el;
    };
    const row=columns(group(sourceLabel,left),group(targetLabel,right));
    row.classList.add("review-compare");
    return row;
  }
  function metrics(label,values) {
    if (!values) return label;
    return `${label} · ${values.lines} sor · ${values.max_length} kar. · ${values.duration_ms/1000} mp · ${values.cps} kar./mp`;
  }

  function hit(item) {
    const row=card(), p=project(item.project_id);
    const location=item.path?.join(" / ") || path(p?.node_id);
    row.append(node("strong",[location,item.name,`#${item.ordinal} · ${formatTimestamp(item.start_ms)}`].filter(Boolean).join(" · ")),
      note([item.entry_id,`${item.revision}. változat`,reviews[item.review_state] || item.review_state,item.protected ? "Védett kézi fordítás" : ""].filter(Boolean).join(" · ")));
    if (item.severity) {
      row.append(node("strong",`${levels[item.severity]} · ${item.reason}`,item.severity === "blocking" ? "form-error" : ""),
        note(item.code));
    }
    if (item.previous) row.append(note(`Előtte · ${item.previous.source_text} / ${item.previous.target_text || "—"}`));
    row.append(comparison(item.source_text,item.target_text,metrics("Forrás",item.source_metrics),metrics("Fordítás",item.target_metrics)));
    if (item.export_text && item.export_text !== item.target_text) row.append(note("Tényleges tördelés az exportban"),paragraph(item.export_text,true));
    if (item.next) row.append(note(`Utána · ${item.next.source_text} / ${item.next.target_text || "—"}`));
    if (item.evidence || item.decision) {
      const {rule,comparison:reference,description}=item.evidence || {};
      if (rule) row.append(note(`${rule.shared_from?.name || "Helyi szabály"} · ${rule.key} → ${rule.value}`));
      if (description) row.append(note(description));
      if (reference) {
        row.append(node("strong","Korábbi előfordulás · "+reference.name),
          comparison(reference.source_text,reference.target_text),
          action(`Összevetés · #${reference.ordinal}`,()=>jump(reference.project_id,reference.entry_id)));
      }
      const details=node("details","");
      details.append(node("summary",item.decision ? "Döntés és bizonyíték" : "Bizonyíték"),
        node("pre",JSON.stringify({döntés:item.decision,bizonyíték:item.evidence},null,2)));
      if (item.decision) row.append(note("Rendezve · "+item.decision.reason));
      row.append(details);
    }
    const actions=bar(action("Ugrás a jelzésre",()=>jump(item.project_id,item.entry_id)));
    const extra=node("div","");
    if (p?.node_id) actions.append(action("Közös szabály",()=>reviewForm(extra,item,"promote")));
    actions.append(action("Feljegyzés",()=>reviewForm(extra,item,"note")));
    if (item.finding_id && !item.decision && item.severity !== "blocking") {
      actions.append(action("Egyszeri elfogadás",()=>reviewForm(extra,item,"decide")));
    }
    if (item.code === "glossary_review" && item.record_id) {
      actions.append(action("Ragozott alak felvétele",()=>reviewForm(extra,item,"add_form")));
    }
    if (item.target_text) actions.append(action("Javítás felvétele",()=>{
      if (!drafts.has(item.entry_id)) {
        if (isEditing(item.entry_id)) return report(new Error("Ehhez a jelzéshez már van mentetlen szöveg a szerkesztőben."));
        drafts.set(item.entry_id,{item,after:item.target_text,reason:"",correction_id:crypto.randomUUID()});
      }
      show("corrections");
      $("correction-"+item.entry_id).focus();
    }));
    row.append(actions,extra);
    return row;
  }

  function reviewForm(extra,item,mode) {
    // Several findings can share a cue. One inline editor per result list
    // avoids duplicate input IDs and accidental submission of a different row.
    for (const active of body.querySelectorAll(".review-form")) {
      if (active.dataset.changed && !window.confirm("Elveted a megkezdett feljegyzést vagy szabályt?")) return;
      active.remove();
    }
    const form=node("form","","review-form"), p=project(item.project_id);
    form.oninput=()=>{form.dataset.changed="true";};
    const entry=(label,name,opts={})=>{
      const wrapper=field(label,"review-"+name+"-"+item.entry_id,"",opts);
      wrapper.lastElementChild.name=name;
      return wrapper;
    };
    function select(label,name,choices) {
      const wrapper=entry(label,name,{choices});
      wrapper.lastElementChild.selectedIndex=0;
      return wrapper;
    }
    if (mode === "promote") {
      const choices=ancestors(p.node_id).map(g=>[g.id,path(g.id)]);
      form.append(note(`${p.source_language} → ${p.target_language} · A szabály a választott csoport azonos nyelvpárú felirataira érvényes.`),
        columns(select("Hatókör","node_id",choices.reverse()),select("Szabály típusa","kind",Object.entries(ruleKinds))),
        columns(entry("Forrásalak","key",{maxLength:160}),entry("Célalak","value",{maxLength:4000})),
        columns(entry("Beszélő","speaker",{required:false}),entry("Címzett","addressee",{required:false})),
        columns(entry("Más nevek (soronként)","aliases",{multiline:true,required:false}),
          entry("Elfogadott alakok (soronként)","forms",{multiline:true,required:false})),
        select("Érvényesség","range",[["all","Teljes csoport"],["from","Ettől a jelzéstől"]]),
        note("Megszólításhoz adj meg beszélőt és címzettet. Kezdőpont csak teljes fordítási egység első jelzése lehet."));
    } else if (mode === "add_form") {
      const rule=item.evidence?.rule;
      form.append(note(`${rule?.key || item.record_id} · ${rule?.shared_from?.name || "Helyi szabály"}`),entry("Elfogadott ragozott alak","form"));
    } else if (mode === "note") {
      form.append(columns(select("Feljegyzés típusa","code",Object.entries(noteTypes)),
        select("Ellenőrzés","severity",[["advisory","Észrevétel"],["video","Videós minta"]])) ,entry("Bizonyíték","evidence",{multiline:true}));
    } else form.append(note("Csak ezt az észrevételt fogadod el a jelenlegi szövegre. A fordítás állapota és a szótár megmarad."));
    const submit=node("button",["note","decide"].includes(mode) ? "Mentés" : "Hatásvizsgálat","button compact primary");
    submit.type="submit";
    form.append(entry("Indoklás","reason",{multiline:true}),bar(action("Mégse",()=>extra.replaceChildren()),submit));
    extra.replaceChildren(form);
    const revision=current().data.revision;
    form.onsubmit=event=>{
      event.preventDefault();
      if (locked()) return;
      const values=Object.fromEntries(new FormData(form));
      const payload={action:mode,project_id:item.project_id,expected_project_revision:item.revision,actor:"GUI",reason:values.reason};
      if (mode === "promote") {
        const record={kind:values.kind,key:values.key,value:values.value};
        for (const key of ["aliases","forms","speaker","addressee"]) {
          if (values[key].trim()) record[key]=["aliases","forms"].includes(key) ? lines(values[key]) : values[key];
        }
        Object.assign(payload,{node_id:values.node_id,entry_id:item.entry_id,expected_revision:revision,record});
        if (values.range === "from") payload.effective_from=true;
      } else if (mode === "note") {
        Object.assign(payload,{entry_id:item.entry_id,code:values.code,evidence:values.evidence,severity:values.severity});
      } else {
        Object.assign(payload,{finding_id:item.finding_id,thresholds:{...thresholds}});
        if (mode === "add_form") payload.form=values.form;
        else payload.decision="accept_once";
      }
      if (["note","decide"].includes(mode)) write(payload);
      else preview(payload);
    };
  }

  async function compareCorrections(changes) {
    // Read a consistent set of pages, then let the user explicitly refresh
    // each changed baseline. Never overwrite the proposed text or its reason.
    const token=ticket;
    const project_id=changes[0].item.project_id;
    const pages=new Map();
    try {
      for (const {item} of changes) {
        const cursor=String(Math.floor((item.ordinal-1)/100)*100);
        if (!pages.has(cursor)) pages.set(cursor,await operation("entry.list",{project_id,cursor,limit:100}));
        if (!valid(token) || locked()) return;
      }
      const versions=new Set([...pages.values()].map(page=>page.revision));
      if (versions.size !== 1) throw new Error("Olvasás közben változott a felirat. Kérj új összehasonlítást.");
      const [revision]=versions;
      const entries=new Map([...pages.values()].flatMap(page=>page.items.map(e=>[e.entry_id,e])));
      if (changes.some(({item})=>!entries.get(item.entry_id)?.target)) {
        throw new Error("Az egyik fordítás már nem található. Ellenőrizd a feliratot a szerkesztőben.");
      }
      for (const change of changes) {
        const {item}=change;
        const entry=entries.get(item.entry_id);
        change.latest=revision === item.revision ? null : {...item,revision,source_text:entry.source_text,
          target_text:entry.target.text,protected:entry.target.protected,start_ms:entry.start_ms,end_ms:entry.end_ms};
      }
      show("corrections");
      message(changes.some(change=>change.latest)
        ? "Ellenőrizd az új változatot. A beírt javításaid változatlanok."
        : "A javításaid az aktuális változathoz tartoznak.");
    } catch (error) { if (valid(token)) report(error); }
  }

  function corrections() {
    if (!drafts.size) {
      body.append(note("A keresőben és az ellenőrzési listában a „Javítás felvétele” gombbal gyűjtheted össze a módosításokat."));
      return;
    }
    body.append(note("A mentés feliratonként történik. A védett sorokhoz javaslat készül. A többi javítást mentés után át kell nézni."),
      field("Szerző","correction-actor",author,{maxLength:100}));
    $("correction-actor").oninput=event=>{author=event.target.value;};
    const grouped=new Map();
    for (const draft of drafts.values()) {
      const id=draft.item.project_id;
      if (!grouped.has(id)) grouped.set(id,[]);
      grouped.get(id).push(draft);
    }
    for (const changes of grouped.values()) {
      const form=node("form","");
      form.append(bar(node("h2",changes[0].item.name),action("Aktuális változat összehasonlítása",()=>compareCorrections(changes))));
      for (const draft of changes) {
        const {item}=draft, row=card();
        row.append(node("strong",`#${item.ordinal} · ${formatTimestamp(item.start_ms)} · ${item.revision}. változat`),
          note(draft.correction_id+(item.protected ? " · Védett fordítás" : "")),comparison(item.source_text,item.target_text));
        if (draft.latest) {
          const next=draft.latest;
          row.append(node("strong",`Aktuális · ${next.revision}. változat · ${formatTimestamp(next.start_ms)} – ${formatTimestamp(next.end_ms)}`),
            note(next.protected ? "Védett kézi fordítás" : "Szerkeszthető fordítás"),comparison(next.source_text,next.target_text),
            action("Javítás megtartása az új változathoz",()=>{
              draft.item=next;draft.latest=null;show("corrections");
            }));
        }
        row.append(field("Új fordítás","correction-"+item.entry_id,draft.after,{multiline:true,rows:2}),
          field("Indoklás","reason-"+item.entry_id,draft.reason),
          action("Javítás elvetése",()=>{drafts.delete(item.entry_id);show("corrections");}));
        row.querySelector("textarea").oninput=event=>{draft.after=event.target.value;};
        row.querySelector("input").oninput=event=>{draft.reason=event.target.value;};
        form.append(row);
      }
      const submit=node("button",`${changes.length} javítás ellenőrzése`,"button primary");submit.type="submit";
      submit.disabled=changes.some(change=>change.latest);
      form.append(submit);
      form.onsubmit=event=>{
        event.preventDefault();
        if (locked()) return;
        if (changes.some(({item})=>app.drafts.has(item.entry_id) && isDirty(app.drafts.get(item.entry_id)))) {
          return report(new Error("A kijelölt sorokhoz mentetlen kézi szerkesztés tartozik. Előbb mentsd vagy vesd el a szerkesztőben."));
        }
        try { preview(correctionRequest(changes,author)); }
        catch (error) { report(error); }
      };
      body.append(form);
    }
  }

  async function preview(payload,kind="season") {
    const index=++previewTicket;
    const sheet=$("review-body"), commit=$("review-commit");
    $("review-error").hidden=true;
    commit.disabled=true;
    commit.onclick=null;
    sheet.replaceChildren(note("Az érintett feliratok ellenőrzése…"));
    confirm.showModal();
    try {
      const impact=await operation("review.impact",payload);
      if (!confirm.open || index !== previewTicket) return;
      sheet.replaceChildren(note(impact.projects.length
        ? `${impact.projects.length} érintett felirat. Az elavuló csomagokat és letöltéseket újra kell ellenőrizni.`
        : "A módosítás egyetlen felirat szövegét vagy kontextusát sem érinti."));
      for (const p of impact.projects) {
        const row=card(), details=node("details","");
        const revision=p.next_revision === p.revision ? `${p.revision}. változat` : `${p.revision}. → ${p.next_revision}. változat`;
        row.append(node("strong",[p.name,revision,p.moved ? "Módosul a besorolás" : ""].filter(Boolean).join(" · ")),
          note(`${p.ordinals.length} jelzés · ${p.unit_ids.length} egység · ${p.protected_ids.length} védett sor · ${p.batch_ids.length} csomag · ${p.downloads.length} letöltés`));
        details.append(node("summary","Érintett azonosítók"));
        for (const [label,values] of [["Jelzések",p.ordinals.map(n=>"#"+n)],["Egységek",p.unit_ids],["Védett sorok",p.protected_ids],
          ["Aktív csomagok",p.batch_ids],["Letöltések",p.downloads]]) {
          if (values.length) details.append(node("strong",label),note(values.map(v=>typeof v === "object" ? JSON.stringify(v) : v).join(", ")));
        }
        row.append(details); sheet.append(row);
      }
      for (const correction of impact.corrections) {
        const row=card();
        row.append(node("strong",correction.mode === "proposal" ? "Javaslat · a mentett szöveg megmarad" : "Javítás · újra ellenőrizendő"),
          note(`${correction.entry_id} · ${correction.correction_id} · ${payload.actor}`),note(correction.reason),
          comparison(correction.before,correction.after,"Eredeti fordítás","Új szöveg"));
        sheet.append(row);
      }
      commit.disabled=false;
      commit.onclick=()=>mutation(kind,"/api/v1/operations","review.edit",{...payload,preview_token:impact.preview_token});
    } catch (error) { if (index === previewTicket && confirm.open) report(error); }
  }

  async function saved(pending,result) {
    confirm.close();
    const {operation:name,args}=pending;
    let summary;
    if (name === "delivery.publish") {
      const url=deliveryUrl(args.kind === "zip" ? result.zip_request_id : result.items[0].request_id,args.kind);
      if (!url) throw new Error("Nincs érvényes letöltési nyugta. Frissítsd a kijelölést.");
      download(url);
      summary="Az ellenőrzött letöltés elindult.";
    } else if (name === "proofread.start") {
      summary="A lektorálás bekapcsolva. A teljes fordítást egy másik agentnek kell ellenőriznie.";
    } else if (name === "workflow.start") {
      summary="A futás elindult. A fordításhoz külső agent szükséges.";
    } else if (args.action === "corrections") {
      const changes=result.result.corrections;
      for (const change of changes) drafts.delete(change.entry_id);
      summary=`${changes.length} javítás mentve, ebből ${changes.filter(c=>c.mode === "proposal").length} javaslat. A javaslatokat a feliratnál ellenőrizheted.`;
    } else summary="Az ellenőrzési döntés mentve.";
    await loadProjects();
    if (app.projectId) await refreshProject(true);
    if (dialog.open) {
      populateScope(scope.value);
      show(view);
      message(summary);
    } else notify(summary);
  }

  let refreshing=false;
  async function poll() {
    if (document.hidden || !dialog.open || view !== "delivery" || refreshing || locked() || !$("season-activity")) return;
    const token=ticket;
    refreshing=true;
    try {
      const run=await operation("workflow.status");
      if (!valid(token) || locked()) return;
      const progress=workflow(run);
      progress.id="season-activity";
      if (progress.dataset.run !== $("season-activity")?.dataset.run) {
        await loadProjects();
        if (!valid(token) || locked()) return;
        populateScope(scope.value);
        return show("delivery");
      }
      $("season-activity").replaceWith(progress);
      const status=await operation("delivery.status",{...pickIds(),progress_only:true});
      if (!valid(token) || locked()) return;
      if ($("season-downloads")?.dataset.snapshot !== snapshotKey(status)) {
        const state=await operation("delivery.status",pickIds());
        if (!valid(token) || locked()) return;
        $("season-downloads")?.remove();
        renderDownloads(state);
      }
    } catch (error) {
      if (valid(token)) report(error);
    } finally { refreshing=false; }
  }
  const pickIds=()=>({project_ids:scopeInfo().project_ids});
  const snapshotKey=state=>JSON.stringify([state.snapshot,state.files,state.zip_ready,state.zip_request_id]);
  setInterval(poll,5000);
  $("season-open").onclick=()=>open();
  for (const button of dialog.querySelectorAll("[data-view]")) button.onclick=()=>show(button.dataset.view);
  scope.onchange=()=>show(view);
  dialog.addEventListener("close",()=>{ticket++;lastProject=app.projectId;});
  for (const modal of [dialog,confirm]) modal.addEventListener("cancel",event=>{if (app.busy) event.preventDefault();});
  return {open,remember,saved,preview,counts,showCounts,hasCorrections};
}
