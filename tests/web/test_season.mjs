import {test} from "node:test";
import assert from "node:assert/strict";
import {correctionRequest,deliveryUrl} from "../../subtitle_translator/web/season.mjs";

test("delivery links are restricted to generated receipt UUIDs and the four served artifacts",()=>{
  const receipt="00112233-4455-6677-8899-aabbccddeeff";
  for (const kind of ["zip","manifest","report","file"]) {
    assert.equal(deliveryUrl(receipt,kind),"/ui/delivery/"+receipt+"/"+kind);
  }
  for (const bad of [null,undefined,"","../"+receipt,receipt+"/file",receipt+"?x=1",receipt+"#fragment"]) {
    assert.equal(deliveryUrl(bad,"zip"),null);
  }
  for (const bad of ["source","draft","../manifest",null]) assert.equal(deliveryUrl(receipt,bad),null);
});

function draft(index,protectedTarget=false) {
  return {item:{project_id:"demo",entry_id:"demo:"+index,ordinal:index,revision:7,target_text:"Jó napot!",
    protected:protectedTarget},correction_id:"correction-"+index,after:"Jó estét!",reason:"Éjszaka van."};
}

test("the grouped preview is bound to the original project, revision, cue IDs and text",()=>{
  const changes=[draft(1),draft(2,true)];
  const request=correctionRequest(changes," Szerkesztő ");
  assert.equal(request.action,"corrections");
  assert.equal(request.actor,"Szerkesztő");
  assert.equal(request.project_id,"demo");
  assert.equal(request.expected_project_revision,7);
  assert.deepEqual(request.corrections[1],{correction_id:"correction-2",entry_id:"demo:2",before:"Jó napot!",
    after:"Jó estét!",reason:"Éjszaka van.",review_state:"unchecked"});
  changes[0].after="Más szerkesztés";
  assert.equal(request.corrections[0].after,"Jó estét!");
});

test("no cross-project, mixed revision, empty, unreasoned or unchanged correction submission",()=>{
  const first=draft(1), other=draft(2);
  for (const invalid of [{project_id:"other"},{revision:8},{target_text:""},{target_text:other.after}]) {
    assert.throws(()=>correctionRequest([first,{...other,item:{...other.item,...invalid}}],"GUI"));
  }
  assert.throws(()=>correctionRequest([],"GUI"));
  assert.throws(()=>correctionRequest([first]," "));
  assert.throws(()=>correctionRequest([{...first,reason:" "}],"GUI"));
  assert.throws(()=>correctionRequest([{...first,after:" "}],"GUI"));
});
