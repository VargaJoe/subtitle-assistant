# M3 és M7b közös próba

2026-12-12 · API 1.2 · munkatér 3 · kiinduló commit `ce94ddb1`

A technikai ellenőrzés és Cody szöveges értékelése elkészült. Joe olvasói és
M7b használati elfogadása nyitott. Az M4 teljes fordítási pilot, a videóval
összevetett időzítés, az OAuth, az STT és a képkockák vizsgálata külön feladat.

## Ugyanaz a részlet két kontextusverzióval

A helyi, normalizált angol forrásból a közös eszköz új és elkülönített
projektet importált. A teljes anyag lapozása 1230 bejegyzést, 1089 fordítási
egységet és 263 **javasolt** jelenetet adott. A jelöltek között hangjelölések
miatti rövid szakaszok is vannak. Összevonásukhoz vagy módosításukhoz
szerkesztői döntés szükséges. A bejárás önmagában nem igazolja a teljes film
történeti elemzését.

Mindkét célzott csomag ugyanazt a 20 teljes egységet, 27 külön időablakot
tartalmazta, külön előzmény és folytatás nélkül. A v0 üres kontextussal
készült. A v1 kilenc forrásjelölt rekordot használt, köztük helyi megszólítást,
nyitott kérdést és terminológiai döntést. A 70 érintett pozícióból csak a
kijelölt egységeket dolgoztuk fel. A második körben 12 bejegyzés változott.
Mindkét körben Cody adott fordítási javaslatot, azonos előismeretekkel.
Ez célzott szerkesztési összevetés. A változások száma nem minőségi pontszám.

| Pozíció | Eredmény és értékelés |
|---|---|
| 5 és 1095 | Mindkét körben azonos kérdés. A második csomagban mindkét egység ugyanarra a döntésre hivatkozott. Ez a próba saját szövege, Joe korábbi jóváhagyását nem másoltuk át. |
| 9 és 1099 | A névtelen sikoly és a későbbi névvel jelölt sikoly megkülönböztetése mindkét változatban megmaradt. Az első egység nem kapta meg a későbbi azonosítást. |
| 144–145, 207, 645 | A 144. és a 207. eltérő alakjai egységes családi névhasználatot kaptak, a 645. már illeszkedett ehhez. A 144. megemlékezése és a 145. indoklása külön időablakban maradt. A megszólítás nem bizonyít személyazonosságot. |
| 203–211 | A 204. általános kitűzője helyett a báli virág visszautal az előzményre. A 205. és 207. megismételt rosszallásának ritmusa jobban érzékelhető. A 208. és 210. kérdése rövidebb, a két ellenkező válasz az eredeti helyén maradt. |
| 278 | Egy időablak, két beszélő. Az utasítás és a rá adott kérdés sorrendje, címkéje és sortörése mindkét változatban megmaradt. |
| 362–363, 405–407 | A 363. és a 407. családi névhasználata egységesebb. A gúnynév magyar szóvicce továbbra is kérdés. A 407. nincs elfogadva. |
| 476–478, 584–585 | A negatív töltés két ragozott alakja mindkét körben megmaradt. A 476–477. átfogalmazása pontosítja, mi semlegesítődik. Az 584–585. egyszerűbb mondatszerkezeténél még ellenőrizendő, elég feltételes-e a magyarázat. |

A két kör összesen 40 ellenőrizendő javaslatot hozott létre. A korábbi 20
elavult, a friss 20 elbírálásra vár. A 20. bejegyzés nem szerepelt a mintában.
Egyetlen célt sem hagytunk jóvá vagy írtunk be az eredeti projektbe.
Az elkülönített projektben mind az 1230 eredeti kezdő- és végidő egyezett,
az archívum és a forrásexport szerkezeti ellenőrzése sikerült.
A forráshash, a műveleti kérések és a privát eredmények az ignorált
`.local/m3-m7b` mappában maradtak. A rövid összesítés a `pilot-check.json`.

## Szintetikus ellenőrzések

- A böngészőből mentett tegezés két egységet érintett. A külső kliens a
  loopback API-n át a friss döntést és mindkét bizonyítékot visszakapta.
  Az eredmény összehasonlítható volt a mentett szöveggel. A szerver teljes
  újraindítása után az első javaslat elfogadása külön megerősítéssel megtartotta
  a védelmet. A második elutasítása változatlanul hagyta a korábbi fordítást.
  Az F5 és a közben módosult időzítés melletti mentetlen kontextus is ellenőrzött.
- A második epizód a közös becenevet, névváltozatot és elfogadott ragozást
  örökölte. Az első helyi tegezése nem került át. A másodikban másik
  megszólítás érvényesülhetett. Egy hasonló név részleges egyezése nem jelölt
  meg idegen sort. A magyar alakok listája bővíthető, teljes morfológiai
  elemzés nincs. A glosszárium figyelmeztetése olvasói ellenőrzést igényel.
- Az 1-es és a 2-es munkatér mentése, ütköző mentési útvonal, régi nyugta és
  kézi védelem, elavult csomag és javaslat, sértetlen idegen egységek,
  kontextusváltás utáni DRAFT és végleges export külön tesztesetek.
- A beépített JSON CLI és a helyi HTTP ugyanazt a projektmagot használja.
  A feladat előkészítése nem jelent agent-életjelet. Nincs automatikus
  modellhívás vagy külső metaadat-szolgáltató.

## Ismételhető parancsok

A 2026-12-12-i helyi futás eredménye 154 eszközteszt, 17 szerkesztőállapot-teszt
és 4 szerződésteszt, mind sikeres. A külön Chromium-próba második epizódot
is importált, a GUI-ból átvette a közös szótárat és elmentette az első jelenetet.

```powershell
python -S -m unittest discover -s tests/tool -q
node --test tests/web/test_editor_state.mjs
python -m unittest discover -s tests/contracts -q
python -X utf8 tests/web/context_smoke.py
```

A szerződéstesztekhez a `contracts` extra, a külön böngészőpróbához a Python
Playwright és Chromium szükséges. Az alkalmazás és a `tests/tool` ezek nélkül
is fut. A böngészőpróba új, egyedi mappában rögzít szintetikus képernyőképeket
és a végén leállítja a saját szerverét. A használati lépések a
[GUI-leírásban](gui-preview.md) találhatók.
