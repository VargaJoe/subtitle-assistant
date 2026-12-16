# Subtitle Assistant · Feliratműhely

[English](README.md) · [Kezelési útmutató](docs/gui-preview.md) · [Gyakorlás a Felhőpostával](docs/gui-tutorial.hu.md)

A Feliratműhelyben egyetlen SRT-t, teljes évadot vagy összetartozó filmeket is
fordíthatsz. A böngészős szerkesztő, a parancssor és a külső agent ugyanazt
a helyi munkateret látja. A felület magyar nyelvű.

## Indítás

1. Csomagold ki a projektet egy írható mappába. A szerkesztőhöz [Python 3.10 vagy újabb](https://www.python.org/downloads/) és egy böngésző kell. A Python telepítésekor engedélyezd a Windows-indítót vagy a PATH-ba helyezést.
2. **Windows alatt kattints duplán a [Start-SubtitleAssistant.cmd](Start-SubtitleAssistant.cmd) fájlra.** A konzolablak sikeres indítás után bezárulhat. Linuxon vagy macOS-en nyiss terminált a projekt mappájában, és futtasd a `python3 -S -m subtitle_translator.tool gui` parancsot.
3. A megnyílt böngészőben kattints a **Felirat megnyitása** gombra. Válassz SRT-t, ellenőrizd a nyelvpárt és a kódolást, majd kattints a **Projekt létrehozása** gombra. A célszöveget kézzel is beírhatod.

**Automatikus fordításhoz külső agent kell.** A szerkesztő indítása és a sorba
állítás önmagában nem indít modellt. Az [agentnek szóló mintakérés](docs/gui-preview.md#hogyan-adjam-át-a-munkát-az-agentnek)
segít átadni a feladatot. A helyi szerkesztőhöz és a demóhoz nincs szükség
Dockerre, API-kulcsra vagy a `requirements.txt` telepítésére.

A mentett projektek a `.local/subtitle-assistant` mappában maradnak. Újranyitáshoz
indítsd el ugyanazt a fájlt. A **Bezárás** leállítja a helyi kiszolgálót.
[Másik munkatér, frissítés és indítási hibák](docs/gui-preview.md#megnyitás-és-munkatér)

## Gyakorolj saját felirat nélkül

A [Felhőposta útmutató](docs/gui-tutorial.hu.md) nyolc bejegyzésen vezet végig a kézi
javítástól egy becenév következetes fordításáig. A demó minden alkalommal külön
munkateret nyit, és előre megírt fordításokat küld. Windows alatt a projekt
mappájában nyiss PowerShellt, és futtasd ezt a parancsot.

```powershell
.\Start-SubtitleAssistant.cmd --demo
```

Linuxon és macOS-en a `python3 -S examples/cloud-mail/demo.py` indítja a demót.
Hagyd nyitva a terminált, a demó ott várja a visszajelzéseidet.

## Videó kipróbálása

Az FFmpeg és FFprobe telepítése után a `.\Start-SubtitleAssistant.cmd --video-demo`
külön munkatérben nyitja meg a háromsoros szintetikus videódemót. Saját filmhez
indítsd a szerkesztőt a `--allowed-root "D:\Media\Aktuális rész"` kapcsolóval.
A **Videó** panelen rendelheted hozzá a fájlt a felirathoz. A **Videó a sornál**
az adott bejegyzés közepét mutatja. [Útmutató és mérés](docs/video-context.hu.md).
A szöveges munka videó és képes modell nélkül is működik.

## Mit tud a jelenlegi verzió?

| Feladat | Hol találod? |
| --- | --- |
| Átnevezés, beállítások, áthelyezés, törlés és visszaállítás | [Projektkönyvtár](docs/project-library.hu.md) · a projekt melletti **…** menü |
| Évadok, filmgyűjtemények, több vágat és közös fordítási szabályok | [Több felirat felvétele és sorrendje](docs/project-library.hu.md) |
| Kézi javítás, időzítés, védelem, előzmények, szünet és folytatás | [Szerkesztő](docs/gui-preview.md) |
| Jelenetek, névhasználat, szótár, célzott újrafordítás és javaslatok | [Kontextus és ellenőrzés](docs/gui-preview.md#egy-megszólítás-javítása) |
| Keresés, hatásvizsgálat, külön lektor, javítások és aktuális ZIP | [Futás és letöltések](docs/gui-preview.md#független-lektorálás-és-letöltés) |

Az eredeti fájl megmarad. A javított forrás, a jelölt munkaváltozat az
ellenőrzési listával és a kész célnyelvi SRT külön tölthető le. A
[20 részes évad próbája](docs/m41-acceptance.hu.md) bemutatja, hogyan változott
az olvashatóság a lektorálással. A videós ellenőrzés külön feladat.

## Agenteknek és fejlesztőknek

M8 · API 1.6 · munkatérséma 5. A korábbi munkatereket a felület külön
jóváhagyással, ellenőrzött mentés után frissíti.

```powershell
python -S -m subtitle_translator.tool doctor --json
python -S -m subtitle_translator.tool capabilities --json
python -S -m unittest discover -s tests/tool -q
```

[Agent skill](skills/subtitle-assistant/SKILL.md) · [CLI és HTTP](docs/agent-tool-workflow.md) · [Teljes évad és lektorálás](docs/workflow-m4.md) · [API-szerződés](docs/tool-v1-contract.md) · [Fejlesztési terv](docs/tool-first-development-plan.md)

## Külön használható fordítóprogramok

A következő leírás a korábbi `main.py` parancssori programhoz tartozik.
A modellcsomagok és a szolgáltatói beállítások erre a programra vonatkoznak.
A Gemini az elküldött tartalmat külső szolgáltatásban dolgozza fel.

<details>
<summary>MarianMT, Gemini és Ollama telepítése és használata</summary>

🎬 **AI-alapú feliratfordító eszköz**, amely elsősorban azoknak készült, akiknek **szükségük van** feliratokra a multimédiás tartalmakhoz való hozzáféréshez (például a hallássérültek).

## 🎯 A projekt célja

**Fő cél**: A projekt azokat a felhasználókat szolgálja, akik **nem tudnak** feliratok nélkül filmeket vagy sorozatokat nézni — elsősorban a hallássérült közösséget, akik a feliratokra támaszkodnak a hozzáférés érdekében.

**Másodlagos célok**: Támogatja továbbá azokat, akik nem értik az eredeti nyelvet, illetve a nyelvtanulókat.

Bár a szélesebb közönség gyakran a feliratokat egyfajta luxusnak vagy kényelmi szolgáltatásnak tekinti, **elsődlegesen azokat tartom szem előtt, akiknek nincs alternatívájuk**. A célom, hogy kommunikációs szakadékokat hidaljunk át magas minőségű feliratfordításokkal, és valóban hozzáférhetővé tegyük a szórakoztatást mindenki számára.

## ⚡ Ajánlott: Gemini online használathoz, MarianMT helyi használathoz

**Gemini** a jobb választás, ha elérhető internetkapcsolatod van, és a lehető legjobb fordítási minőséget szeretnéd.

**MarianMT** továbbra is a legjobb helyi/offline opció, és gyors feldolgozás mellett elfogadható feliratminőséget tud adni.

> **Megjegyzés:** Csak az angol→magyar (EN→HU) fordítás lett teljes körűen tesztelve. A MarianMT sok más nyelvpárt is támogat (pl. német→magyar, japán→magyar stb.), de ezek minősége nem ismert, eltérő lehet. A legtöbb nyelvpárhoz elegendő a `--source` és `--target` paramétereket megadni, a modell automatikusan kiválasztásra kerül. A `--model` paraméter csak egyedi vagy nem szabványos modellekhez szükséges.

### Főbb jellemzők
- ⚡ **Nagyon gyors**: 40x gyorsabb, mint az Ollama (0.14s vs 5-6s bejegyzésenként)
- 🧠 **Intelligens feldolgozás**: Cross-entry mondatfelismerés több időbélyegen átívelő mondatokhoz
- 🎭 **Okos felismerés**: Automatikusan megkülönbözteti a párbeszédet és az időbélyegeken átívelő mondatokat
- ⏱️ **Időzítés megőrzése**: Arányos szövegkiosztással megtartja az eredeti felirat időzítését
- 🖥️ **Helyi feldolgozás**: A modellek letöltése után nincs szükség internetkapcsolatra
- 💾 **Automatikus modellkezelés**: A modellek automatikus letöltése és gyorsítótárazása
- 🔄 **GPU gyorsítás**: CUDA támogatás, ha elérhető; különben CPU fallback

### Gyors kezdés
```bash
# Angolról magyarra (tesztelt)
python main.py "movie.srt" --backend marian --source en --target hu

# Más nyelvpárok (minőség nem tesztelt)
python main.py "movie.srt" --backend marian --source ja --target hu
```

> **Tipp:** A fordítás minősége függhet a nyelvpártól és a felirat stílusától. Az eredmények finomhangolhatók a következő paraméterekkel:
> - `--cross-entry-detection` vagy `--no-cross-entry-detection`
> - `--multiline-strategy smart|preserve_lines|join_all`
> Próbálj ki különböző kombinációkat a legjobb eredmény érdekében az adott nyelvhez és feliratformátumhoz.

## 🛠️ Telepítés és beállítás

### Előfeltételek
- Python 3.10+
- MarianMT használatához: PyTorch és Transformers

### Beállítás
```bash
# Repository klónozása
git clone https://github.com/VargaJoe/subtitle-assistant.git
cd subtitle-assistant

# Függőségek telepítése
pip install -r requirements.txt

# Telepítés tesztelése
python main.py --help
```

## 🏗️ Fordítási backend rendszerek

### MarianMT Backend (helyi / offline használatra ajánlott)
- **Legjobb helyi opció:** Offline munkafolyamatokhoz megbízható fordítási minőséget ad, feliratfordításhoz általában elfogadható eredménnyel.
- **Ismert korlátozások:** Előfordulhat, hogy nehezebben kezeli a szlenget, formális/informális beszédváltásokat, és ritka esetekben értelmetlen kimenetet ad.
- **Nyelvek:** EN↔HU (Helsinki-NLP).
- **Model:** Helsinki-NLP/opus-mt-en-hu (484MB, automatikusan letöltődik).

### Gemini backend (online használatra ajánlott)
- **Legjobb minőség:** Internetkapcsolat mellett általában sokkal természetesebb és jobb fordítást ad.
- **Legjobb használat:** Felhőalapú fordítás, amikor a minőség fontosabb, mint az offline működés.
- **Megjegyzés:** API-kulcs szükséges, és érvényesek a Gemini rate limitek.

### Ollama háttér (kísérleti)
- **Figyelem:** Alapos tesztelés ellenére az Ollama modellek nem adtak kielégítő fordítási minőséget, nem alkalmasak termelési használatra.
- **Alkalmas:** Kísérleti kutatáshoz, egyedi AI modellek vizsgálatához.
- **Hátrányok:** Lassabb, telepítést igényel, kísérleti státusz.

## 📚 Haladó funkciók

### Cross-Entry mondatfelismerés
Automatikusan felismeri azokat a mondatokat, amelyek több egymást követő felirat-bejegyzésen, időbélyegen átívelnek:

```
Input:  Entry 1: "This is now"
        Entry 2: "an NYPD homicide investigation,"  
        Entry 3: "so if we collar Hughes, we'll let you know."

Result: Translates as unified sentence while preserving original timing
        Entry 1: "Ez"
        Entry 2: "most egy rendőrségi gyilkossági"
        Entry 3: "nyomozás, szóval ha elkapjuk Hughest, szólunk."
```

## 🔍 Teljesítmény-összehasonlítás

| Háttér    | Sebesség / bejegyzés | Jellemzők                                | Minőség            | Ajánlott használat       |
|-----------|----------------------|------------------------------------------|--------------------|--------------------------|
| **Gemini** | Változó | Cloud batch translation, HTML-safe output | **Legjobb online minőség** ⭐⭐⭐⭐⭐ | **Online / felhő** |
| **MarianMT** | **0.14s** ⚡⚡⚡⚡⚡   | Cross-entry detection, Smart multiline   | **Jó (80–90%)** ⭐⭐⭐⭐ | **Offline / helyi termelés** |
| Ollama    | 5-6s ⚡               | Multi-model pipeline, Context analysis   | **Nem kielégítő**  | Kísérleti / nem ajánlott |

## 📋 Támogatott nyelvpárok

### MarianMT (Helsinki-NLP modellek)
- **Elsődleges**: Angol ↔ Magyar ✅ (teljes körű tesztelés)

### Ollama
- Bármely nyelvpár, amelyet a kiválasztott modell támogat

## 📖 Dokumentáció

- **[MarianMT User Guide](docs/MARIANMT_USER_GUIDE.md)** - Teljes MarianMT használati útmutató helyi/offline munkafolyamatokhoz
- **[Multi-Model Architecture Guide](docs/multi-model-guide.md)** - Haladó Ollama pipeline dokumentáció
- **[Implementation Tasks](docs/implementation-tasks.md)** - Fejlesztési előrehaladás követése
- **[Traditional Translation Guide](docs/traditional-translation-guide.md)** - Alapfordítási módok

## 🧪 Tesztelés
```bash
# Run cross-entry detection tests
python -m pytest tests/unit/test_cross_entry_detection.py

# Test translation with sample file
python main.py "examples/cloud-mail/cloud-mail.en.srt" --backend marian --verbose
```

## ⚠️ Fontos megjegyzések

- **A MarianMT a jelenleg elérhető legjobb helyi/offline fordítási megoldás**, körülbelül 80–90% kielégítő eredménnyel a feliratokra; időnként előfordulhat nehezebb szleng, formális/informális beszédváltás, vagy ritka, nehezen értelmezhető kimenet.
- Ha van internetkapcsolatod, és a lehető legerősebb fordítási minőséget szeretnéd, a Gemini a jobb választás.
- A cross-entry mondatfelismerés egyedi MarianMT funkció, amely jobb fordítási minőséget biztosít összetett feliratoknál.
- A MarianMT a modell letöltése után helyben fordít.
- **Ez az eszköz elsődlegesen a hallássérült felhasználók hozzáférését prioritizálja**, nem a kényelmi funkciókat a felhasználók számára.

## 📜 Modell licenc & attribúció

A projekt a Helsinki-NLP/opus-mt-en-hu modellt használja angol↔magyar fordításhoz MarianMT-n keresztül.

- **Model:** [Helsinki-NLP/opus-mt-en-hu on Hugging Face](https://huggingface.co/Helsinki-NLP/opus-mt-en-hu)
- **Licenc:** MIT License (lásd a model card-ot)
- **Attribúció:** © Tiedemann, Jörg, OPUS-MT, University of Helsinki

Kérjük, tekintse át a modell licencét és feltételeit, mielőtt kereskedelmi vagy nyilvános felhasználásra alkalmazná.

## 🤝 Közreműködés

Szívesen fogadjuk a hozzájárulásokat! Kérjük, nézze meg a fejlesztési útmutatót a részletes irányelvekért.

## 📄 Licenc

A projekt MIT licenc alatt áll — lásd a LICENSE fájlt a részletekért.

---

**🎬 Élvezze a lefordított feliratokat MarianMT villámgyors feldolgozásával és intelligens cross-entry felismerésével!**

</details>
