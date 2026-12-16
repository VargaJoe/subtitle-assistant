// The library is an index over subtitle projects. Entry edits and exports stay
// with their original project, even when its place in the tree changes.
import {createSeason} from "./season.mjs";
const $ = id => document.getElementById(id);
const types={collection:"Gyűjtemény",series:"Sorozat",season:"Évad",film:"Film",episode:"Epizód"};
const parents={collection:[null],series:[null,"collection"],season:["series"],film:[null,"collection"],
  episode:["series","season"],subtitle:[null,"film","episode"]};
const queueLabels={idle:"Nincs aktív sor",running:"Folyamatban",paused:"Szünetel",failed:"Hiba",
  blocked:"Beavatkozásra vár",completed:"Kész"};
const labelFor=item=>item.number != null ? `${item.number}. ${item.name}` : item.name;
const pair=item=>`${item.source_language.toUpperCase()} → ${item.target_language.toUpperCase()}`;
const leaf=item=>["film","episode"].includes(item?.kind);
const done=project=>project.entry_count > 0 && project.completed_entries === project.entry_count;
const byPosition=(a,b)=>a.position-b.position;

function field(label,id,value="",options={}) {
  const wrapper=document.createElement("label");
  wrapper.textContent=label;
  const {choices,multiline,...settings}=options;
  const control=document.createElement(choices ? "select" : multiline ? "textarea" : "input");
  if (choices) for (const [key,text] of choices) control.add(new Option(text,key));
  Object.assign(control,{id,required:true,...settings,value:value ?? ""});
  wrapper.append(control);
  return wrapper;
}

export function createLibrary({app,operation,mutation,notify,showError,selectProject,refreshProject,
  loadProjects,action,node,kinds,origins,stateLabels,isDirty,inspectEntry,download,formatTimestamp}) {
  const dialog=$("library-dialog"), content=$("library-content"), actions=$("library-actions");
  const importDialog=$("import-dialog"), list=$("project-list"), expanded=new Set();
  let data, groups=[], groupById, children, subtitles, descendants, ordered=[], trashed=[], loading=0;
  let formRevision, importing=false;
  const locked=()=>!data || app.busy || app.pending || app.contextEdit || importing || app.stopped;
  const project=id=>data.projects.find(item=>item.project_id === id);
  const related=group=>descendants.get(group.id) || [];
  const activeQueue=()=>data.queue.proofread_pending || !["idle","completed"].includes(data.queue.state);
  function ancestors(id) {
    const chain=[];
    for (let group=groupById.get(id);group;group=groupById.get(group.parent_id)) chain.unshift(group);
    return chain;
  }
  const path=id=>ancestors(id).map(labelFor).join(" / ");
  const choices=items=>items.map(item=>[item.id,path(item.id)]);
  const projectChoices=()=>ancestors(project(app.projectId)?.node_id);
  const canShare=()=>Boolean(data && projectChoices().length);
  const season=createSeason({app,operation,mutation,notify,showError,selectProject,refreshProject,
    loadProjects,action,node,stateLabels,isDirty,inspectEntry,download,formatTimestamp,
    field,columns,ancestors,path,related,project,openQueue,queueLabels,report,
    current:()=>({groups,ordered,data}),locked});

  function updateControls() {
    for (const id of ["import-open","welcome-import","library-new","queue-open","trash-open","refresh-projects"]) {
      $(id).disabled=Boolean(locked());
    }
    for (const control of dialog.querySelectorAll("button")) control.disabled=Boolean(locked());
    for (const control of list.querySelectorAll(".library-edit")) control.disabled=Boolean(locked());
    for (const el of importDialog.querySelectorAll("button")) el.disabled=Boolean(locked());
    $("season-open").disabled=Boolean(locked()) || !ordered.length && !season.hasCorrections();
    $("season-dialog").inert=$("review-dialog").inert=app.busy;
  }

  function index() {
    groups=data.nodes.filter(group=>!group.deleted).sort(byPosition);
    groupById=new Map(data.nodes.map(group=>[group.id,group]));
    app.projects=data.projects.filter(item=>!item.deleted).sort(byPosition);
    trashed=[...data.nodes,...data.projects].filter(item=>item.trashed &&
      !groupById.get(item.parent_id || item.node_id)?.deleted);
    children=new Map(); subtitles=new Map(); descendants=new Map();
    function add(map,id,item) {
      if (!map.has(id)) map.set(id,[]);
      map.get(id).push(item);
    }
    for (const item of groups) add(children,item.parent_id,item);
    for (const item of app.projects) add(subtitles,item.node_id,item);
    function flatten(id) {
      return [...(children.get(id) || []).flatMap(group=>flatten(group.id)),...(subtitles.get(id) || [])];
    }
    ordered=flatten(null);
    for (const item of ordered) for (const group of ancestors(item.node_id)) add(descendants,group.id,item);
  }

  async function load() {
    const ticket=++loading;
    const result=await operation("library.get");
    if (ticket !== loading) return;
    const queueChanged=JSON.stringify(data?.queue) !== JSON.stringify(result.queue);
    data=result; index(); render();
    season.counts();
    if (dialog.open && dialog.dataset.view === "queue" && queueChanged) openQueue();
    updateControls();
  }

  function status(item) {
    const queue=data.queue;
    if (queue.current_project_id === item.project_id) return queueLabels[queue.state];
    if (done(item)) return "Kész";
    if (activeQueue() && queue.project_ids.includes(item.project_id)) return "Sorban áll";
    if (["paused","failed","cancelled","pause_requested","running"].includes(item.job_state)) return stateLabels[item.job_state];
    return `${item.completed_entries} / ${item.entry_count} kész`;
  }

  function reveal(id) {
    for (const item of ancestors(project(id)?.node_id)) {
      if (!leaf(item) || related(item).length !== 1) expanded.add(item.id);
    }
    render();
    list.querySelector('[aria-current="page"]')?.scrollIntoView({block:"nearest"});
  }

  function render() {
    function rowFor(item) {
      const group=Boolean(item.kind), id=group ? item.id : item.project_id;
      const entries=group ? related(item) : [item];
      const direct=group && leaf(item) && entries.length === 1;
      const current=entries.some(p=>p.project_id === app.projectId);
      const li=node("li",""), row=node("div","","library-row");
      li.dataset.id=id;
      const name=labelFor(item);
      const title=node("button","","project-item");
      title.type="button"; title.title=name;
      const count=entries.filter(done).length;
      const detail=group
        ? types[item.kind] + (direct ? ` · ${status(entries[0])}` : entries.length ? ` · ${count} / ${entries.length} kész` : " · üres")
        : `${pair(item)} · ${status(item)}`;
      title.append(node("strong",name),node("small",detail));
      if (group && entries.length) {
        const files=node("small","");
        files.dataset.files=id;
        title.append(files);
      }
      const edit=action("…",async()=>{
        if (locked()) return;
        try {
          // Other projects may have changed since we last opened the editor.
          if (!group && id !== app.projectId) await loadProjects();
          const currentItem=group ? groupById.get(id) : project(id);
          if (!currentItem || currentItem.deleted) return notify("Az elem már nem érhető el. Ellenőrizd a Lomtárat.","warning");
          openEditor(currentItem);
        } catch(error) { showError(error); }
      });
      edit.className="icon-button library-edit";
      edit.disabled=Boolean(locked());
      edit.title=`${name} szerkesztése`; edit.setAttribute("aria-label",edit.title);
      row.append(title,edit); li.append(row);
      const nested=group && (entries.length || children.has(id));
      let toggle;
      if (nested) {
        toggle=action("",()=>toggleBranch());
        toggle.className="icon-button library-toggle";
        toggle.setAttribute("aria-label",`${name} kibontása vagy összecsukása`);
        row.prepend(toggle);
      }
      function toggleBranch() {
        if (expanded.has(id)) expanded.delete(id); else expanded.add(id);
        drawBranch();
      }
      function drawBranch() {
        const open=expanded.has(id);
        toggle.textContent=open ? "▾" : "▸";
        toggle.setAttribute("aria-expanded",String(open));
        if (!direct) title.setAttribute("aria-expanded",String(open));
        if (direct && current) {
          title.classList.toggle("active",!open);
          title.setAttribute("aria-current",open ? "false" : "page");
        }
        li.querySelector("ul")?.remove();
        if (open) li.append(branch(id));
        if (li.isConnected) season.showCounts();
      }
      if (nested) drawBranch();
      if (current) title.classList.add(group ? "contains-active" : "active");
      if (!group || direct) {
        if (current && !group) title.setAttribute("aria-current","page");
        title.addEventListener("click",()=>selectProject(entries[0].project_id).catch(showError));
      } else title.addEventListener("click",nested ? toggleBranch : ()=>openEditor(item));
      return li;
    }
    function branch(parent) {
      const ul=node("ul","","library-branch");
      for (const item of [...children.get(parent) || [],...subtitles.get(parent) || []]) ul.append(rowFor(item));
      return ul;
    }
    const root=branch(null);
    const scroll=list.scrollTop;
    list.replaceChildren(root.childElementCount ? root : node("p","A ＋ jellel gyűjteményt, sorozatot vagy filmet hozhatsz létre.","sidebar-note"));
    season.showCounts();
    list.scrollTop=scroll;
    $("trash-count").textContent=String(trashed.length);
    const q=data.queue, current=project(q.current_project_id);
    $("queue-summary").textContent=q.project_ids.length
      ? `${q.completed} / ${q.project_ids.length} · ${queueLabels[q.state]}${current ? " · "+current.name : ""}`
      : "Feliratok kiválasztása";
  }

  function report(error) {
    if (app.pending) {
      dialog.close(); importDialog.close(); $("review-dialog").close(); $("season-dialog").close();
      notify("A művelet eredménye bizonytalan. Először ellenőrizd a nyugtát.","warning");
      return;
    }
    const active=["review","season","library","import"].find(id=>$(id+"-dialog").open);
    if (!active) return showError(error);
    const box=$(active+"-error");
    box.textContent=error.code === "revision_conflict"
      ? "Közben megváltozott a projektkönyvtár vagy a felirat. Frissítsd a listát, majd nyisd meg újra a szerkesztőt."
      : error.message;
    box.hidden=false; box.scrollIntoView({block:"nearest"});
  }

  // Every mutation goes through the editor's exact-request/receipt protocol.
  function write(payload) {
    if (locked()) return;
    const change={expected_revision:formRevision,...payload};
    if (["context","project","update","disband"].includes(payload.action)) {
      return season.preview({action:"library",change},"library");
    }
    return mutation("library","/api/v1/operations","library.edit",change);
  }

  async function saved(pending,result) {
    dialog.close();
    const destination=pending.args.parent_id || pending.args.node_id;
    for (const group of ancestors(destination)) {
      if (pending.args.action === "project" || !leaf(group)) expanded.add(group.id);
    }
    await loadProjects();
    if (pending.meta?.bulk) {
      notify("A mentés sikerült. A fájlsorozat megszakadt. Ellenőrizd a besorolást, és csak a hiányzó fájlokat nyisd meg.","warning");
      return;
    }
    if (importDialog.open && result.node_id) {
      setDestination(result.node_id);
      return;
    }
    if (app.projectId) {
      if (pending.args.action === "project" || pending.args.action === "update") reveal(app.projectId);
      await refreshProject(true);
    }
    if (pending.args.action === "restore" && trashed.length) openTrash();
    const messages={context:"A közös kontextus mentve. Az érintett fordításokat ellenőrizd a feliratokban.",
      trash:"Az elem a Lomtárba került. Innen később visszaállíthatod.",
      restore:"Az elem visszakerült a projektkönyvtárba.",disband:"A feliratokat az önálló projektek között találod.",
      queue:"A fordítási sor elkészült. A következő feliratot a külső agent kérheti le.",
      pause:"A fordítási sor szünetel.",resume:"A fordítási sor folytatható.",stop:"A fordítási sor kiürült."};
    notify(messages[pending.args.action] || "A projektkönyvtár módosításai mentve.");
  }

  function sheet(view,title,submitLabel="",onSubmit=null) {
    formRevision=data.revision;
    dialog.dataset.view=view;
    $("library-error").hidden=true;
    $("library-title").textContent=title;
    content.replaceChildren(); actions.replaceChildren();
    actions.append(action(onSubmit ? "Mégse" : "Bezárás",()=>dialog.close()));
    const form=$("library-form");
    form.onsubmit=event=>{event.preventDefault(); if (!locked()) onSubmit?.();};
    if (onSubmit) {
      const button=node("button",submitLabel,"button primary"); button.type="submit"; button.id="library-save";
      actions.append(button);
    }
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop=0;
  }

  const note=text=>node("p",text,"library-note");
  function columns(...fields) {
    const row=node("div","","form-columns"); row.append(...fields); return row;
  }

  function languageFields(item) {
    return columns(field("Forrásnyelv","library-source",item?.source_language || "en",{maxLength:32}),
      field("Célnyelv","library-target",item?.target_language || "hu",{maxLength:32}));
  }

  function remove(item,disband=false) {
    const group=Boolean(item.kind);
    const entries=group ? related(item) : [item];
    if (entries.some(p=>[...app.drafts.values()].some(d=>isDirty(d) && d.entryId.startsWith(p.project_id+":")))) {
      return report(new Error("Előbb mentsd vagy vesd el az érintett feliratok mentetlen javításait."));
    }
    const message=disband ? "Felbontod a csoportot? A feliratok önállóan megmaradnak. A közös szabályok többé nem vonatkoznak rájuk."
      : "A Lomtárba helyezed? Később visszaállíthatod.";
    if (!confirm(`${item.name}\n${message}\nÉrintett feliratok száma: ${entries.length}. Az eredeti SRT-k és az exportok megmaradnak.`)) return;
    write({action:disband ? "disband" : "trash",...(group ? {node_id:item.id} : {project_id:item.project_id})});
  }

  function openEditor(item=null,parent=null) {
    if (locked()) return;
    const projectItem=Boolean(item?.project_id), creating=!item;
    const eligible=Object.keys(types).filter(kind=>parent ? parents[kind].includes(parent.kind)
      : parents[kind].includes(null) || groups.some(g=>parents[kind].includes(g.kind)));
    const kind=()=>projectItem ? "subtitle" : item?.kind || $("library-kind").value;
    const parentId=()=> $("library-parent").value || null;
    const initialParent=parent?.id || item?.parent_id || item?.node_id || null;
    const numbered=()=>["season","episode"].includes(kind());
    function placement() {
      const allowed=parents[kind()];
      const options=choices(groups.filter(group=>allowed.includes(group.kind)));
      if (allowed.includes(null)) options.unshift(["",projectItem ? "Önálló felirat" : "Főlista"]);
      const selected=options.find(([key])=>key === initialParent)?.[0] ?? options[0][0];
      $("library-placement").replaceChildren(field("Besorolás","library-parent",selected,{choices:options,required:false}),
        columns(field("Hely a listában","library-position",item?.position,{type:"number",min:1,required:false,placeholder:"A lista végén"}),
          ...(numbered() ? [field(kind() === "season" ? "Évadszám" : "Epizódszám","library-number",
            item?.number,{type:"number",min:0,max:999999,required:false,placeholder:"Nem kötelező"})] : [])));
      $("library-parent").onchange=()=>{ $("library-position").value=parentId() === initialParent ? item?.position ?? "" : ""; };
    }
    function submit() {
      const name=$("library-name").value.trim(), destination=parentId();
      const payload={};
      if (!name) return report(new Error("Adj meg egy nevet."));
      if (name !== item?.name) payload.name=name;
      if ($("library-position").value && $("library-position").valueAsNumber !== item?.position) {
        payload.position=$("library-position").valueAsNumber;
      }
      if (projectItem) {
        const source=$("library-source").value.trim(), target=$("library-target").value.trim();
        if (source !== item.source_language || target !== item.target_language) {
          if ([...app.drafts.values()].some(d=>isDirty(d) && d.entryId.startsWith(item.project_id+":"))) {
            return report(new Error("Nyelvváltás előtt mentsd vagy vesd el a felirat mentetlen javításait."));
          }
          payload.source_language=source; payload.target_language=target;
        }
        write({...payload,action:"project",project_id:item.project_id,expected_project_revision:item.revision,node_id:destination});
      } else {
        if (numbered()) payload.number=$("library-number").value ? $("library-number").valueAsNumber : null;
        write({...payload,parent_id:destination,...(creating ? {action:"create",kind:kind()} : {action:"update",node_id:item.id})});
      }
    }
    sheet("edit",creating ? "Új projekt vagy csoport" : (projectItem ? "Felirat" : types[item.kind])+" szerkesztése","Mentés",submit);
    if (creating) {
      content.append(field("Típus","library-kind",parent?.kind === "collection" ? "film" : eligible[0],
        {choices:eligible.map(key=>[key,types[key]])}));
      $("library-kind").onchange=placement;
    }
    const placementBox=node("div",""); placementBox.id="library-placement";
    content.append(field("Név","library-name",item?.name,{maxLength:240}),placementBox);
    placement();
    if (projectItem) {
      content.append(languageFields(item),note("Nyelvpárt csak mentett fordítás, javaslat és helyi kontextus nélkül válthatsz. Másik nyelvhez külön feliratváltozatot is megnyithatsz."));
    } else if (creating) {
      content.append(note("Évadot sorozaton belül hozhatsz létre. A filmek és epizódok több feliratváltozatot is tartalmazhatnak."));
    } else {
      const tools=node("div","","context-tools group-actions");
      if (!leaf(item)) tools.append(action(item.kind === "collection" ? "＋ Film vagy sorozat"
        : item.kind === "series" ? "＋ Évad vagy epizód" : "＋ Epizód",()=>openEditor(null,item)));
      tools.append(action("Felirat megnyitása",()=>{dialog.close(); openImport(item.id);}));
      if (related(item).length) tools.append(action("Fordítási sor",()=>openQueue(item)),
        action("Keresés és letöltések",()=>{dialog.close();season.open(item.id);}));
      content.append(tools);
      const heading=node("div","","context-tools library-section");
      heading.append(node("h2","Közös kontextus"),action("＋ Új szabály",()=>openShared(item)));
      content.append(heading,note("A szabályok az adott nyelvpárhoz tartozó feliratokra érvényesek. A helyi kivételek elsőbbséget élveznek."));
      for (const record of item.records) {
        const row=node("div","","library-record");
        const info=node("div","");
        info.append(node("small",`${pair(record)} · ${kinds[record.kind]}`),node("strong",record.key),node("p",record.value));
        if (record.citation) {
          const origin=project(record.citation.project_id);
          const range=record.effective_from ? "Ettől a jelzéstől" : "Teljes csoport";
          info.append(note(`${range} · ${origin?.name || record.citation.project_id} · #${record.citation.ordinal} · ${record.citation.reason}`));
        }
        row.append(info,action("Szerkesztés",()=>openShared(item,record)));
        content.append(row);
      }
    }
    if (item) {
      const controls=node("div","","context-tools library-section");
      if (!projectItem) controls.append(action("Csoport felbontása",()=>remove(item,true)));
      const trash=action("Lomtárba helyezés",()=>remove(item)); trash.className="text-button danger";
      controls.append(trash); content.append(controls);
    }
    $("library-name").focus({preventScroll:true});
  }

  function openShared(group,record={},promote=false) {
    if (locked() || promote && !canShare()) return;
    const editing=record.id && !promote;
    const language=editing ? record : promote ? app.project : related(group)[0] || app.project;
    function save() {
      const node_id=promote ? $("share-target").value : group.id;
      const payload={action:"context",actor:"GUI",node_id,source_language:$("library-source").value.trim(),
        target_language:$("library-target").value.trim()};
      const values=editing ? {id:record.id} : {};
      for (const key of ["kind","origin","key","value","source","speaker","addressee","aliases","forms"]) {
        const value=$("shared-"+key).value.trim();
        if (value) values[key]=["aliases","forms"].includes(key) ? value.split("\n").map(v=>v.trim()).filter(Boolean) : value;
      }
      if (promote && !confirm(`Legyen közös szabály?\n${path(node_id)} · ${pair(payload)}\n${values.key} → ${values.value}\nAz eredeti helyi döntés megmarad. A közös példányhoz a jelenethatárok és a helyi bizonyítékok nem kerülnek át.`)) return;
      write({...payload,record:values});
    }
    sheet("shared",promote ? "Helyi döntés megosztása" : "Közös kontextus",promote ? "Közössé tétel" : "Szabály mentése",save);
    if (promote) {
      const targets=projectChoices();
      content.append(field("A közös szabály helye","share-target",targets.at(-1).id,{choices:choices(targets)}),
        note("A kiválasztott csoport összes azonos nyelvpárú felirata megkapja a szabályt. A helyi döntés külön megmarad."));
    } else content.append(note(path(group.id)));
    content.append(languageFields(language),
      columns(field("Típus","shared-kind",record.kind || "name",{choices:Object.entries(kinds).filter(([key])=>key !== "scene")}),
        field("Állítás eredete","shared-origin",record.origin || "human",{choices:Object.entries(origins)})),
      field("Téma, név vagy forrásalak","shared-key",record.key,{maxLength:160}),
      field("Döntés, leírás vagy célnyelvi alak","shared-value",record.value,{multiline:true,rows:3,maxLength:4000}),
      field("Forráshivatkozás","shared-source",record.source,{maxLength:1000,placeholder:"Pl. a szereplők névjegyzéke"}),
      columns(field("Beszélő","shared-speaker",record.speaker === "unknown" ? "" : record.speaker,{required:false,maxLength:160}),
        field("Címzett","shared-addressee",record.addressee === "unknown" ? "" : record.addressee,{required:false,maxLength:160})),
      columns(field("Más nevek (soronként)","shared-aliases",record.aliases?.join("\n"),{required:false,multiline:true}),
        field("Elfogadott alakok (soronként)","shared-forms",record.forms?.join("\n"),{required:false,multiline:true})));
    if (editing || promote) $("library-source").readOnly=$("library-target").readOnly=true;
    if (editing) {
      const del=action("Szabály törlése",()=>{
        if (confirm("Törlöd a közös szabályt? Ellenőrizni kell a kapcsolódó feliratok érintett fordításait.")) {
          write({action:"context",actor:"GUI",node_id:group.id,delete_id:record.id,
            source_language:record.source_language,target_language:record.target_language});
        }
      });
      del.className="text-button danger"; actions.prepend(del);
    }
    $("shared-key").focus({preventScroll:true});
  }

  function openTrash() {
    sheet("trash","Lomtár");
    content.append(note(trashed.length ? "A csoportot a benne lévő feliratokkal együtt állíthatod vissza." : "A Lomtár üres."));
    for (const item of trashed) {
      const row=node("div","","library-record"), info=node("div","");
      info.append(node("small",item.kind ? types[item.kind] : "Felirat"),node("strong",item.name));
      row.append(info,action("Visszaállítás",()=>write({action:"restore",...(item.kind ? {node_id:item.id} : {project_id:item.project_id})})));
      content.append(row);
    }
  }

  function openQueue(group=null) {
    const queue=data.queue, active=activeQueue(), current=project(queue.current_project_id);
    function save() {
      const project_ids=[...content.querySelectorAll("input:checked")].map(el=>el.value);
      if (!project_ids.length) return report(new Error("Jelölj ki legalább egy feliratot."));
      write({action:"queue",project_ids});
    }
    sheet("queue","Fordítási sor","Sor indítása",active ? null : save);
    content.append(note("A fordítást külső agent végzi. A sor egyszerre egy feliratot enged feldolgozni. A felület nem indít agentet."));
    if (queue.project_ids.length) {
      const summary=node("div","","queue-progress");
      summary.append(node("strong",`${queueLabels[queue.state]} · ${queue.completed} / ${queue.project_ids.length} kész`));
      if (current) summary.append(node("p","Aktuális felirat · "+current.name));
      if (queue.state === "blocked") summary.append(note("Nézd át az aktuális feliratot. A leállított munkát folytathatod, a védett vagy hiányzó fordításokat kézzel javíthatod."));
      content.append(summary);
    }
    if (active) {
      const tools=node("div","","context-tools");
      if (queue.proofread_pending) tools.append(note(queue.proofread_paused ? "A lektorálás szünetel." : "Független lektorálás folyamatban."));
      if (queue.state === "running" || (queue.proofread_pending && !queue.proofread_paused))
        tools.append(action("Sor szüneteltetése",()=>write({action:"pause"})));
      else if (queue.state !== "blocked") tools.append(action("Sor folytatása",()=>write({action:"resume"}),true));
      tools.append(action("Sor leállítása",()=>{
        if (confirm("Kiüríted a fordítási sort? A mentett fordítások megmaradnak. Az adott felirat munkáját külön állíthatod le.")) write({action:"stop"});
      }));
      content.append(tools);
      for (const [i,id] of queue.project_ids.entries()) {
        const p=project(id), row=node("div","","library-record");
        row.append(node("strong",`${i+1}. ${p.name}`),node("small",status(p)),action("Megnyitás",()=>{
          dialog.close(); selectProject(id).catch(showError);
        }));
        content.append(row);
      }
      return;
    }
    if (!ordered.length) { content.append(note("Előbb nyiss meg egy feliratot.")); $("library-save").hidden=true; return; }
    const selectAll=value=>content.querySelectorAll("input").forEach(box=>{box.checked=value;});
    const tools=node("div","","context-tools");
    tools.append(action("Mindet kijelölöm",()=>selectAll(true)),action("Kijelölés törlése",()=>selectAll(false)));
    content.append(note("A kijelölt feliratok a lenti sorrendben következnek. A sorrendet a projektlistában módosíthatod."),tools);
    for (const p of ordered) {
      const wrapper=node("label","","queue-choice"), check=document.createElement("input"), info=node("div","");
      check.type="checkbox"; check.value=p.project_id;
      check.checked=group ? ancestors(p.node_id).includes(group) : p.project_id === app.projectId;
      info.append(node("strong",p.name),node("small",[path(p.node_id),pair(p),status(p)].filter(Boolean).join(" · ")));
      wrapper.append(check,info); content.append(wrapper);
    }
  }

  // Multi-file and grouped uploads share one read-only plan and one receipt.
  // Never send a browser path. The file picker grants access to bytes only.
  const destinations=[["new:season","Új sorozat és évad"],["new:collection","Új filmgyűjtemény"],["new:film","Új film több változattal"]];
  const problems={invalid_subtitle:"Hibás SRT",invalid_encoding:"Hibás kódolás",missing_episode:"Hiányzik az epizódszám",
    unknown_sdh:"Ismeretlen SDH-jelölés",language_mismatch:"Eltérő nyelvpár",duplicate_content:"Azonos bájttartalom",
    duplicate_number:"Azonos sorszám",existing_placement:"Már létezik ilyen besorolás",ambiguous_destination:"Több lehetséges célhely",
    invalid_reuse:"A meglévő felirat eltér",duplicate_selection:"Ismételt kiválasztás",queue_active:"Már fut egy fordítási sor",
    missing_variant:"Nevezd el a változatot"};
  let files=[], plan=null, bulk=false;
  const destination=()=>$("import-destination").value;
  const grouped=()=>bulk || Boolean(destination());
  const importOptions=()=>[["","Önálló felirat"],...groups.map(group=>[group.id,path(group.id)+" · "+
    (leaf(group) ? "feliratváltozat" : group.kind === "collection" ? "új film" : "új epizód")])];
  const kindOf=id=>id.startsWith("new:") ? id.slice(4) :
    ({season:"season",series:"season",collection:"collection",film:"film"})[groupById.get(id)?.kind] || "single";

  function invalidate() {
    plan=null;
    $("import-error").hidden=$("import-progress").hidden=true;
    $("import-submit").textContent=grouped() ? "Előnézet készítése" : "Megnyitás";
    $("import-preview").classList.add("unconfirmed");
  }

  function setDestination(id) {
    const select=$("import-destination");
    select.replaceChildren(...[...importOptions(),...destinations].map(([key,label])=>new Option(label,key)));
    select.value=id || "";
    for (const item of files) delete item.change.node_id;
    const creating=destination().startsWith("new:"), season=kindOf(destination()) === "season";
    $("import-group").hidden=!creating && !season;
    $("import-title-value").disabled=$("import-title-value").parentElement.hidden=!creating;
    $("import-season-fields").hidden=$("import-count").disabled=!season;
    $("import-season").disabled=$("import-season").parentElement.hidden=!creating || !season;
    invalidate(); showPreview();
  }
  function openImport(id=null) {
    if (locked()) return;
    $("import-form").reset();
    files=[]; bulk=false;
    setDestination(id);
    importDialog.showModal();
  }

  function showPreview() {
    const preview=$("import-preview"), count=files.length;
    $("import-name").disabled=$("import-single").hidden=grouped();
    $("import-queue-choice").hidden=preview.hidden=!grouped() || !count;
    preview.replaceChildren();
    if (preview.hidden) return;
    const options=[["default","Fenti besorolás"],...importOptions()];
    files.forEach((item,index)=>{
      const row=node("div","","import-row"), heading=node("div","","context-tools");
      const info=item.preview, change=item.change;
      heading.append(node("strong",`${index+1}. ${item.file.name}`));
      for (const [direction,icon,label] of [[-1,"↑","Feljebb"],[1,"↓","Lejjebb"]]) {
        const next=index+direction;
        if (!files[next]) continue;
        const move=action(icon,()=>{
          [files[index],files[next]]=[files[next],files[index]];
          invalidate(); showPreview();
          $("preview-name-"+next).focus({preventScroll:true});
          preview.children[next].scrollIntoView({block:"nearest"});
        });
        move.setAttribute("aria-label",label+" · "+item.file.name);
        heading.append(move);
      }
      if (count > 1) heading.append(action("Kihagyás",()=>{files.splice(index,1);invalidate();showPreview();}));
      function input(key,label,initial,options={},alias=key) {
        const wrapper=field(label,`preview-${alias}-${index}`,initial,{required:false,...options});
        const control=wrapper.lastElementChild;
        control.oninput=()=>{
          let value=control.type === "number" ? control.valueAsNumber : control.value;
          if (key === "node_id") {
            if (value === "default") delete change.node_id;
            else change.node_id=value || null;
          } else if (value === "" || Number.isNaN(value)) delete change[key];
          else change[key]=key === "sdh" ? value === "yes" : value;
          if (key === "action") delete change.project_id;
          invalidate();
        };
        if (["action","node_id"].includes(key)) control.onchange=()=>showPreview();
        return wrapper;
      }
      const dest="node_id" in change ? change.node_id || "" : "default";
      const names=columns(input("title","Cím",change.title ?? info?.title ?? item.name,{maxLength:240,required:true},"name"),
        input("node_id","Besorolás",dest,{choices:options},"destination"));
      row.append(heading,names);
      if (kindOf(dest === "default" ? destination() : dest) === "season") {
        const opts={type:"number",min:0,max:99999};
        names.classList.add("plan-fields");
        names.append(input("season","Évad",change.season ?? info?.season ?? item.season,opts),
          input("episode","Epizódszám",change.episode ?? info?.episode ?? item.number,opts));
      }
      if (info) {
        const sdh=change.sdh ?? info.sdh;
        const issues=[...new Set([...info.blockers,...info.issues])].filter(code=>code !== "unknown_sdh");
        const location=info.destination.map(group=>group.name).join(" / ");
        row.append(node("strong",info.action === "reuse" ? "Meglévő besorolás" : location || "Önálló felirat"));
        if (info.project_name !== info.title) row.append(note("Felirat neve · "+info.project_name));
        const detected=info.detected_source_language ? " · Fájlnév szerinti nyelv "+info.detected_source_language.toUpperCase() : "";
        row.append(node("p",`${info.entry_count ?? "?"} jelzés · ${info.encoding || "Ismeretlen kódolás"} · ${pair(info)} · ${sdh == null ? "SDH ismeretlen" : sdh ? "SDH" : "Nem SDH"}${detected}`,"library-note"));
        if (sdh == null && info.sdh_evidence) {
          const e = info.sdh_evidence;
          row.append(note("Lehetséges SDH-jelek · szögletes zárójel " + e.bracketed +
            " · hangjelzés " + e.parenthetical + " · beszélő " + e.speakers + " · hangjegy " + e.music));
        }
        if (issues.length) row.append(node("p",issues.map(code=>problems[code] || code).join(" · "),
          info.blockers.length ? "form-error" : "library-note"));
        const decisions=[["","Automatikus besorolás"],["import","Új felirat"],["variant","Külön változat"],["skip","Kihagyás"]];
        const matches=info.matches.filter(match=>match.identical && match.same_pair);
        if (matches.length) decisions.push(["reuse","Meglévő használata"]);
        const choices=columns(input("action","Döntés",change.action || "",{choices:decisions}),
          input("variant","Változat",change.variant ?? info.variant,{maxLength:100,placeholder:"Pl. rendezői vágat"}));
        row.append(choices);
        if (change.action === "reuse") row.append(input("project_id","Meglévő felirat",change.project_id,
          {required:true,choices:[["","Válassz…"],...matches.map(match=>[match.project_id,match.name+" · "+match.project_id])]}));
        const details=node("details","");
        details.append(node("summary","Nyelv, kódolás, SDH és lenyomat"),
          columns(input("source_language","Forrásnyelv",change.source_language ?? info.source_language,{maxLength:32}),
            input("target_language","Célnyelv",change.target_language ?? info.target_language,{maxLength:32})),
          columns(input("encoding","Kódolás",change.encoding || "",{choices:Array.from($("import-encoding").options,option=>[option.value,option.text])}),
            input("sdh","SDH-jelölés",sdh == null ? "" : sdh ? "yes" : "no",
              {choices:[["","Automatikus"],["yes","SDH"],["no","Nem SDH"]]})),
          node("small","SHA-256 · "+info.sha256));
        row.append(details);
      }
      preview.append(row);
    });
  }

  async function encode(item) {
    if (!item.encoded) {
      const bytes=new Uint8Array(await item.file.arrayBuffer()); let binary="";
      for (let offset=0;offset<bytes.length;offset+=8192) binary+=String.fromCharCode(...bytes.subarray(offset,offset+8192));
      item.encoded=btoa(binary);
    }
    return {name:item.file.name,content_base64:item.encoded};
  }

  async function planImport(settings) {
    const kind=kindOf(destination()), group=groupById.get(destination());
    const title=destination().startsWith("new:") ? $("import-title-value").value.trim()
      : (group?.kind === "season" ? groupById.get(group.parent_id)?.name : group?.name) || "Feliratok";
    const source={...settings,kind,title,queue:$("import-queue").checked,
      files:await Promise.all(files.map(encode)),
      overrides:files.map((item,index)=>({index,...item.change})).filter(item=>Object.keys(item).length > 1)};
    if (group) source.destination_node_id=group.id;
    if (kind === "season") {
      source.season=group?.number ?? $("import-season").valueAsNumber;
      if ($("import-count").value) source.expected_count=$("import-count").valueAsNumber;
    }
    const result=await operation("collection.plan",source);
    files=result.items.map(item=>({...files[item.index],preview:item}));
    showPreview();
    $("import-preview").classList.remove("unconfirmed");
    $("import-preview").scrollTop=0;
    const gaps=result.gaps.length ? " Hiányzó részek · "+result.gaps.join(", ")+". " : "";
    const count=result.items.filter(item=>item.action !== "skip").length;
    $("import-progress").textContent=`Előnézet · ${count} kijelölt felirat.${gaps} `+
      (result.ready ? "Ellenőrizd a sorrendet és a besorolást mentés előtt." : "Rendezd a jelzett ütközéseket, majd kérj új előnézetet.");
    if (result.ready) {
      plan={...source,plan_id:result.plan_id};
      $("import-submit").textContent=`${count} felirat felvétele`;
    } else $("import-submit").textContent="Előnézet frissítése";
    importDialog.scrollTop=importDialog.scrollHeight;
  }

  async function importFiles(event) {
    event.preventDefault();
    if (locked()) return;
    if (!files.length) return report(new Error("Válassz legalább egy SRT-fájlt."));
    const oversized=files.find(item=>item.file.size > app.config.max_upload_bytes);
    if (oversized) return report(new Error(`A fájl túl nagy · ${oversized.file.name}. A mérethatár fájlonként értendő.`));
    if (files.reduce((bytes,item)=>bytes+4*Math.ceil(item.file.size/3),0) >= 16*1024*1024) {
      return report(new Error("A kódolt feliratok együtt meghaladják a 16 MiB-os kérési korlátot. Válassz kevesebb fájlt."));
    }
    const progress=$("import-progress");
    importing=true;
    $("import-error").hidden=true;
    $("import-form").inert=true; progress.hidden=false;
    try {
      const settings={source_language:$("import-source").value.trim(),target_language:$("import-target").value.trim()};
      if ($("import-encoding").value) settings.encoding=$("import-encoding").value;
      if (!grouped()) {
        progress.textContent="A felirat megnyitása…";
        const file=await encode(files[0]);
        await mutation("import","/ui/import",null,{...settings,file_name:file.name,content_base64:file.content_base64,name:$("import-name").value.trim()});
      } else if (!plan) {
        progress.textContent="A feliratok ellenőrzése…";
        await planImport(settings);
      } else {
        progress.textContent="A kijelölt feliratok mentése…";
        const checked=plan;
        plan=null;
        $("import-submit").textContent="Előnézet frissítése";
        await mutation("collection","/api/v1/operations","collection.apply",checked);
      }
    } catch (error) { report(error); }
    finally {
      if (!$("import-error").hidden) progress.hidden=true;
      $("import-form").inert=false; importing=false; updateControls();
    }
  }

  async function seasonSaved(pending,result) {
    if (pending.kind !== "collection") return season.saved(pending,result);
    importDialog.close();
    files=[]; plan=null;
    await loadProjects();
    season.remember(result.project_ids);
    if (result.project_ids.length) await selectProject(result.project_ids[0]);
    notify(`${result.project_ids.length} felirat megnyílt. A kijelölést a Keresés és ellenőrzés alatt találod.`);
  }

  $("library-new").onclick=()=>openEditor();
  $("trash-open").onclick=()=>openTrash();
  $("queue-open").onclick=()=>openQueue();
  $("import-create").onclick=()=>{
    const parent=groupById.get(destination());
    openEditor(null,leaf(parent) ? null : parent);
  };
  $("import-destination").onchange=event=>setDestination(event.target.value);
  for (const id of ["import-open","welcome-import"]) $(id).onclick=()=>openImport();
  for (const id of ["import-source","import-target","import-encoding","import-queue","import-title-value","import-season","import-count"]) {
    $(id).oninput=invalidate;
  }
  for (const id of ["import-file","import-folder"]) $(id).onchange=event=>{
    $(id === "import-file" ? "import-folder" : "import-file").value="";
    files=Array.from(event.target.files).filter(file=>/\.srt$/i.test(file.name)).map(file=>{
      const match=file.name.match(/S(\d+)[ ._-]*E(\d+)/i);
      return {file,name:file.name.replace(/\.srt$/i,"").slice(0,240),change:{},
        season:match ? Number(match[1]) : null, number:match ? Number(match[2]) : null};
    });
    if (files.every(item=>item.number != null)) files.sort((a,b)=>a.season-b.season || a.number-b.number);
    bulk=files.length > 1;
    $("import-name").value=files[0]?.name || "";
    const first=files[0];
    if (first?.season != null) {
      $("import-title-value").value=first.name.split(/[. _-]*S\d+[ ._-]*E\d+/i)[0];
      $("import-season").value=first.season;
    }
    invalidate(); showPreview();
    if (!files.length) report(new Error("A kijelölésben nincs SRT-fájl."));
  };
  $("import-form").onsubmit=importFiles;
  for (const modal of [dialog,importDialog]) modal.addEventListener("cancel",event=>{
    if (app.busy || importing) event.preventDefault();
  });
  setInterval(()=>{
    if (!locked() && !document.hidden && !importDialog.open && (!dialog.open || dialog.dataset.view === "queue")
        && activeQueue()) loadProjects().catch(showError);
  },3500);
  return {load,reveal,report,saved,updateControls,canShare,promote:record=>openShared(null,record,true),
    seasonSaved,preview:season.preview,hasCorrections:season.hasCorrections};
}
