// The library is an index over subtitle projects. Entry edits and exports stay
// with their original project, even when its place in the tree changes.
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
  loadProjects,action,node,kinds,origins,stateLabels,isDirty}) {
  const dialog=$("library-dialog"), content=$("library-content"), actions=$("library-actions");
  const importDialog=$("import-dialog"), list=$("project-list"), expanded=new Set();
  let data, groups=[], groupById, children, subtitles, descendants, ordered=[], trashed=[], loading=0;
  let formRevision, importing=false;
  const locked=()=>!data || app.busy || app.pending || app.contextEdit || importing || app.stopped;
  const project=id=>data.projects.find(item=>item.project_id === id);
  const related=group=>descendants.get(group.id) || [];
  const activeQueue=()=>!["idle","completed"].includes(data.queue.state);
  function ancestors(id) {
    const chain=[];
    for (let group=groupById.get(id);group;group=groupById.get(group.parent_id)) chain.unshift(group);
    return chain;
  }
  const path=id=>ancestors(id).map(labelFor).join(" / ");
  const choices=items=>items.map(item=>[item.id,path(item.id)]);
  const projectChoices=()=>ancestors(project(app.projectId)?.node_id);
  const canShare=()=>Boolean(data && projectChoices().length);

  function updateControls() {
    for (const id of ["import-open","welcome-import","library-new","queue-open","trash-open","refresh-projects"]) {
      $(id).disabled=Boolean(locked());
    }
    for (const control of dialog.querySelectorAll("button")) control.disabled=Boolean(locked());
    for (const el of importDialog.querySelectorAll("button")) el.disabled=Boolean(locked());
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
    list.scrollTop=scroll;
    $("trash-count").textContent=String(trashed.length);
    const q=data.queue, current=project(q.current_project_id);
    $("queue-summary").textContent=q.project_ids.length
      ? `${q.completed} / ${q.project_ids.length} · ${queueLabels[q.state]}${current ? " · "+current.name : ""}`
      : "Feliratok kiválasztása";
  }

  function report(error) {
    if (app.pending) {
      dialog.close(); importDialog.close();
      notify("A művelet eredménye bizonytalan. Ellenőrizd a nyugtát, majd a projektlistát, mielőtt újra importálsz.","warning");
      return;
    }
    if (!dialog.open && !importDialog.open) return showError(error);
    const box=$(dialog.open ? "library-error" : "import-error");
    box.textContent=error.code === "revision_conflict"
      ? "Közben megváltozott a projektkönyvtár vagy a felirat. Frissítsd a listát, majd nyisd meg újra a szerkesztőt."
      : error.message;
    box.hidden=false; box.scrollIntoView({block:"nearest"});
  }

  // Every mutation goes through the editor's exact-request/receipt protocol.
  function write(payload) {
    if (locked()) return;
    return mutation("library","/api/v1/operations","library.edit",{expected_revision:formRevision,...payload});
  }

  async function saved(pending,result) {
    // Successful intermediate steps are consumed by the running import. On
    // receipt recovery there is no file loop left, so refresh and stop here.
    if (pending.meta?.bulk && importing) return;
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
      if (related(item).length) tools.append(action("Fordítási sor",()=>openQueue(item)));
      content.append(tools);
      const heading=node("div","","context-tools library-section");
      heading.append(node("h2","Közös kontextus"),action("＋ Új szabály",()=>openShared(item)));
      content.append(heading,note("A szabályok az adott nyelvpárhoz tartozó feliratokra érvényesek. A helyi kivételek elsőbbséget élveznek."));
      for (const record of item.records) {
        const row=node("div","","library-record");
        const info=node("div","");
        info.append(node("small",`${pair(record)} · ${kinds[record.kind]}`),node("strong",record.key),node("p",record.value));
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
      if (queue.state === "running") tools.append(action("Sor szüneteltetése",()=>write({action:"pause"})));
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

  // A group creates a film or episode per file. A leaf accepts several distinct
  // subtitle versions. Keep the per-file destination editable in the preview.
  let files=[], bulk=false;
  const importOptions=()=>[["","Önálló felirat"],...groups.map(group=>[group.id,path(group.id)+" · "+
    (leaf(group) ? "feliratváltozat" : group.kind === "collection" ? "új film" : "új epizód")])];
  function setDestination(id) {
    const select=$("import-destination");
    select.replaceChildren(...importOptions().map(([key,label])=>new Option(label,key)));
    select.value=id || "";
    for (const item of files) item.destination=select.value;
    showPreview();
  }
  function openImport(id=null) {
    if (locked()) return;
    $("import-form").reset();
    files=[]; bulk=false;
    $("import-error").hidden=$("import-progress").hidden=true;
    setDestination(id);
    importDialog.showModal();
  }
  function showPreview() {
    const preview=$("import-preview"), count=files.length;
    const episode=item=>["season","series"].includes(groupById.get(item?.destination)?.kind);
    $("import-name").disabled=$("import-single").hidden=bulk;
    $("import-submit").textContent=bulk ? `${count} felirat megnyitása` : "Megnyitás";
    preview.hidden=!bulk && !episode(files[0]);
    preview.replaceChildren();
    if (preview.hidden) return;
    const options=importOptions();
    files.forEach((item,index)=>{
      const row=node("div","","import-row");
      if (bulk) {
        const heading=node("div","","context-tools");
        heading.append(node("strong",`${index+1}. ${item.file.name}`));
        for (const [direction,icon,label] of [[-1,"↑","Feljebb"],[1,"↓","Lejjebb"]]) {
          const next=index+direction;
          if (!files[next]) continue;
          const move=action(icon,()=>{
            [files[index],files[next]]=[files[next],files[index]];
            showPreview();
            $("preview-name-"+next).focus({preventScroll:true});
            preview.children[next].scrollIntoView({block:"nearest"});
          });
          move.setAttribute("aria-label",label+" · "+item.file.name);
          heading.append(move);
        }
        if (count > 1) heading.append(action("Kihagyás",()=>{files.splice(index,1);showPreview();}));
        const name=field("Cím","preview-name-"+index,item.name,{maxLength:240});
        name.querySelector("input").oninput=event=>{item.name=event.target.value;};
        const destination=field("Besorolás","preview-destination-"+index,item.destination,{choices:options,required:false});
        destination.querySelector("select").onchange=event=>{item.destination=event.target.value;showPreview();};
        row.append(heading,columns(name,destination));
      }
      if (episode(item)) {
        const number=field(bulk ? "Epizódszám" : "Epizódszám (nem kötelező)","preview-episode-"+index,item.number,
          {type:"number",min:0,max:999999,required:false});
        number.querySelector("input").oninput=event=>{item.number=event.target.value ? event.target.valueAsNumber : null;};
        if (bulk) {
          row.lastElementChild.classList.add("episode-fields");
          row.lastElementChild.append(number);
        } else row.append(number);
      }
      preview.append(row);
    });
  }

  async function upload(item) {
    const file=item.file;
    const bytes=new Uint8Array(await file.arrayBuffer()); let binary="";
    for (let offset=0;offset<bytes.length;offset+=8192) binary+=String.fromCharCode(...bytes.subarray(offset,offset+8192));
    const args={file_name:file.name,content_base64:btoa(binary),source_language:$("import-source").value.trim(),
      target_language:$("import-target").value.trim(),name:item.name.trim()};
    if ($("import-encoding").value) args.encoding=$("import-encoding").value;
    return mutation("import","/ui/import",null,args,{bulk:true});
  }

  async function importFiles(event) {
    event.preventDefault();
    if (locked() || !files.length) return;
    if (!bulk) files[0].name=$("import-name").value;
    const oversized=files.find(item=>item.file.size > app.config.max_upload_bytes);
    if (oversized) return report(new Error(`A fájl túl nagy: ${oversized.file.name}. A mérethatár fájlonként értendő.`));
    if (files.some(item=>!item.name.trim())) return report(new Error("Minden feliratnak adj nevet."));
    importing=true;
    const total=files.length, progress=$("import-progress");
    let revision=data.revision;
    const imported=[]; let warnings=0;
    async function place(args) {
      const result=await mutation("library","/api/v1/operations","library.edit",{expected_revision:revision,...args},{bulk:true});
      if (result) revision=result.revision;
      return result;
    }
    $("import-error").hidden=true;
    $("import-form").inert=true; progress.hidden=false;
    try {
      while (files.length) {
        const item=files[0], parent=groupById.get(item.destination);
        progress.textContent=`${imported.length+1} / ${total} · ${item.file.name}`;
        const result=await upload(item);
        if (!result) return;
        // An imported subtitle is already durable. Never offer to upload it
        // again if a later grouping step fails or is interrupted.
        files.shift();
        const p=result.project;
        imported.push(p); warnings+=result.inspection?.warning_count || 0;
        if (!parent) continue;
        let node_id=parent.id;
        if (!leaf(parent)) {
          const kind=parent.kind === "collection" ? "film" : "episode";
          const entry=await place({action:"create",parent_id:parent.id,kind,name:p.name,
            ...(kind === "episode" && item.number != null ? {number:item.number} : {})});
          if (!entry) return;
          node_id=entry.node_id;
        }
        if (!await place({action:"project",project_id:p.project_id,expected_project_revision:p.revision,node_id})) return;
      }
      importDialog.close();
      await loadProjects();
      await selectProject(imported[0].project_id);
      notify((total === 1 ? `A felirat megnyílt. ${imported[0].entry_count} bejegyzés` : `${total} felirat megnyílt`)
        +(warnings ? ` · ${warnings} figyelmeztetés` : "")+".");
    } catch (error) {
      report(error);
    } finally {
      $("import-form").inert=false; importing=false; updateControls();
      if (importDialog.open) {
        showPreview();
        progress.textContent=imported.length
          ? `${imported.length} feliratot már mentettünk. Ellenőrizd a legutóbbi felirat besorolását.${files.length ? " Csak a hátralévő fájlokat próbáljuk újra." : ""}`
          : "";
        if (!files.length) { $("import-file").value=""; $("import-name").value=""; }
        if (imported.length) await loadProjects().catch(showError);
      }
    }
  }

  $("library-new").onclick=()=>openEditor();
  $("trash-open").onclick=()=>openTrash();
  $("queue-open").onclick=()=>openQueue();
  $("import-create").onclick=()=>{
    const parent=groupById.get($("import-destination").value);
    openEditor(null,leaf(parent) ? null : parent);
  };
  $("import-destination").onchange=event=>{
    files.forEach(item=>{item.destination=event.target.value;}); showPreview();
  };
  for (const id of ["import-open","welcome-import"]) $(id).onclick=()=>openImport();
  $("import-file").onchange=event=>{
    files=Array.from(event.target.files,file=>{
      const match=file.name.match(/S(\d+)[ ._-]*E(\d+)/i);
      return {file,name:file.name.replace(/\.srt$/i,"").slice(0,240),destination:$("import-destination").value,
        season:match ? Number(match[1]) : null, number:match ? Number(match[2]) : null};
    });
    if (files.every(item=>item.number != null)) files.sort((a,b)=>a.season-b.season || a.number-b.number);
    bulk=files.length > 1;
    $("import-name").value=files[0]?.name || "";
    $("import-error").hidden=$("import-progress").hidden=true;
    showPreview();
  };
  $("import-form").onsubmit=importFiles;
  for (const modal of [dialog,importDialog]) modal.addEventListener("cancel",event=>{
    if (app.busy || importing) event.preventDefault();
  });
  setInterval(()=>{
    if (!locked() && !document.hidden && !importDialog.open && (!dialog.open || dialog.dataset.view === "queue")
        && activeQueue()) loadProjects().catch(showError);
  },3500);
  return {load,reveal,report,saved,updateControls,canShare,promote:record=>openShared(null,record,true)};
}
