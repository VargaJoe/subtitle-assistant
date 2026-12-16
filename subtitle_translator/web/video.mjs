import {formatTimestamp, parseTimestamp} from "./state.mjs";

const $ = id => document.getElementById("video-"+id);
const outcomes={helpful:"Segített",misleading:"Félrevezetett",unnecessary:"Felesleges volt",inconclusive:"Nem dönthető el"};
const fields=["question","baseline","observation","answer","outcome"];

function caption(frame) {
  const range=frame.start ? `#${frame.start}${frame.start===frame.end ? "" : "–"+frame.end} · ` : "";
  return `${range}Felirat ${formatTimestamp(frame.time_ms)} → Videó ${formatTimestamp(frame.video_ms)} (${frame.offset_ms} ms)`;
}

function provenance(frame) {
  return `Képkocka · ${frame.frame_id}\nKépkocka időbélyege · ${frame.pts_ms} ms\nVideó · ${frame.video_id}\nJPEG · ${frame.sha256}`;
}

export function createVideo({app,operation,mutation,notify,action,node,currentScene}) {
  const panel=$("panel"), player=$("player"), drafts=new Map();
  let status=null, frame=null, generation=0, selected=null, revision=null, loading=false;

  function message(text="") {
    $("error").hidden=!text;
    $("error").textContent=text;
  }

  // Never reuse a late response for a different selection or project revision.
  function clearPreview(prompt="Válassz képkockát vagy rövid részletet.") {
    generation++;
    loading=false;
    frame=null;
    if (player.hasAttribute("src")) {
      player.pause();
      player.removeAttribute("src");
      player.load();
    }
    player.hidden=true;
    $("image").hidden=true;
    $("image").removeAttribute("src");
    $("prompt").hidden=false;
    $("prompt").textContent=prompt;
    $("caption").textContent="";
    $("proof").hidden=true;
    $("ids").textContent="";
    message();
  }

  function controls() {
    const locked=Boolean(app.busy || app.pending || app.contextEdit || app.stopped);
    const draft=drafts.get(app.projectId);
    $("draft").hidden=!draft;
    $("open").disabled=$("selected").disabled=locked;
    if (panel.hidden) return;
    const ready=status && status.revision===app.revision;
    const available=ready && status.linked && status.available && status.ffmpeg;
    $("link-fields").disabled=locked || !ready || loading;
    $("save").disabled=!status?.ffmpeg;
    $("refresh").disabled=locked;
    for (const id of ["cue","scene","clip","time","at"]) $(id).disabled=loading || !available;
    const mismatch=draft?.frame_id && draft.frame_id!==frame?.frame_id;
    const historical=frame && frame.offset_ms!==status?.offset_ms;
    const bound=available && frame?.start && !mismatch && !historical;
    $("comparison-fields").disabled=locked || !ready;
    for (const id of ["observation","answer","outcome","observe"]) $(id).disabled=!bound;
    $("discard").hidden=!draft;
    $("restore").hidden=!mismatch;
    $("restore").disabled=loading || !available;
    $("hint").textContent=historical ? "Korábbi eltolással készült kép. Új összevetéshez kérj aktuális képkockát."
      : mismatch ? "Mentetlen összevetés egy másik képhez. Nyisd meg a korábbi képet, vagy vesd el a jegyzetet."
      : frame && !frame.start ? "Az időpont nem azonosít egyetlen bejegyzést. Az összevetéshez válassz egy feliratsort."
      : !bound ? "A megfigyelés mentéséhez kérj képkockát egy felirathoz."
      : draft ? "Mentetlen összevetés" : "";
  }

  function history() {
    const list=$("list");
    const records=new Map(app.context.records.map(record=>[record.id,record]));
    list.replaceChildren();
    $("history").hidden=!status.comparisons.length;
    $("counts").textContent=Object.entries(outcomes).map(([key,label])=>`${label} · ${status.counts[key]}`).join("   /   ");
    for (const comparison of status.comparisons) {
      const {frame:f,question,baseline,observation,answer,outcome,actor,record_id}=comparison;
      const item=node("article","","record-item"), info=node("div","");
      const active=records.get(record_id);
      const context=active?.needs_review ? " · ellenőrizendő" : active ? " · a kontextusban" : "";
      info.append(node("small",`${caption(f)} · ${actor} · ${outcomes[outcome]}${context}`),
        node("strong",question),node("p",`Kép nélkül · ${baseline}`),node("p",`Megfigyelés · ${observation}`),
        node("p",`Képpel · ${answer}`),node("code",provenance(f)));
      item.append(info,action("Képkocka",()=>preview({frame_id:f.frame_id})));
      list.append(item);
    }
  }

  function selection() {
    selected=app.selectedId;
    const entry=app.byId.get(selected), scene=currentScene();
    $("cue").textContent=`Képkocka · #${entry.ordinal}`;
    $("source").textContent=`Mentett bejegyzés · ${formatTimestamp(entry.start_ms)}–${formatTimestamp(entry.end_ms)} · ${entry.source_text}`;
    $("scene").hidden=!scene?.id || scene.needs_review;
    if (scene?.id) $("scene").textContent=`Jelenet · #${scene.start}–${scene.end}`;
    $("time").value=formatTimestamp(entry.start_ms);
  }

  async function refresh(query) {
    clearPreview();
    selection();
    revision=app.revision;
    status=null;
    const token=generation;
    $("status").textContent="Videó ellenőrzése…";
    $("work").hidden=$("history").hidden=true;
    controls();
    try {
      const result=await operation("video.status",{project_id:app.projectId});
      if (token!==generation) return;
      if (result.revision!==revision) throw new Error("A projekt változik. Frissítsd a videópanelt.");
      status=result;
      const {linked,available,video_id,duration_ms,offset_ms,ffmpeg}=status;
      const label=linked ? `Videó · ${video_id.slice(0,12)}… · ${formatTimestamp(duration_ms)} · Eltolás ${offset_ms} ms`
        : "Nincs hozzárendelt videó. A felirat önállóan is szerkeszthető.";
      $("status").textContent=label;
      if (!ffmpeg) message("A helyi előnézethez FFmpeg és FFprobe szükséges.");
      else if (linked && !available) message("A videó nem található vagy megváltozott. Ellenőrizd a hozzárendelést.");
      $("settings").open=!linked || !available;
      $("root").textContent=app.config.allowed_root;
      $("offset").value=offset_ms ?? 0;
      $("path").required=!linked;
      $("path").placeholder=linked ? "Csak videócseréhez töltsd ki" : "pl. Videók/film.mp4";
      $("save").textContent=linked ? "Változások mentése" : "Hozzárendelés";
      $("detach").hidden=!linked;
      $("work").hidden=!linked && !drafts.has(app.projectId);
      history();
      controls();
      if (query && (query.frame_id || linked && available && ffmpeg)) await preview(query);
    } catch (error) {
      if (token!==generation) return;
      $("status").textContent="Az előnézet nem érhető el. A felirattal tovább dolgozhatsz.";
      message(error.message);
    }
  }

  async function preview(query,clip=false) {
    clearPreview("Előnézet készítése…");
    const token=generation;
    loading=true;
    controls();
    try {
      const data=await operation(clip ? "video.clip" : "video.frame",{project_id:app.projectId,...query});
      if (token!==generation) return;
      if (data.revision!==app.revision) throw new Error("Megváltozott a projekt. Kérd újra az előnézetet.");
      $("prompt").hidden=true;
      if (clip) {
        player.src="data:video/webm;base64,"+data.video_base64;
        player.hidden=false;
        $("caption").textContent=`Részlet · Videó ${formatTimestamp(data.video_ms)}`;
      } else {
        frame=data.frame;
        $("image").src="data:image/jpeg;base64,"+data.image_base64;
        $("image").hidden=false;
        $("caption").textContent=caption(frame)+(data.cached ? " · Gyorsítótárból" : "");
        $("ids").textContent=provenance(frame);
        $("proof").hidden=false;
      }
      $("preview").scrollIntoView({block:"nearest"});
    } catch (error) {
      if (token!==generation) return;
      clearPreview();
      message(error.message);
    } finally {
      if (token===generation) loading=false;
      controls();
    }
  }

  function open(query) {
    if (!app.selectedId || app.contextEdit || app.busy || app.pending) return;
    panel.hidden=false;
    $("open").setAttribute("aria-expanded","true");
    panel.scrollIntoView({block:"start"});
    for (const [id,value] of Object.entries(drafts.get(app.projectId)?.values || {})) $(id).value=value;
    return refresh(query);
  }

  function reset() {
    panel.hidden=true;
    $("open").setAttribute("aria-expanded","false");
    $("link").reset();
    $("compare").reset();
    $("list").replaceChildren();
    $("history").open=$("proof").open=false;
    status=selected=revision=null;
    clearPreview();
  }

  function sync() {
    if (!panel.hidden && app.selectedId) {
      if (revision!==app.revision || !status && selected!==app.selectedId) return refresh();
      if (selected!==app.selectedId) {
        clearPreview();
        selection();
      }
    }
    controls();
  }

  function save(operationName,args) {
    if (!status || status.revision!==app.revision || app.contextEdit) return;
    return mutation("video","/api/v1/operations",operationName,
      {project_id:app.projectId,expected_project_revision:status.revision,...args});
  }

  function discard() {
    drafts.delete(app.projectId);
    $("compare").reset();
    controls();
  }

  function saved(pending) {
    if (pending.operation==="video.observe") {
      discard();
      notify(pending.args.outcome==="helpful" ? "Összevetés mentve. A megfigyelés bekerült a kontextusba." : "Összevetés mentve. A kontextus változatlan.");
    } else {
      $("link").reset();
      notify(pending.args.detach ? "Videó leválasztva." : "A videó beállításai mentve.");
    }
    clearPreview();
    revision=null;
    status=null;
  }

  $("open").addEventListener("click",()=>panel.hidden ? open() : reset());
  $("selected").addEventListener("click",()=>open({entry_id:app.selectedId}));
  $("close").addEventListener("click",reset);
  $("refresh").addEventListener("click",()=>refresh());
  $("link").addEventListener("submit",event=>{
    event.preventDefault();
    const path=$("path").value.trim();
    save("video.link",{offset_ms:$("offset").valueAsNumber,...(path && {path})});
  });
  $("detach").addEventListener("click",()=>{
    if (confirm("Leválasztod a videót a feliratról? A videófájl megmarad.")) save("video.link",{detach:true});
  });
  $("scene").addEventListener("click",()=>preview({scene_id:currentScene().id}));
  $("cue").addEventListener("click",()=>preview({entry_id:app.selectedId}));
  $("clip").addEventListener("click",()=>preview({entry_id:app.selectedId},true));
  player.addEventListener("error",()=>{
    if (!player.hidden) message("A böngésző nem tudja lejátszani ezt a WebM-részletet. Kérhetsz állóképet.");
  });
  $("seek").addEventListener("submit",event=>{
    event.preventDefault();
    try { preview({time_ms:parseTimestamp($("time").value)}); }
    catch (error) { clearPreview(); controls(); message(error.message); }
  });
  $("compare").addEventListener("input",()=>{
    const values=Object.fromEntries(fields.map(id=>[id,$(id).value]));
    const frame_id=drafts.get(app.projectId)?.frame_id || frame?.frame_id;
    if (Object.values(values).some(Boolean)) drafts.set(app.projectId,{values,frame_id});
    else drafts.delete(app.projectId);
    controls();
  });
  $("compare").addEventListener("submit",event=>{
    event.preventDefault();
    if ($("observe").disabled || !frame?.start) return;
    const values=Object.fromEntries(fields.map(id=>[id,$(id).value.trim()]));
    if (Object.values(values).some(value=>!value)) return message("Töltsd ki az összevetés minden mezőjét.");
    save("video.observe",{frame_id:frame.frame_id,actor:"GUI",...values});
  });
  $("restore").addEventListener("click",()=>preview({frame_id:drafts.get(app.projectId).frame_id}));
  $("discard").addEventListener("click",discard);
  return {sync,open,reset,saved,dirty:()=>drafts.size>0};
}
